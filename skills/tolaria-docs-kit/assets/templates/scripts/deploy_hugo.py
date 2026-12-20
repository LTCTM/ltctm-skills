"""Package a site build output directory and deploy it over SSH."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SITE_DIR = Path(".web")
DEFAULT_CONFIG_PATH = ROOT / "deploy.config.toml"
SCHEMA_VERSION = 1


def emit(payload: dict[str, object]) -> None:
    print(json.dumps({"schema_version": SCHEMA_VERSION, **payload}, ensure_ascii=True))


def emit_error(kind: str, code: str, message: str, **details: object) -> None:
    payload = {"schema_version": SCHEMA_VERSION, "ok": False, "error": {"kind": kind, "code": code, "message": message, **details}}
    print(json.dumps(payload, ensure_ascii=True), file=sys.stderr)


class Parser(argparse.ArgumentParser):
    """ArgumentParser that writes usage errors as machine-readable JSON."""

    def error(self, message: str) -> None:
        emit_error("usage", "bad_args", message)
        raise SystemExit(2)


# 远端脚本：从 stdin 读 tar.gz，解到临时目录后原子切换。
# 用 sh 兼容语法，不依赖 bash。
REMOTE_SCRIPT = """
set -eu
base="$HOME/{remote_base}"
mkdir -p "$base"
tmp=$(mktemp -d "$base/.{remote_name}.new.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
tar -xzf - -C "$tmp"
old="$base/.{remote_name}.old"
rm -rf "$old"
if [ -d "$base/{remote_name}" ]; then
  mv "$base/{remote_name}" "$old"
fi
mv "$tmp" "$base/{remote_name}"
trap - EXIT
rm -rf "$old"
echo "remote: deployed to $base/{remote_name}"
"""

USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
ENV_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")


def load_config(config_path: Path = DEFAULT_CONFIG_PATH) -> dict:
    if not config_path.is_file():
        raise FileNotFoundError(f"missing deploy config: {config_path}")
    try:
        data = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"{config_path.name} is not valid TOML: {exc}") from exc
    user = str(data.get("ssh_user", "")).strip()
    host_env = str(data.get("host_env", "")).strip()
    remote_base = str(data.get("remote_base", "")).strip().strip("/")
    remote_name = str(data.get("remote_name", "")).strip().strip("/")
    if not USERNAME_RE.fullmatch(user):
        raise ValueError("deploy.config.toml ssh_user is invalid")
    if not ENV_NAME_RE.fullmatch(host_env):
        raise ValueError("deploy.config.toml host_env is invalid")
    if not remote_base or not remote_name:
        raise ValueError("deploy.config.toml remote_base / remote_name must not be empty")
    return {"ssh_user": user, "host_env": host_env, "remote_base": remote_base, "remote_name": remote_name}


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(description=__doc__)
    parser.add_argument("--site-dir", type=Path, default=DEFAULT_SITE_DIR, help="site directory (default: .web)")
    parser.add_argument("--out", type=Path, default=None, help="build output directory (default: <site-dir>/public)")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH, help="deploy config TOML path (default: repo root deploy.config.toml)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config_path = args.config.expanduser().resolve()
    public_dir = args.out.expanduser().resolve() if args.out else (ROOT / args.site_dir / "public").resolve()
    try:
        cfg = load_config(config_path)
    except (OSError, ValueError) as exc:
        emit_error("error", "config_invalid", str(exc))
        return 1

    host_env = cfg["host_env"]
    host = os.environ.get(host_env, "").strip()
    if not host:
        emit_error("error", "host_env_missing", f"environment variable {host_env} is empty")
        return 1
    # 容忍误写成 user@host 的情况，登录用户名一律以配置文件为准
    host = host.rsplit("@", 1)[-1]
    target = f"{cfg['ssh_user']}@{host}"

    if not public_dir.is_dir() or not any(public_dir.iterdir()):
        emit_error("error", "output_missing", f"{public_dir} missing or empty; run the site build first")
        return 1

    remote_path = f"{cfg['remote_base']}/{cfg['remote_name']}"

    remote_script = REMOTE_SCRIPT.format(**cfg)

    # ssh 把命令参数拼接后交给远端 shell 执行；stdin 留给 tar 数据流。
    proc = subprocess.Popen(["ssh", target, remote_script], stdin=subprocess.PIPE)
    assert proc.stdin is not None

    try:
        # arcname="." 使压缩包内不含最外层 public 目录
        with tarfile.open(fileobj=proc.stdin, mode="w:gz") as tar:
            tar.add(public_dir, arcname=".")
        proc.stdin.close()
    except BrokenPipeError:
        # ssh 连接或远端脚本提前失败，退出码在 wait() 中统一报告
        pass

    rc = proc.wait()
    if rc != 0:
        emit_error("error", "ssh_failed", f"ssh exited with code {rc}", exit_code=rc)
        return 1

    emit({"ok": True, "deployed": True, "source": str(public_dir), "target": target, "remote": remote_path})
    return 0


if __name__ == "__main__":
    sys.exit(main())

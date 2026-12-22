"""Local sync orchestrator: push source to a Linux server/build host, or pack a FreeFileSync-compatible archive.

Uses lxml (via sync_ffs.py) for FreeFileSync XML generation; the bundled sync_build.pyz embeds sync_bundle.py and pathspec.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipapp
import zipfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import BinaryIO

import pathspec

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    tomllib = None  # type: ignore[assignment]

from sync_bundle import (
    ASSET_DIR,
    FILES_MANIFEST,
    PAYLOAD_MANIFEST,
    PROTECT_MANIFEST,
    PYZ_NAME,
    SCHEMA_VERSION,
    BundleError,
    IgnoreRuleSet,
    Parser,
    collect_candidates,
    compute_stale_files,
    emit,
    emit_error,
    load_ignore_stack,
    parse_ignore_lines,
    run_apply,
    run_extract_resources,
    validate_rel_path,
)
from sync_ffs import COMPARE_VARIANTS, DELETION_POLICIES, SYNC_VARIANTS, FfsFilterSet, collect_ffs_filters, collect_ffs_filters_from_lines, write_ffs_bundle

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BUILD_COMMAND = "uv run --project .scripts just build"
USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
HOST_RE = re.compile(r"^[A-Za-z0-9._:[\]-]+$")
ENV_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")
SLUG_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")


class ConfigError(ValueError):
    """Invalid sync configuration or unsafe path."""


class HostEnvMissingError(ConfigError):
    """The environment variable named by host_env is empty."""


class NoFilesError(ConfigError):
    """No transferable files remain after applying ignore rules."""


@dataclass(frozen=True)
class SshSettings:
    ssh_user: str
    host_env: str
    remote_base: str
    remote_name: str
    build_command: str

    @property
    def remote_dir(self) -> str:
        return f"{self.remote_base}/{self.remote_name}"


@dataclass(frozen=True)
class SyncPlan:
    repo_root: Path
    mode: str
    project: str
    files: tuple[str, ...]
    protected: tuple[str, ...]
    skipped_protected: tuple[str, ...]
    excluded: tuple[str, ...]
    total_bytes: int
    using_git: bool
    dry_run: bool
    sync_variant: str
    compare: str
    deletion_policy: str
    versioning_folder: str
    exclude_rules: IgnoreRuleSet
    protect_rules: IgnoreRuleSet
    raw_exclude_rules: tuple[str, ...]
    raw_protect_rules: tuple[str, ...]
    archive_path: Path | None = None
    archive_format: str | None = None
    ssh: SshSettings | None = None
    host: str | None = None
    build_command: str | None = None

    @property
    def target(self) -> str | None:
        return f"{self.ssh.ssh_user}@{self.host}" if self.ssh and self.host else None


# ===== 配置与计划 =====


PROJECT_NAME_SOURCES = ("pyproject.toml", "app/pyproject.toml")


def _pyproject_project_name(path: Path) -> str:
    if not path.is_file():
        return ""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return ""
    project = data.get("project")
    return str(project.get("name", "")) if isinstance(project, dict) else ""


def default_project_name(repo_root: Path) -> str:
    raw = next((name for rel in PROJECT_NAME_SOURCES if (name := _pyproject_project_name(repo_root / rel))), "")
    slug = SLUG_SAFE_RE.sub("-", raw or repo_root.name).strip(".-")
    return slug or "project"


def _validate_remote_segment(value: str, field_name: str, allow_nested: bool) -> str:
    cleaned = value.strip().strip("/")
    parts = cleaned.split("/")
    invalid = not cleaned or cleaned.startswith(("~", "-")) or "\n" in cleaned or "\r" in cleaned or any(part in ("", ".", "..") for part in parts) or (not allow_nested and len(parts) != 1)
    if invalid:
        raise ConfigError(f"{field_name} must be a safe relative path under $HOME: {value!r}")
    return cleaned


def _as_pattern_list(data: dict[str, object], key: str) -> list[str]:
    value = data.get(key, [])
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigError(f"sync.config.toml {key} must be an array of strings")
    return list(value)


def _load_toml(config_path: Path) -> dict[str, object]:
    if not config_path.is_file():
        return {}
    try:
        return tomllib.loads(config_path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{config_path.name} is not valid TOML: {exc}") from exc
    except OSError as exc:
        raise ConfigError(f"cannot read {config_path}: {exc}") from exc


def _read_text_list(path: Path, explicit: bool, label: str) -> list[str]:
    if path.is_file():
        return path.read_text(encoding="utf-8").splitlines()
    if explicit:
        raise ConfigError(f"{label} file does not exist: {path}")
    return []


def resolve_archive_format(out_path: Path, explicit: str | None) -> str:
    if explicit:
        return explicit
    return "zip" if out_path.name.lower().endswith(".zip") else "tar.gz"


def default_archive_path(repo_root: Path) -> Path:
    return repo_root / f"{default_project_name(repo_root)}-sync.tar.gz"


def _resolve_variant_options(args: argparse.Namespace, raw_config: dict[str, object], mode: str) -> tuple[str, str, str, str]:
    sync_variant = "mirror" if args.mirror else (args.sync_variant or str(raw_config.get("sync_variant", "update"))).strip()
    if sync_variant not in SYNC_VARIANTS:
        raise ConfigError(f"unsupported sync_variant: {sync_variant}")
    compare = (args.compare or str(raw_config.get("compare", "content"))).strip()
    if compare not in COMPARE_VARIANTS:
        raise ConfigError(f"unsupported compare variant: {compare}")
    default_policy = "recycle-bin" if mode == "archive" else "permanent"
    deletion_policy = (args.deletion_policy or str(raw_config.get("deletion_policy", default_policy))).strip()
    if deletion_policy not in DELETION_POLICIES:
        raise ConfigError(f"unsupported deletion_policy: {deletion_policy}")
    versioning_folder = (args.versioning_folder or str(raw_config.get("versioning_folder", ""))).strip()
    if deletion_policy == "versioning" and not versioning_folder:
        raise ConfigError("deletion_policy versioning requires --versioning-folder")
    return sync_variant, compare, deletion_policy, versioning_folder


def _resolve_ssh_settings(args: argparse.Namespace, raw_config: dict[str, object], repo_root: Path, dry_run: bool) -> SshSettings:
    ssh_user = (args.ssh_user if args.ssh_user is not None else str(raw_config.get("ssh_user", ""))).strip()
    host_env = (args.host_env if args.host_env is not None else str(raw_config.get("host_env", ""))).strip()
    if not USERNAME_RE.fullmatch(ssh_user) or ssh_user.startswith("-"):
        raise ConfigError("ssh_user is missing or invalid (set it in sync.config.toml or pass --ssh-user)")
    if not ENV_NAME_RE.fullmatch(host_env):
        raise ConfigError("host_env is missing or invalid (set it in sync.config.toml or pass --host-env)")
    remote_base = args.remote_base if args.remote_base is not None else str(raw_config.get("remote_base", "builds"))
    remote_name = args.remote_name if args.remote_name is not None else str(raw_config.get("remote_name", "") or default_project_name(repo_root))
    build_command = (args.cmd if args.cmd is not None else str(raw_config.get("build_command", "") or DEFAULT_BUILD_COMMAND)).strip()
    if not build_command and not args.no_build:
        raise ConfigError("build_command must not be empty (or pass --no-build)")
    settings = SshSettings(
        ssh_user=ssh_user,
        host_env=host_env,
        remote_base=_validate_remote_segment(remote_base, "remote_base", allow_nested=True),
        remote_name=_validate_remote_segment(remote_name, "remote_name", allow_nested=False),
        build_command=build_command,
    )
    host = os.environ.get(host_env, "").strip().rsplit("@", 1)[-1]
    if not host and dry_run:
        return settings
    if not host:
        raise HostEnvMissingError(f"environment variable {host_env} is empty")
    if not HOST_RE.fullmatch(host) or host.startswith("-"):
        raise ConfigError(f"environment variable {host_env} does not contain a valid host name or IP")
    return settings


def _collect_existing_files(repo_root: Path, candidates: list[str], archive_path: Path | None, resolved_root: Path) -> list[str]:
    existing = [rel for rel in candidates if not (archive_path is not None and (repo_root / rel) == archive_path) and ((repo_root / rel).is_file() or (repo_root / rel).is_symlink())]
    unsafe = next((rel for rel in existing if (full := repo_root / rel).resolve() != full and not full.resolve().is_relative_to(resolved_root)), None)
    if unsafe:
        raise ConfigError(f"refusing to follow symlink outside repo root: {unsafe}")
    return existing


def build_plan(args: argparse.Namespace) -> SyncPlan:
    repo_root = args.repo_root.expanduser().resolve()
    if not repo_root.is_dir():
        raise ConfigError(f"repo root does not exist: {repo_root}")

    ignore_lines = _read_text_list((args.ignore_file or repo_root / ".syncignore").expanduser().resolve(), args.ignore_file is not None, "ignore")
    protect_lines = _read_text_list((args.protect_file or repo_root / ".syncprotect").expanduser().resolve(), args.protect_file is not None, "protect")
    raw_config = _load_toml((args.config or repo_root / "sync.config.toml").expanduser().resolve())
    all_exclude_lines = (*ignore_lines, *_as_pattern_list(raw_config, "exclude"), *(args.exclude or ()))
    all_protect_lines = (*protect_lines, *_as_pattern_list(raw_config, "protect"), *(args.protect or ()))
    exclude_rules = parse_ignore_lines("\n".join(all_exclude_lines))
    protect_rules = parse_ignore_lines("\n".join(all_protect_lines))
    sync_variant, compare, deletion_policy, versioning_folder = _resolve_variant_options(args, raw_config, args.mode)

    archive_path: Path | None = None
    archive_format: str | None = None
    ssh: SshSettings | None = None
    host: str | None = None
    build_command: str | None = None
    if args.mode == "archive":
        configured_out = str(raw_config.get("out", "") or "").strip()
        out_path = args.out if args.out is not None else (Path(configured_out) if configured_out else None)
        archive_path = (out_path or default_archive_path(repo_root)).expanduser()
        archive_path = archive_path if archive_path.is_absolute() else (repo_root / archive_path).resolve()
        archive_format = resolve_archive_format(archive_path, args.format)
        build_command = (args.cmd if args.cmd is not None else str(raw_config.get("build_command", ""))).strip() or None
    else:
        ssh = _resolve_ssh_settings(args, raw_config, repo_root, args.dry_run)
        host_env = ssh.host_env
        host = os.environ.get(host_env, "").strip().rsplit("@", 1)[-1] or (f"<${host_env}>" if args.dry_run else "")
        build_command = ssh.build_command

    candidates, using_git = collect_candidates(repo_root, use_git=not args.no_git)
    existing = _collect_existing_files(repo_root, candidates, archive_path, repo_root.resolve())
    classified = [(rel, exclude_rules.matches(rel), protect_rules.matches(rel)) for rel in existing]
    excluded = tuple(rel for rel, is_excluded, _ in classified if is_excluded)
    kept = tuple(rel for rel, is_excluded, _ in classified if not is_excluded)
    protected = tuple(rel for rel, is_excluded, is_protected in classified if not is_excluded and is_protected)
    if not kept:
        raise NoFilesError("no files left to sync after applying .gitignore and .syncignore")

    skipped_protected = protected if args.mode == "archive" and not args.include_protected else ()
    skipped_set = set(skipped_protected)
    transfer_files = tuple(rel for rel in kept if rel not in skipped_set)
    if not transfer_files:
        raise NoFilesError("all files are protected and omitted; pass --include-protected to pack a first-time bundle")
    total_bytes = sum((repo_root / rel).stat().st_size for rel in transfer_files)

    return SyncPlan(
        repo_root=repo_root,
        mode=args.mode,
        project=default_project_name(repo_root),
        files=transfer_files,
        protected=tuple(sorted(protected)),
        skipped_protected=tuple(sorted(skipped_protected)),
        excluded=tuple(sorted(excluded)),
        total_bytes=total_bytes,
        using_git=using_git,
        dry_run=args.dry_run,
        sync_variant=sync_variant,
        compare=compare,
        deletion_policy=deletion_policy,
        versioning_folder=versioning_folder,
        exclude_rules=exclude_rules,
        protect_rules=protect_rules,
        raw_exclude_rules=tuple(all_exclude_lines),
        raw_protect_rules=tuple(all_protect_lines),
        archive_path=archive_path,
        archive_format=archive_format,
        ssh=ssh,
        host=host,
        build_command=build_command,
    )


# ===== 负载、打包与 FreeFileSync 配置 =====


def build_pyz_bytes() -> bytes:
    """Pack sync_bundle.py, embedded pathspec and assets/ into a self-contained Python zipapp."""
    script_dir = Path(__file__).resolve().parent
    assets_dir = script_dir / ASSET_DIR
    pathspec_dir = Path(pathspec.__file__).resolve().parent
    buffer = io.BytesIO()
    with tempfile.TemporaryDirectory(prefix="sync-pyz-") as tmp:
        source_dir = Path(tmp)
        shutil.copyfile(script_dir / "sync_bundle.py", source_dir / "__main__.py")
        shutil.copytree(pathspec_dir, source_dir / "pathspec", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        if assets_dir.is_dir():
            shutil.copytree(assets_dir, source_dir / ASSET_DIR)
        zipapp.create_archive(source_dir, buffer, interpreter="/usr/bin/env python3", compressed=True)
    return buffer.getvalue()


def _ffs_filters(plan: SyncPlan) -> FfsFilterSet:
    info = collect_ffs_filters(plan.repo_root, plan.raw_exclude_rules, plan.raw_protect_rules)
    extra = ("sync.ffs_db", "sync.ffs_lock", f".{plan.project}.sync", FILES_MANIFEST, PROTECT_MANIFEST)
    return replace(info, hard_excludes=tuple(dict.fromkeys((*extra, *info.hard_excludes))))


def payload_document(plan: SyncPlan, ffs_info: FfsFilterSet, *, delete: tuple[str, ...] = ()) -> dict[str, object]:
    return {
        "schema_version": SCHEMA_VERSION,
        "project": plan.project,
        "sync_variant": plan.sync_variant,
        "compare": plan.compare,
        "deletion_policy": plan.deletion_policy,
        "build_command": plan.build_command or "",
        "files": list(plan.files),
        "protected": list(plan.protected),
        "delete": list(delete),
        "rules": {
            "gitignore": [{"base": source.base, "lines": list(source.lines)} for source in ffs_info.gitignore_sources],
            "exclude": list(plan.raw_exclude_rules),
            "protect": list(plan.raw_protect_rules),
        },
        "ffs": {"positive_excludes": list(ffs_info.positive_excludes), "negated_includes": list(ffs_info.negated_includes), "hard_excludes": list(ffs_info.hard_excludes)},
    }


def _write_ffs_for_plan(plan: SyncPlan, ffs_info: FfsFilterSet, out_dir: Path, *, archive_name: str = "", stage_only: bool = False) -> dict[str, str]:
    return write_ffs_bundle(
        out_dir,
        project=plan.project,
        sync_variant=plan.sync_variant,
        compare=plan.compare,
        deletion_policy=plan.deletion_policy,
        versioning_folder=plan.versioning_folder,
        positive_excludes=ffs_info.positive_excludes,
        negated_includes=ffs_info.negated_includes,
        hard_excludes=ffs_info.hard_excludes,
        protected=plan.protected,
        post_sync_command="" if stage_only else (plan.build_command or ""),
        write_launchers=True,
        archive_name=archive_name,
    )


def _write_sync_metadata(plan: SyncPlan, ffs_info: FfsFilterSet, out_dir: Path, *, delete: tuple[str, ...] = (), stage_only: bool = False, archive_name: str = "") -> dict[str, str]:
    payload = json.dumps(payload_document(plan, ffs_info, delete=delete), ensure_ascii=False, indent=2)
    (out_dir / PAYLOAD_MANIFEST).write_text(payload, encoding="utf-8", newline="\n")
    (out_dir / PYZ_NAME).write_bytes(build_pyz_bytes())
    return _write_ffs_for_plan(plan, ffs_info, out_dir, archive_name=archive_name, stage_only=stage_only)


def _stage_source_files(plan: SyncPlan, files_dir: Path) -> None:
    for rel in plan.files:
        target = files_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(plan.repo_root / rel, target)


def _write_archive_file(stage: Path, dest: Path, fmt: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    entries = sorted(path for path in stage.rglob("*") if path.is_file())
    if fmt == "zip":
        with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for path in entries:
                zf.write(path, arcname=path.relative_to(stage).as_posix())
    else:
        with tarfile.open(dest, mode="w:gz") as tf:
            for path in entries:
                tf.add(path, arcname=path.relative_to(stage).as_posix(), recursive=False)


def write_archive(plan: SyncPlan, dest: Path, fmt: str) -> dict[str, object]:
    ffs_info = _ffs_filters(plan)
    with tempfile.TemporaryDirectory(prefix="sync-package-") as tmp:
        stage = Path(tmp) / "package"
        _stage_source_files(plan, stage / "files")
        ffs_names = _write_sync_metadata(plan, ffs_info, stage, archive_name=dest.name)
        _write_archive_file(stage, dest, fmt)
    return {
        "ffs_gui": ffs_names["gui"],
        "ffs_batch": ffs_names["batch"],
        "launcher_cmd": ffs_names["launcher_cmd"],
        "launcher_sh": ffs_names["launcher_sh"],
        "readme": ffs_names["readme"],
        "pyz": PYZ_NAME,
        "warnings": list(ffs_info.warnings),
    }


# ===== SSH 远端同步 =====


REMOTE_SCRIPT = """\
set -eu
export LC_ALL=C
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
base="$HOME"/{remote_base_q}
dest="$base"/{remote_name_q}
incoming="$base"/.{remote_name_q}.incoming
mkdir -p "$base"
tmp=$(mktemp -d "$base"/.{remote_name_q}.sync.XXXXXX)
trap 'rm -rf "$tmp"' EXIT
tar -xzf - -C "$tmp"
if [ "{stage_only}" = "1" ]; then
  rm -rf "$incoming"
  mv "$tmp/files" "$incoming"
  cp "$tmp/{pyz_name}" "$base"/{remote_name_q}.pyz
  if [ -f "$tmp/{ffs_gui}" ]; then cp "$tmp/{ffs_gui}" "$base"/{ffs_gui}; fi
  if [ -f "$tmp/{ffs_batch}" ]; then cp "$tmp/{ffs_batch}" "$base"/{ffs_batch}; fi
  rm -rf "$tmp"
  trap - EXIT
  echo "sync_build: staged incoming snapshot at $incoming" >&2
  exit 0
fi
if [ ! -d "$dest" ]; then mkdir -p "$dest"; fi
if command -v python3 >/dev/null 2>&1; then
  python3 "$tmp/{pyz_name}" --mode apply-bundle --bundle "$tmp" --dest "$dest"
elif command -v python >/dev/null 2>&1; then
  python "$tmp/{pyz_name}" --mode apply-bundle --bundle "$tmp" --dest "$dest"
else
  echo "sync_build: python3/python not found on remote host (Python 3.11+ required; sync_build.pyz is self-contained)" >&2
  exit 1
fi
rm -rf "$tmp"
trap - EXIT
cd "$dest"
{build_step}
"""


def render_remote_script(ssh: SshSettings, plan: SyncPlan, *, stage_only: bool = False, build: bool = True) -> str:
    if stage_only:
        build_step = 'echo "sync_build: skip build in stage-only mode" >&2'
    elif build:
        build_step = f'echo "sync_build: running build in $dest" >&2\n( {ssh.build_command} )'
    else:
        build_step = 'echo "sync_build: synced $dest (build skipped)" >&2'
    return REMOTE_SCRIPT.format(
        remote_base_q=shlex.quote(ssh.remote_base),
        remote_name_q=shlex.quote(ssh.remote_name),
        stage_only="1" if stage_only else "0",
        pyz_name=PYZ_NAME,
        ffs_gui=f"{plan.project}.ffs_gui",
        ffs_batch=f"{plan.project}.ffs_batch",
        build_step=build_step,
    )


def stream_payload(stdin: BinaryIO, plan: SyncPlan, *, delete: tuple[str, ...] = (), stage_only: bool = False) -> None:
    """Stream a tar.gz containing files/, sync_build.pyz, .sync-payload.json and FreeFileSync configs."""
    ffs_info = _ffs_filters(plan)
    with tempfile.TemporaryDirectory(prefix="sync-ffs-send-") as send_tmp:
        send_dir = Path(send_tmp)
        ffs_names = _write_sync_metadata(plan, ffs_info, send_dir, delete=delete, stage_only=stage_only)
        generated = (PAYLOAD_MANIFEST, PYZ_NAME, ffs_names["gui"], ffs_names["batch"], ffs_names["launcher_cmd"], ffs_names["launcher_sh"], ffs_names["readme"])
        with tarfile.open(fileobj=stdin, mode="w:gz") as tf:
            for rel in plan.files:
                tf.add(plan.repo_root / rel, arcname=f"files/{rel}", recursive=False)
            for name in generated:
                tf.add(send_dir / name, arcname=name, recursive=False)


def _safe_remote_rel(item: str) -> str | None:
    try:
        return validate_rel_path(item.removeprefix("./"))
    except BundleError:
        return None


def _remote_mirror_delete(ssh_bin: str, target: str, plan: SyncPlan) -> list[str] | None:
    assert plan.ssh is not None
    dest_expr = f'"$HOME"/{shlex.quote(plan.ssh.remote_base)}/{shlex.quote(plan.ssh.remote_name)}'
    probe_cmd = f"if [ -d {dest_expr} ]; then cd {dest_expr} && find . -name .git -prune -o \\( -type f -o -type l \\) -print0; fi"
    probe = subprocess.run([ssh_bin, target, probe_cmd], capture_output=True, check=False)
    if probe.returncode != 0:
        emit_error("error", "ssh_failed", f"failed to list remote files (exit {probe.returncode})", exit_code=probe.returncode)
        return None
    remote_files = [rel for item in probe.stdout.decode("utf-8", errors="surrogateescape").split("\0") if item and (rel := _safe_remote_rel(item)) is not None]
    return compute_stale_files(
        plan.repo_root,
        plan.files,
        ignore_stack=load_ignore_stack(plan.repo_root),
        exclude_rules=plan.exclude_rules,
        protect_rules=plan.protect_rules,
        extra_protected=plan.protected,
        candidate_files=remote_files,
    )


def run_ssh_sync(plan: SyncPlan, args: argparse.Namespace) -> int:
    assert plan.ssh is not None
    ssh_bin = shutil.which("ssh")
    if ssh_bin is None:
        emit_error("error", "ssh_missing", "ssh executable not found on PATH")
        return 1
    target = f"{plan.ssh.ssh_user}@{plan.host}"
    delete: tuple[str, ...] = ()
    if args.mirror and not args.stage_only:
        delete_result = _remote_mirror_delete(ssh_bin, target, plan)
        if delete_result is None:
            return 1
        delete = tuple(delete_result)

    try:
        log_fd: int | None = sys.stderr.fileno()
    except (AttributeError, io.UnsupportedOperation):
        log_fd = None
    proc = subprocess.Popen([ssh_bin, target, render_remote_script(plan.ssh, plan, stage_only=args.stage_only, build=not args.no_build)], stdin=subprocess.PIPE, stdout=log_fd)
    assert proc.stdin is not None
    stream_error: OSError | None = None
    try:
        stream_payload(proc.stdin, plan, delete=delete, stage_only=args.stage_only)
        proc.stdin.close()
    except BrokenPipeError:
        pass
    except OSError as exc:
        stream_error = exc
        try:
            proc.stdin.close()
        except OSError:
            pass
        proc.terminate()
    rc = proc.wait()
    if rc != 0:
        emit_error("error", "ssh_failed", f"ssh or remote build exited with code {rc}", exit_code=rc)
        return 1
    if stream_error is not None:
        emit_error("error", "sync_failed", f"failed to stream source files: {stream_error}")
        return 1
    return 0


# ===== 本地 write-ffs =====


def _load_payload_json(path: Path) -> dict[str, object]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def run_write_ffs(args: argparse.Namespace) -> int:
    out_dir = (args.out or Path(".")).expanduser().resolve()
    payload = _load_payload_json(out_dir / PAYLOAD_MANIFEST)
    project = args.project or str(payload.get("project") or out_dir.name)
    sync_variant = "mirror" if args.mirror else (args.sync_variant or str(payload.get("sync_variant") or "update"))
    if sync_variant not in SYNC_VARIANTS:
        emit_error("error", "config_invalid", f"unsupported sync_variant: {sync_variant}")
        return 1
    compare = args.compare or str(payload.get("compare") or "content")
    deletion_policy = args.deletion_policy or str(payload.get("deletion_policy") or "recycle-bin")
    rules = payload.get("rules") if isinstance(payload.get("rules"), dict) else {}
    ffs_payload = payload.get("ffs") if isinstance(payload.get("ffs"), dict) else {}
    warnings: list[str] = []
    positive_excludes = [str(item) for item in ffs_payload.get("positive_excludes", []) if isinstance(item, str)]
    negated_includes = [str(item) for item in ffs_payload.get("negated_includes", []) if isinstance(item, str)]
    hard_excludes = ["sync.ffs_db", "sync.ffs_lock", FILES_MANIFEST, PROTECT_MANIFEST, *(str(item) for item in ffs_payload.get("hard_excludes", []) if isinstance(item, str))]
    if args.exclude:
        extra_excludes, extra_includes, extra_warnings = collect_ffs_filters_from_lines(args.exclude)
        positive_excludes = list(dict.fromkeys([*positive_excludes, *extra_excludes]))
        negated_includes = list(dict.fromkeys([*negated_includes, *extra_includes]))
        warnings.extend(extra_warnings)
    protect_lines = [str(item) for item in rules.get("protect", []) if isinstance(item, str)] + list(args.protect or ())
    protect_translated, _, protect_warnings = collect_ffs_filters_from_lines(protect_lines)
    warnings.extend(protect_warnings)
    hard_excludes = list(dict.fromkeys([*hard_excludes, *protect_translated]))
    protected = [str(item) for item in payload.get("protected", [])] if isinstance(payload.get("protected"), list) else []
    if args.target:
        left = str(args.left or (out_dir / "files" if (out_dir / "files").is_dir() else out_dir))
        right = str(args.target)
        write_launchers = False
    else:
        left, right, write_launchers = str(args.left or "%SYNC_LEFT%"), str(args.right or "%SYNC_RIGHT%"), True
    try:
        written = write_ffs_bundle(
            out_dir,
            project=project,
            sync_variant=sync_variant,
            compare=compare,
            deletion_policy=deletion_policy,
            versioning_folder="",
            positive_excludes=positive_excludes,
            negated_includes=negated_includes,
            hard_excludes=hard_excludes,
            protected=protected,
            post_sync_command=args.cmd if args.cmd is not None else str(payload.get("build_command") or ""),
            left=left,
            right=right,
            write_launchers=write_launchers,
        )
    except (BundleError, OSError) as exc:
        emit_error("error", "write_ffs_failed", str(exc))
        return 1
    emit({"ok": True, "mode": "write-ffs", "out": str(out_dir), "project": project, "variant": sync_variant, "written": written, "warnings": warnings})
    return 0


# ===== CLI =====


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=ROOT, help="repository root (default: parent of .scripts/)")
    parser.add_argument("--mode", choices=("ssh", "archive", "apply", "write-ffs", "extract-resources"), default="ssh", help="sync mode (default: ssh)")
    parser.add_argument("--config", type=Path, default=None, help="sync config TOML path (default: <repo-root>/sync.config.toml)")
    parser.add_argument("--ignore-file", type=Path, default=None, help="extra exclude rules in .gitignore syntax (default: <repo-root>/.syncignore)")
    parser.add_argument("--protect-file", type=Path, default=None, help="never-overwrite protect rules in .gitignore syntax (default: <repo-root>/.syncprotect)")
    parser.add_argument(
        "--out", type=Path, default=None, help="archive output path (--mode archive, default: <repo-root>/<project>-sync.tar.gz) or output directory (--mode write-ffs/extract-resources)"
    )
    parser.add_argument("--format", choices=("zip", "tar.gz"), default=None, help="archive format (default: tar.gz; inferred from --out suffix, .zip uses zip)")
    parser.add_argument("--include-protected", action="store_true", help="archive mode: include protected config files in files/")
    parser.add_argument("--sync-variant", choices=SYNC_VARIANTS, default=None, help="FreeFileSync sync variant: update (default), mirror, two-way")
    parser.add_argument("--mirror", action="store_true", help="shortcut for --sync-variant mirror")
    parser.add_argument("--compare", choices=tuple(COMPARE_VARIANTS), default=None, help="FreeFileSync compare variant (default: content)")
    parser.add_argument("--deletion-policy", choices=tuple(DELETION_POLICIES), default=None, help="FreeFileSync deletion policy: recycle-bin (archive default), permanent (ssh default), versioning")
    parser.add_argument("--versioning-folder", default=None, help="versioning folder when --deletion-policy versioning")
    parser.add_argument("--exclude", action="append", default=None, help="extra gitignore-style exclude pattern (repeatable)")
    parser.add_argument("--protect", action="append", default=None, help="extra gitignore-style protect pattern (repeatable)")
    parser.add_argument("--ssh-user", default=None, help="override ssh_user from sync.config.toml")
    parser.add_argument("--host-env", default=None, help="override host_env from sync.config.toml")
    parser.add_argument("--remote-base", default=None, help="override remote_base under $HOME (default: builds)")
    parser.add_argument("--remote-name", default=None, help="override remote_name under $HOME/<remote_base>")
    parser.add_argument("--cmd", default=None, help=f"remote/target build command (default: config build_command or {DEFAULT_BUILD_COMMAND!r})")
    parser.add_argument("--no-build", action="store_true", help="ssh mode: sync source only, do not run the remote build command")
    parser.add_argument("--stage-only", action="store_true", help="ssh mode: stage incoming snapshot + FreeFileSync configs without applying/building")
    parser.add_argument("--archive", type=Path, default=None, help="archive file to apply (--mode apply)")
    parser.add_argument("--dest", type=Path, default=None, help="target directory (--mode apply)")
    parser.add_argument("--target", type=Path, default=None, help="target project directory to bake into literal paths (--mode write-ffs)")
    parser.add_argument("--left", default=None, help="override FreeFileSync Left path phrase (--mode write-ffs)")
    parser.add_argument("--right", default=None, help="override FreeFileSync Right path phrase (--mode write-ffs)")
    parser.add_argument("--project", default=None, help="project name override (--mode write-ffs)")
    parser.add_argument("--no-git", action="store_true", help="skip git ls-files and collect files with the built-in .gitignore walker")
    parser.add_argument("--dry-run", action="store_true", help="print the plan JSON without writing an archive, connecting over SSH, or modifying files")
    return parser


def main(argv: list[str] | None = None) -> int:
    if tomllib is None:
        emit_error("error", "python_too_old", "sync_build.py requires Python 3.11+ (run inside the .scripts uv environment)")
        return 1
    args = build_parser().parse_args(argv)
    handlers = {"apply": run_apply, "extract-resources": run_extract_resources, "write-ffs": run_write_ffs}
    if (handler := handlers.get(args.mode)) is not None:
        return handler(args)

    try:
        plan = build_plan(args)
    except HostEnvMissingError as exc:
        emit_error("error", "host_env_missing", str(exc))
        return 1
    except NoFilesError as exc:
        emit_error("error", "no_files", str(exc))
        return 1
    except (ConfigError, BundleError, OSError) as exc:
        emit_error("error", "config_invalid", str(exc))
        return 1

    ffs_info = _ffs_filters(plan)
    summary: dict[str, object] = {
        "ok": True,
        "mode": plan.mode,
        "dry_run": plan.dry_run,
        "using_git": plan.using_git,
        "project": plan.project,
        "sync_variant": plan.sync_variant,
        "compare": plan.compare,
        "deletion_policy": plan.deletion_policy,
        "count": len(plan.files),
        "bytes": plan.total_bytes,
        "files": list(plan.files),
        "excluded": list(plan.excluded),
        "protected": list(plan.protected),
        "warnings": list(ffs_info.warnings),
    }

    if plan.mode == "archive":
        assert plan.archive_path is not None and plan.archive_format is not None
        summary.update({"archive": str(plan.archive_path), "format": plan.archive_format, "skipped_protected": list(plan.skipped_protected)})
        if plan.dry_run:
            summary.update(
                {
                    "ffs": {
                        "ffs_gui": f"{plan.project}.ffs_gui",
                        "ffs_batch": f"{plan.project}.ffs_batch",
                        "launcher_cmd": "apply-sync.cmd",
                        "launcher_sh": "apply-sync.sh",
                        "readme": "SYNC-README.md",
                        "pyz": PYZ_NAME,
                    },
                    "warnings": list(ffs_info.warnings),
                }
            )
            emit(summary)
            return 0
        try:
            ffs_info = write_archive(plan, plan.archive_path, plan.archive_format)
        except (ConfigError, BundleError, OSError) as exc:
            emit_error("error", "archive_failed", f"failed to write {plan.archive_path}: {exc}")
            return 1
        summary.update({"ffs": ffs_info, "warnings": ffs_info.get("warnings", [])})
        emit(summary)
        return 0

    assert plan.ssh is not None
    summary.update(
        {
            "target": plan.target,
            "remote": plan.ssh.remote_dir,
            "build": None if (args.no_build or args.stage_only) else plan.ssh.build_command,
            "stage_only": bool(args.stage_only),
            "mirror": bool(args.mirror),
        }
    )
    if plan.dry_run:
        emit(summary)
        return 0
    if run_ssh_sync(plan, args) != 0:
        return 1
    emit(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())

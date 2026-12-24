#!/usr/bin/env python3
"""install_hugo.py — generated scaffold: install Hugo extended and Hextra into a site directory."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import itertools
import json
import os
import platform as platform_mod
import re
import shutil
import sqlite3
import string
import subprocess
import sys
import tarfile
import tempfile
import time
import unicodedata
import urllib.request
import zipfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from enum import Enum, StrEnum
from pathlib import Path, PurePosixPath
from typing import ClassVar, Protocol


_EMBEDDED_DATA = json.loads(
    "{\n"
    '  "install_hugo.json": {\n'
    '    "catalog": {\n'
    '      "component:hugo": "Hugo",\n'
    '      "component:hextra": "Hextra",\n'
    '      "component:d2": "d2",\n'
    '      "reason:not-installed": "未安装",\n'
    '      "reason:incomplete": "文件不完整",\n'
    '      "reason:up-to-date": "已是最新",\n'
    '      "reason:exact-version": "版本不同，换成指定版本",\n'
    '      "reason:major-version": "大版本不同，换成指定大版本",\n'
    '      "reason:upgrade": "需要升级",\n'
    '      "reason:foreign-satisfies": "复用已有安装",\n'
    '      "action:install": "安装",\n'
    '      "action:upgrade": "升级",\n'
    '      "action:reinstall": "重装",\n'
    '      "action:skip": "跳过",\n'
    '      "command.start": "{label}",\n'
    '      "command.done": "{label}：完成",\n'
    '      "label:download.batch": "下载 {count} 个文件（{tool}，{connections} 连接）",\n'
    '      "label:download.aria2": "使用 {tool} 下载",\n'
    '      "label:install.hugo": "下载 Hugo",\n'
    '      "label:install.hextra": "下载 Hextra",\n'
    '      "label:install.d2": "下载 d2",\n'
    '      "process.run": "{argv_text}",\n'
    '      "process.optional_failed": "可选步骤未成功：{code} {detail}",\n'
    '      "http.invalid_json": "响应不是合法 JSON，按「取不到」处理",\n'
    '      "http.failed": "请求失败：{url}（{error}: {detail}）",\n'
    '      "download.url": "下载：{url}",\n'
    '      "download.url_done": "已下载：{url}",\n'
    '      "download.url_failed": "该地址失败：{url}（{error}: {detail}）",\n'
    '      "download.aria2_exhausted": "下载器两种模式均失败，回退 urllib 单流下载",\n'
    '      "download.aria2_mode_failed": "{tool} {mode}下载失败：{code} {detail}",\n'
    '      "aria2.install_unsupported": "当前平台不自动安装下载器；本次回退 urllib 单流下载",\n'
    '      "aria2.install_dir_failed": "无法创建 {path}（{detail}），本次运行回退 urllib 单流下载",\n'
    '      "aria2.installed": "{tool} {version} 自动安装 -> {path}",\n'
    '      "aria2.install_failed": "{tool} 自动安装失败（{detail}）",\n'
    '      "verify.digest_skipped": "未取得校验清单，跳过 sha256 校验；网络恢复后重跑可补验",\n'
    '      "verify.digest_ok": "sha256 校验通过（{digest}…）",\n'
    '      "verify.digest_mismatch": "sha256 不符：{actual} ≠ {expected}，已丢弃，请重跑",\n'
    '      "verify.size_mismatch": "文件大小不符：{actual} ≠ {expected}，已丢弃，请重跑",\n'
    '      "cache.rebuilt": "版本缓存结构与本代码不符，已删除并重建：{path}",\n'
    '      "cache.read_failed": "版本缓存读取失败（忽略本次缓存）：{path}（{detail}）",\n'
    '      "cache.write_failed": "版本缓存写入失败（不影响本次运行）：{path}（{detail}）",\n'
    '      "cache.event_write_failed": "版本事件写入失败（不影响本次运行）：{path}（{detail}）",\n'
    '      "version.stale": "版本查询失败，沿用旧缓存：{key}（{detail}）",\n'
    '      "version.fallback": "版本查询失败，回退到 {version}（核对到 {checked_at}）：{key}",\n'
    '      "install.marker_write_failed": "版本记号写入失败（不影响使用）：{path}（{detail}）",\n'
    '      "hextra.version_missing": "Hextra 版本解析失败：既取不到上游最新版，也没有可用的兜底版本",\n'
    '      "hugo.force_system_note": "--force 只重装站点内副本；当前使用的是系统 Hugo，不会替换它；要强制站点副本加 --own",\n'
    '      "target.resolved": "{component} 目标版本：{version}",\n'
    '      "component.check": "{component}：{reason}（{path}）",\n'
    '      "component.act": "{component}：{reason}（{action}）",\n'
    '      "component.skip": "{component}：{reason}（{path}）",\n'
    '      "component.available": "{component} 已可用：{reason}（{path}）；要重装加 --force",\n'
    '      "component.available_plain": "{component}：{reason}（{path}）",\n'
    '      "component.installed": "已安装 {component} {version} -> {path}",\n'
    '      "install.start": "正在安装 {component} {version} -> {path}",\n'
    '      "plan.skip": "计划：{component} {reason}；不改它",\n'
    '      "plan.install": "计划：{component} {version} -> {path}",\n'
    '      "plan.urls": "下载：{urls_text}",\n'
    '      "plan.component": "计划：{component} {version} -> {path}",\n'
    '      "plan.component_reason": "计划：{component} {reason}",\n'
    '      "verify.ok": "{component} 就绪：{detail}",\n'
    '      "verify.done": "Hugo、Hextra 与 d2 已就绪（站点：{site}）",\n'
    '      "entry.retry_hint": "修好环境后直接重跑本脚本即可（幂等）",\n'
    '      "entry.cancelled": "已取消"\n'
    "    },\n"
    '    "errors": {\n'
    '      "site.missing": "站点目录不存在或不是目录：{site}（先建目录，或在命令里指向已有的站点目录）",\n'
    '      "hextra.version_unresolved": "Hextra 版本解析失败：既取不到上游最新版，也没有可用的兜底版本",\n'
    '      "hextra.archive_layout": "Hextra 压缩包结构意外：{entries}",\n'
    '      "verify.hugo_no_version": "验收失败：{binary} 取不到版本号",\n'
    '      "verify.hugo_too_old": "验收失败：{binary} 版本 {version} 低于最低要求 {minimum}",\n'
    '      "verify.hextra_incomplete": "验收失败：Hextra 主题不完整，缺 {missing}",\n'
    '      "verify.d2_not_running": "验收失败：d2 跑不起来（{binary}），重跑一次",\n'
    '      "download.all_failed": "所有下载地址均失败：{error}",\n'
    '      "process.failed": "命令失败（退出码 {returncode}）：{argv_text}——{tail}",\n'
    '      "process.timeout": "命令超时（{seconds} 秒）：{argv_text}",\n'
    '      "process.spawn_failed": "命令无法执行（{error}: {detail}）：{argv_text}",\n'
    '      "aria2.unavailable": "下载器不可用（自动安装失败），网络恢复后重跑",\n'
    '      "platform.unsupported_arch": "不支持的架构：{machine}（仅支持 amd64 / arm64）",\n'
    '      "version.empty": "{tool} 不能为空；示例：1.2.3 或 v1.2.3",\n'
    '      "version.invalid": "{tool} 只接受版本号或已登记的通道名；收到 {received}",\n'
    '      "version.fallback_date_invalid": "回退日期必须是 YYYY-MM-DD（收到 {checked_at} / {released_at}）",\n'
    '      "cli.bare_not_allowed": "多目标脚本必须写「名字=版本」，收到 {received}；示例：hugo=0.170.0",\n'
    '      "cli.tool_version_empty": "--tool-version 需要「版本」或「名字=版本」，收到 {received}",\n'
    '      "cli.unknown_tool": "--tool-version 里的工具名 {name} 不认识；可用：{allowed}",\n'
    '      "archive.member_missing": "{archive} 里没有预期的 {member}，压缩包结构可能已变化",\n'
    '      "archive.member_unreadable": "{archive} 里的 {member} 无法读取",\n'
    '      "archive.unsupported_format": "不支持的压缩包格式：{archive}（只支持 zip / tar / tar.gz / tar.xz / txz）",\n'
    '      "archive.corrupt": "{archive} 无法解析，下载可能已损坏：{detail}",\n'
    '      "release.no_asset": "{repo}：取不到匹配资产，也没有可用的回退版本",\n'
    '      "github.mirror_path_unsupported": "路径型 GitHub 镜像只支持 github.com 地址：{url}",\n'
    '      "install.system_path": "{name}：安装根 {home} 在系统全局目录里，脚本默认不写这类位置",\n'
    '      "install.form_invalid": "{name}：form 必须是 InstallForm，收到 {form}",\n'
    '      "install.entries_missing": "{name}：{form} 形态必须给出 entries",\n'
    '      "install.foreign_location": "检测到 {name} 安装在非官方位置：{paths}；本脚本只使用 {entry}，请先删除这些安装再重跑",\n'
    '      "env.windows_only": "此操作只在 Windows 上可用：{operation}",\n'
    '      "install.msi_missing": "MSI 不存在：{path}",\n'
    '      "install.msi_launch_failed": "{name} 的 MSI 静默安装启动失败（{detail}）。请双击运行 {path} 完成安装，然后重跑本脚本。",\n'
    '      "install.msi_failed": "{name} 的 MSI 静默安装未成功（退出码 {returncode}：{detail}）。请双击运行 {path} 完成安装，然后重跑本脚本。",\n'
    '      "archive.tar_missing": "ARM64 上解 .7z 需要系统自带的 tar.exe；当前 PATH 里找不到 tar",\n'
    '      "archive.sevenzip_missing": "未找到 7za，也没有检测到安装版 7-Zip / 7z-zstd / PeaZip 的 7z；先安装 7za 后重试",\n'
    '      "js.global_conflict_rejected": "检测到 npm / bun 全局安装；非交互运行需要 --replace-npm 明确同意卸载，或先手动处理",\n'
    '      "git.missing": "未找到 git；请先用包管理器安装（例如 sudo apt install git）",\n'
    '      "git.bash_missing": "检测到系统 Git：{path}，但找不到 Git Bash；请确认系统 Git 完整",\n'
    '      "git.verify_failed": "PortableGit 验收失败：{entry} 跑不起来，重跑本脚本",\n'
    '      "git.sfx_no_output": "自解压安装器未产出 PortableGit 目录",\n'
    '      "config.verify_failed": "配置文件写入后复核失败：{path}；请检查文件权限或格式后重跑"\n'
    "    },\n"
    '    "levels": {\n'
    '      "task": "[任务]",\n'
    '      "info": "[*]",\n'
    '      "ok": "[完成]",\n'
    '      "skip": "[跳过]",\n'
    '      "warn": "[!]",\n'
    '      "step": "[步骤]",\n'
    '      "command": "[执行]"\n'
    "    },\n"
    '    "cli_epilog": {\n'
    '      "defaults": "Hugo 只装到 <站点目录>/bin，Hextra 装到 <站点目录>/themes/hextra；PATH 上的系统 Hugo 不低于 {HUGO_MIN_VERSION} 时直接用它，不改系统那份。另外确保 d2 可用（编译流程图要用）：PATH 上已有够新的就复用，没有才装到 <站点目录>/bin。",\n'
    '      "installed": "系统 Hugo 可用且未指定版本、未加 --own→复用；指定版本或加 --own→只用站点副本；站点内同版→跳过；版本不同或加 --force→重装站点内副本；系统 Hugo 永远不会被替换。",\n'
    '      "uninstall": "删除 <站点目录>/bin 下的 Hugo 与 <站点目录>/themes/hextra；d2 与 Hugo 同目录（<站点目录>/bin），删目录即可。",\n'
    '      "examples": "python .init_hugo_env/install_hugo.py .web --check\\npython .init_hugo_env/install_hugo.py .web --tool-version hugo=0.170.0 --tool-version hextra=0.13.0"\n'
    "    }\n"
    "  }\n"
    "}\n"
)


# ===== MACHINE BRANCH =====
# --- generic: core.errors ---
class KitError(Exception):
    """Expected failure carrying a symbolic code and machine-readable details."""

    def __init__(self, code: str, **details: object) -> None:
        self.code = code
        self.details = dict(details)
        payload = json.dumps(self.details, ensure_ascii=True, sort_keys=True, default=str) if self.details else "{}"
        super().__init__(f"{code} {payload}")


class ManualStep(Exception):
    """Flow needs a human action; this is not an error."""

    def __init__(self, code: str, **details: object) -> None:
        self.code = code
        self.details = dict(details)
        payload = json.dumps(self.details, ensure_ascii=True, sort_keys=True, default=str) if self.details else "{}"
        super().__init__(f"{code} {payload}")


# --- generic: core.result ---


# --- generic: core.events ---
@dataclass(frozen=True)
class Event:
    """One machine event: a symbolic code, a level, and JSON-friendly fields."""

    code: str
    level: str = "info"
    data: dict = field(default_factory=dict)


class Reporter(Protocol):
    def emit(self, event: Event) -> None: ...


class Progress(Protocol):
    def tick(self) -> None: ...

    def clear(self) -> None: ...


class NullReporter:
    def emit(self, event: Event) -> None:
        return None


class NullProgress:
    def tick(self) -> None:
        return None

    def clear(self) -> None:
        return None


ProgressFactory = Callable[..., Progress]

_ACTIVE_REPORTER: Reporter = NullReporter()
_ACTIVE_PROGRESS_FACTORY: ProgressFactory = lambda code, data: NullProgress()


def set_runtime(reporter: Reporter | None = None, progress_factory: ProgressFactory | None = None) -> None:
    """Install the active reporter/progress factory; absent values fall back to no-ops."""
    global _ACTIVE_REPORTER, _ACTIVE_PROGRESS_FACTORY
    _ACTIVE_REPORTER = reporter if reporter is not None else NullReporter()
    _ACTIVE_PROGRESS_FACTORY = progress_factory if progress_factory is not None else (lambda code, data: NullProgress())


def get_reporter() -> Reporter:
    return _ACTIVE_REPORTER


def emit(level: str, event: str, /, **data: object) -> None:
    """Send one symbolic event to the active reporter.

    The event code is positional-only so that callers may pass ``code=...`` as
    event data (for example the symbolic code of a caught KitError).
    """
    _ACTIVE_REPORTER.emit(Event(code=event, level=level, data=dict(data)))


def make_progress(code: str, **data: object) -> Progress:
    """Create a progress handle for a long operation through the active factory."""
    return _ACTIVE_PROGRESS_FACTORY(code, dict(data))


# --- generic: core.platform ---
class Os(StrEnum):
    WINDOWS = "windows"
    LINUX = "linux"
    MACOS = "macos"


class Arch(StrEnum):
    AMD64 = "amd64"
    ARM64 = "arm64"


_ARCH_MAP = {"amd64": "amd64", "x86_64": "amd64", "arm64": "arm64", "aarch64": "arm64"}


@dataclass(frozen=True)
class Platform:
    """Operating system x machine architecture detected at process start."""

    os: Os
    arch: Arch

    def __post_init__(self) -> None:
        object.__setattr__(self, "os", Os(self.os))
        object.__setattr__(self, "arch", Arch(self.arch))

    @property
    def is_windows(self) -> bool:
        return self.os == Os.WINDOWS

    @property
    def is_linux(self) -> bool:
        return self.os == Os.LINUX

    @property
    def is_macos(self) -> bool:
        return self.os == Os.MACOS

    @property
    def is_amd64(self) -> bool:
        return self.arch == Arch.AMD64

    @property
    def is_arm64(self) -> bool:
        return self.arch == Arch.ARM64


def detect_os() -> Os:
    if os.name == "nt":
        return Os.WINDOWS
    return Os.MACOS if sys.platform == "darwin" else Os.LINUX


def detect_arch() -> Arch:
    if "arm" in os.environ.get("PROCESSOR_IDENTIFIER", "").lower():
        return Arch.ARM64
    machine = platform_mod.machine().lower()
    arch = _ARCH_MAP.get(machine)
    if arch is None:
        raise KitError("platform.unsupported_arch", machine=machine, supported=["amd64", "arm64"])
    return Arch(arch)


def detect_platform() -> Platform:
    return Platform(detect_os(), detect_arch())


PLATFORM = detect_platform()
IS_WINDOWS = PLATFORM.is_windows
IS_MACOS = PLATFORM.is_macos


# --- generic: core.paths ---
LOCAL_BIN = Path.home() / ".local" / "bin"
APP_DATA = Path(os.environ["APPDATA"]) if IS_WINDOWS else Path.home() / ".local" / "share"
LTCTM_HOME = APP_DATA / "LTCTM-softwares"
STAGING_DIR = LTCTM_HOME / "temp"
VERSION_CACHE_FILE = LTCTM_HOME / "version-cache.sqlite"
API_TIMEOUT = 30
VERSION_TTL = 3 * 24 * 60 * 60
VERSION_TTL_FAST = 2 * 60 * 60
WAIT_POLL = 0.12


# --- generic: core.version ---
def parse_version(text: str) -> tuple[int, ...]:
    """Extract the first dotted numeric version from arbitrary text."""
    matches = re.findall(r"\d+(?:\.\d+)+", text or "") or re.findall(r"\d+", text or "")
    return tuple(int(part) for part in matches[0].split(".")) if matches else ()


_VERSION_INPUT_RE = re.compile(r"^\d+(?:\.\d+)*(?:[-+][0-9A-Za-z.-]+)?$")


def normalize_version(text: str, *, prefixes: tuple[str, ...] = ("v",), channels: tuple[str, ...] = (), tool: str = "") -> str:
    """Normalize a requested version; raise KitError with a symbolic code when invalid."""
    value = text.strip()
    if not value:
        raise KitError("version.empty", tool=tool or "version")
    if value in channels:
        return value
    stripped = next((rest for prefix in prefixes if prefix and value.startswith(prefix) and (rest := value[len(prefix) :]) and _VERSION_INPUT_RE.match(rest)), None)
    if stripped is not None:
        return stripped
    if _VERSION_INPUT_RE.match(value):
        return value
    raise KitError("version.invalid", tool=tool or "version", received=text, channels=list(channels))


# --- generic: core.process ---
def run_long_command(argv: list, *, label: str, timeout: int | None = None, env: dict | None = None, **label_data: object) -> None:
    """Run a long command with folded output, symbolic events, and optional progress."""
    text_argv = [str(arg) for arg in argv]
    emit("command", "command.start", label=label, argv=text_argv, **label_data)
    progress = make_progress(label, **label_data)
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as log:
        try:
            process = subprocess.Popen(text_argv, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env=env)
        except OSError as exc:
            raise KitError("process.spawn_failed", label=label, argv=text_argv, error=type(exc).__name__, detail=str(exc), **label_data) from exc
        deadline = time.monotonic() + timeout if timeout else None
        try:
            _wait_for_process(process, deadline, timeout, label, label_data, progress, text_argv)
        except KeyboardInterrupt:
            process.kill()
            process.wait()
            progress.clear()
            raise
        if process.returncode != 0:
            log.seek(0)
            tail = " / ".join((log.read() or "").strip().splitlines()[-3:]) or "-"
            raise KitError("process.failed", label=label, argv=text_argv, returncode=process.returncode, tail=tail, **label_data)
    emit("ok", "command.done", label=label, **label_data)


def _wait_for_process(process, deadline: float | None, timeout: int | None, label: str, label_data: dict, progress, text_argv: list[str]) -> None:
    """Poll one process and raise the timeout error after killing it."""
    while process.poll() is None:
        if deadline is not None and time.monotonic() >= deadline:
            process.kill()
            process.wait()
            progress.clear()
            raise KitError("process.timeout", label=label, argv=text_argv, seconds=timeout, **label_data)
        progress.tick()
        time.sleep(WAIT_POLL)
    progress.clear()
    process.wait()


class Process:
    """Subprocess execution and executable lookup with symbolic events."""

    OUTPUT_TAIL = 4000

    @staticmethod
    def run(argv: list, *, check: bool = True, capture: bool = False, timeout: int | None = None, env: dict | None = None, stdin_text: str | None = None) -> subprocess.CompletedProcess:
        text_argv = [str(arg) for arg in argv]
        emit("command", "process.run", argv=text_argv)
        try:
            if capture:
                return Process._captured(text_argv, timeout=timeout, check=check, env=env, stdin_text=stdin_text)
            if Process._machine_stdout():
                return Process._folded(text_argv, timeout=timeout, check=check, env=env, stdin_text=stdin_text)
            return subprocess.run(text_argv, check=check, timeout=timeout, env=env, input=stdin_text, text=stdin_text is not None)
        except subprocess.CalledProcessError as exc:
            detail = ((exc.stderr or "") or (exc.output or "")).strip() if capture or Process._machine_stdout() else ""
            raise KitError("process.failed", argv=text_argv, returncode=exc.returncode, tail=detail or "-") from exc
        except subprocess.TimeoutExpired as exc:
            raise KitError("process.timeout", argv=text_argv, seconds=timeout) from exc
        except OSError as exc:
            raise KitError("process.spawn_failed", argv=text_argv, error=type(exc).__name__, detail=str(exc)) from exc

    @staticmethod
    def _machine_stdout() -> bool:
        """True when the active reporter owns stdout for machine events, so child output must be folded."""
        return bool(getattr(get_reporter(), "owns_stdout", False))

    @staticmethod
    def _folded(argv: list, *, timeout: int | None, check: bool, env: dict | None, stdin_text: str | None = None) -> subprocess.CompletedProcess:
        result = subprocess.run([str(arg) for arg in argv], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=env, input=stdin_text)
        Process._emit_output(argv, result)
        if check and result.returncode != 0:
            raise subprocess.CalledProcessError(result.returncode, argv, output=result.stdout, stderr=result.stderr)
        return result

    @staticmethod
    def _emit_output(argv: list, result: subprocess.CompletedProcess) -> None:
        raw = "\n".join(part for part in ((result.stdout or "").strip(), (result.stderr or "").strip()) if part)
        if not raw:
            return
        tail = raw[-Process.OUTPUT_TAIL :]
        emit("info", "process.output", argv=list(argv), output=tail, truncated=len(raw) > len(tail))

    @staticmethod
    def version_text(exe: str | Path, *args: str) -> str:
        try:
            output = Process._captured([str(exe), *args], timeout=15).stdout
            return output.strip().splitlines()[0] if output.strip() else ""
        except (OSError, subprocess.CalledProcessError):
            return ""

    @staticmethod
    def run_lenient(argv: list, *, timeout: int, label: str | None = None) -> bool:
        try:
            run_long_command(argv, label=label or Path(str(argv[0])).name, timeout=timeout)
            return True
        except KitError as exc:
            emit("warn", "process.optional_failed", code=exc.code, detail=exc.details)
            return False

    @staticmethod
    def locate(name: str, fallback: Path | None = None) -> str | None:
        found = shutil.which(name)
        if found:
            return found
        if fallback and fallback.exists():
            return str(fallback)
        return None

    @staticmethod
    def _captured(argv: list, *, timeout: int | None = None, check: bool = True, env: dict | None = None, stdin_text: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([str(arg) for arg in argv], input=stdin_text, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=check, env=env)


# --- generic: net.http ---
def http_get_text(urls: str | list[str], timeout: int = API_TIMEOUT, headers: dict | None = None) -> str | None:
    candidates = [urls] if isinstance(urls, str) else urls
    return next((text for text in (_http_get_one(url, timeout, headers) for url in candidates) if text is not None), None)


def http_get_json(urls: str | list[str], timeout: int = API_TIMEOUT, headers: dict | None = None) -> object | None:
    text = http_get_text(urls, timeout, headers)
    if text is None:
        return None
    try:
        return json.loads(text)
    except ValueError:
        emit("warn", "http.invalid_json")
        return None


def _http_get_one(url: str, timeout: int, headers: dict | None = None) -> str | None:
    request = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8")
    except Exception as exc:  # noqa: BLE001 - any network failure tries the next candidate
        emit("warn", "http.failed", url=url, error=type(exc).__name__, detail=str(exc))
        return None


# --- generic: net.verify ---
def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_digest(path: Path, expected: str | None) -> None:
    if expected is None:
        emit("warn", "verify.digest_skipped", path=str(path))
        return
    digest = sha256_file(path)
    if digest != expected.lower():
        path.unlink(missing_ok=True)
        raise KitError("verify.digest_mismatch", path=str(path), actual=digest, expected=expected)
    emit("ok", "verify.digest_ok", path=str(path), digest=digest[:12])


# --- generic: net.archive ---
TAR_SUFFIXES = (".tar", ".tar.gz", ".tgz", ".tar.xz", ".txz")


def extract_member(archive: Path, name: str) -> bytes:
    """Extract one member from a zip/tar archive by case-insensitive file name."""
    filename = archive.name.lower()
    if filename.endswith(".zip"):
        return _extract_from_zip(archive, name)
    if filename.endswith(TAR_SUFFIXES):
        return _extract_from_tar(archive, name)
    raise KitError("archive.unsupported_format", archive=archive.name, supported=["zip", "tar", "tar.gz", "tar.xz", "txz"])


def _extract_from_zip(archive: Path, name: str) -> bytes:
    with zipfile.ZipFile(archive) as zip_file:
        member = next((entry for entry in zip_file.namelist() if entry.lower().endswith(f"/{name.lower()}") or entry.lower() == name.lower()), None)
        if member is None:
            raise KitError("archive.member_missing", archive=archive.name, member=name)
        return zip_file.read(member)


def _extract_from_tar(archive: Path, name: str) -> bytes:
    try:
        with tarfile.open(archive) as tar:
            member = next((entry for entry in tar.getmembers() if entry.isfile() and (entry.name.lower().endswith(f"/{name.lower()}") or entry.name.lower() == name.lower())), None)
            if member is None:
                raise KitError("archive.member_missing", archive=archive.name, member=name)
            extracted = tar.extractfile(member)
            if extracted is None:
                raise KitError("archive.member_unreadable", archive=archive.name, member=name)
            return extracted.read()
    except tarfile.TarError as exc:
        raise KitError("archive.corrupt", archive=archive.name, detail=str(exc)) from exc


# --- generic: release.cache ---
def _cache_token(value: str) -> str:
    text = (value or "").strip().lower()
    if not text:
        return ""
    token = re.sub(r"[^a-z0-9._-]+", "-", text)
    return re.sub(r"-{2,}", "-", token).strip("-._") or "unknown"


@dataclass(frozen=True)
class VersionKey:
    """Structured cache key columns plus the composed primary key."""

    source: str
    target: str
    query: str = "latest"
    channel: str = ""
    platform: str = ""

    def __post_init__(self) -> None:
        for name in ("source", "target", "query", "channel", "platform"):
            object.__setattr__(self, name, _cache_token(getattr(self, name)))

    @property
    def moniker(self) -> str:
        return self.target

    @property
    def id(self) -> str:
        parts = [self.source, self.query, self.target]
        if self.channel:
            parts.append(self.channel)
        if self.platform:
            parts.append(self.platform)
        return ":".join(parts)


@dataclass(frozen=True)
class Fallback:
    """Pinned fallback used when upstream cannot be queried."""

    version: str
    checked_at: str
    result: object | None = None
    note: str = ""
    released_at: str = ""

    def __post_init__(self) -> None:
        if not self.version:
            raise KitError("version.fallback_empty")
        try:
            date.fromisoformat(self.checked_at)
            if self.released_at:
                date.fromisoformat(self.released_at)
        except ValueError as exc:
            raise KitError("version.fallback_date_invalid", checked_at=self.checked_at, released_at=self.released_at) from exc

    def resolved(self):
        return self.version if self.result is None else self.result


def _schema_signature(connection: sqlite3.Connection) -> tuple:
    def rows(sql: str) -> tuple:
        return tuple((row[0], row[1]) for row in connection.execute(sql))

    return (
        rows("SELECT name, sql FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"),
        rows("SELECT name, sql FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL ORDER BY name"),
        rows("SELECT name, sql FROM sqlite_master WHERE type = 'view' ORDER BY name"),
    )


class VersionCache:
    """SQLite-backed version cache with TTL, stale reuse, fallback events, and busy handling."""

    PATH = VERSION_CACHE_FILE
    TTL = VERSION_TTL
    _SCHEMA = """
    CREATE TABLE IF NOT EXISTS versions ( key TEXT PRIMARY KEY, source TEXT NOT NULL DEFAULT '', query TEXT NOT NULL DEFAULT '', target TEXT NOT NULL DEFAULT '', channel TEXT NOT NULL DEFAULT '',
    platform TEXT NOT NULL DEFAULT '', value TEXT NOT NULL, fetched_at DATETIME NOT NULL, released_at TEXT NOT NULL DEFAULT '' );"""
    _EVENT_SCHEMA = """
    CREATE TABLE IF NOT EXISTS version_events ( key TEXT PRIMARY KEY, source TEXT NOT NULL DEFAULT '', query TEXT NOT NULL DEFAULT '', target TEXT NOT NULL DEFAULT '', channel TEXT NOT NULL DEFAULT '',
    platform TEXT NOT NULL DEFAULT '', fetch_failed_at DATETIME, last_error TEXT NOT NULL DEFAULT '', fallback_version TEXT NOT NULL DEFAULT '', fallback_used_at DATETIME, fallback_released_at TEXT NOT NULL DEFAULT '' );"""
    _INDEXES = (
        "CREATE INDEX IF NOT EXISTS versions_source_target ON versions(source, target)",
        "CREATE INDEX IF NOT EXISTS versions_fetched_at ON versions(fetched_at)",
        "CREATE INDEX IF NOT EXISTS version_events_source_target ON version_events(source, target)",
        "CREATE INDEX IF NOT EXISTS version_events_failed_at ON version_events(fetch_failed_at)",
        "CREATE INDEX IF NOT EXISTS version_events_fallback_at ON version_events(fallback_used_at)",
    )

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone(timedelta(hours=8), "UTC+08:00")).replace(tzinfo=None, microsecond=0)

    @staticmethod
    def _parse_time(value: object) -> datetime | None:
        try:
            moment = datetime.fromisoformat(str(value))
        except (TypeError, ValueError):
            return None
        return moment.replace(microsecond=0) if moment.tzinfo is None else None

    @staticmethod
    def _expected_schema() -> tuple:
        connection = sqlite3.connect(":memory:")
        try:
            connection.execute(VersionCache._SCHEMA)
            connection.execute(VersionCache._EVENT_SCHEMA)
            for statement in VersionCache._INDEXES:
                connection.execute(statement)
            return _schema_signature(connection)
        finally:
            connection.close()

    @staticmethod
    def _create(connection: sqlite3.Connection) -> None:
        connection.execute(VersionCache._SCHEMA)
        connection.execute(VersionCache._EVENT_SCHEMA)
        for statement in VersionCache._INDEXES:
            connection.execute(statement)

    @staticmethod
    def _reset(path: Path) -> None:
        for suffix in ("", "-wal", "-shm"):
            Path(f"{path}{suffix}").unlink(missing_ok=True)

    @staticmethod
    def _connect() -> sqlite3.Connection:
        VersionCache.PATH.parent.mkdir(parents=True, exist_ok=True)
        if VersionCache.PATH.exists():
            connection = sqlite3.connect(str(VersionCache.PATH), timeout=10)
            connection.execute("PRAGMA busy_timeout = 10000")
            connection.execute("PRAGMA journal_mode = WAL")
            if _schema_signature(connection) != VersionCache._expected_schema():
                connection.close()
                emit("warn", "cache.rebuilt", path=str(VersionCache.PATH))
                VersionCache._reset(VersionCache.PATH)
                connection = sqlite3.connect(str(VersionCache.PATH), timeout=10)
                connection.execute("PRAGMA busy_timeout = 10000")
                connection.execute("PRAGMA journal_mode = WAL")
            else:
                return connection
        else:
            connection = sqlite3.connect(str(VersionCache.PATH), timeout=10)
            connection.execute("PRAGMA busy_timeout = 10000")
            connection.execute("PRAGMA journal_mode = WAL")
        VersionCache._create(connection)
        return connection

    @staticmethod
    def _released_at(value: object) -> str:
        raw = None
        if isinstance(value, dict):
            raw = value.get("published_at") or value.get("released_at")
        elif isinstance(value, (list, tuple)) and len(value) >= 4 and isinstance(value[3], str):
            candidate = value[3][:10]
            raw = candidate if re.fullmatch(r"\d{4}-\d{2}-\d{2}", candidate) else None
        return str(raw)[:10] if raw else ""

    @staticmethod
    def _load(key: str) -> tuple[object, datetime, str] | None:
        try:
            with contextlib.closing(VersionCache._connect()) as connection:
                row = connection.execute("SELECT value, fetched_at, released_at FROM versions WHERE key = ?", (key,)).fetchone()
        except (sqlite3.Error, OSError) as exc:
            emit("warn", "cache.read_failed", path=str(VersionCache.PATH), detail=str(exc))
            return None
        if row is None:
            return None
        fetched_at = VersionCache._parse_time(row[1])
        if fetched_at is None:
            return None
        try:
            return json.loads(row[0]), fetched_at, str(row[2] or "")
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _save(key_id: str, key: VersionKey, value: object) -> None:
        released_at = VersionCache._released_at(value)
        try:
            with contextlib.closing(VersionCache._connect()) as connection, connection:
                connection.execute(
                    "INSERT INTO versions "
                    "(key, source, query, target, channel, platform, value, fetched_at, released_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET "
                    "source = excluded.source, query = excluded.query, target = excluded.target, "
                    "channel = excluded.channel, platform = excluded.platform, "
                    "value = excluded.value, fetched_at = excluded.fetched_at, released_at = excluded.released_at",
                    (key_id, key.source, key.query, key.target, key.channel, key.platform, json.dumps(value, ensure_ascii=False), VersionCache._now().isoformat(), released_at),
                )
        except (sqlite3.Error, OSError, TypeError) as exc:
            emit("warn", "cache.write_failed", path=str(VersionCache.PATH), detail=str(exc))

    @staticmethod
    def _record_failure(key_id: str, key: VersionKey, error: str, fallback: Fallback | None = None, now: str | None = None) -> None:
        moment = now or VersionCache._now().isoformat()
        try:
            with contextlib.closing(VersionCache._connect()) as connection, connection:
                if fallback is None:
                    connection.execute(
                        "INSERT INTO version_events "
                        "(key, source, query, target, channel, platform, fetch_failed_at, last_error) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET "
                        "source = excluded.source, query = excluded.query, target = excluded.target, "
                        "channel = excluded.channel, platform = excluded.platform, "
                        "fetch_failed_at = excluded.fetch_failed_at, last_error = excluded.last_error",
                        (key_id, key.source, key.query, key.target, key.channel, key.platform, moment, error),
                    )
                else:
                    connection.execute(
                        "INSERT INTO version_events "
                        "(key, source, query, target, channel, platform, fetch_failed_at, last_error, "
                        "fallback_version, fallback_used_at, fallback_released_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET "
                        "source = excluded.source, query = excluded.query, target = excluded.target, "
                        "channel = excluded.channel, platform = excluded.platform, "
                        "fetch_failed_at = excluded.fetch_failed_at, last_error = excluded.last_error, "
                        "fallback_version = excluded.fallback_version, fallback_used_at = excluded.fallback_used_at, "
                        "fallback_released_at = excluded.fallback_released_at",
                        (key_id, key.source, key.query, key.target, key.channel, key.platform, moment, error, fallback.version, moment, fallback.released_at),
                    )
        except (sqlite3.Error, OSError) as exc:
            emit("warn", "cache.event_write_failed", path=str(VersionCache.PATH), detail=str(exc))

    @staticmethod
    def remember(key: VersionKey | str, loader, *, ttl: float = VERSION_TTL, allow_stale: bool = True, fallback: Fallback | None = None):
        if isinstance(key, VersionKey):
            key_id, fields = key.id, key
        else:
            key_id, fields = str(key), VersionKey("raw", str(key), query="")

        cached = VersionCache._load(key_id)
        if cached is not None:
            value, fetched_at, released_at = cached
            age = max(0.0, (VersionCache._now() - fetched_at).total_seconds())
            if age <= ttl:
                return value
        else:
            age, released_at = 0.0, ""

        try:
            value = loader()
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"[:200]
            if cached is not None and allow_stale:
                VersionCache._record_failure(key_id, fields, error)
                emit("warn", "version.stale", key=key_id, age_seconds=age, released_at=released_at, detail=error)
                return cached[0]
            if fallback is not None:
                VersionCache._record_failure(key_id, fields, error, fallback=fallback)
                emit("warn", "version.fallback", key=key_id, version=fallback.version, checked_at=fallback.checked_at, released_at=fallback.released_at, detail=error)
                return fallback.resolved()
            VersionCache._record_failure(key_id, fields, error)
            raise

        if value is None:
            if cached is not None and allow_stale:
                VersionCache._record_failure(key_id, fields, "no result")
                emit("warn", "version.stale", key=key_id, age_seconds=age, released_at=released_at, detail="no result")
                return cached[0]
            if fallback is not None:
                VersionCache._record_failure(key_id, fields, "no result", fallback=fallback)
                emit("warn", "version.fallback", key=key_id, version=fallback.version, checked_at=fallback.checked_at, released_at=fallback.released_at, detail="no result")
                return fallback.resolved()
            VersionCache._record_failure(key_id, fields, "no result")
            return None

        VersionCache._save(key_id, fields, value)
        return value


# --- generic: release.github ---
GH_PROXY = "https://v4.gh-proxy.com/"


class MirrorMode(Enum):
    PREFIX = "prefix"
    PATH = "path"


@dataclass(frozen=True)
class GitHubMirror:
    name: str
    root: str
    mode: MirrorMode

    def __post_init__(self) -> None:
        if not self.root:
            raise KitError("github.mirror_root_empty")
        if not isinstance(self.mode, MirrorMode):
            raise KitError("github.mirror_mode_invalid", mode=str(self.mode))

    def rewrite(self, url: str) -> str:
        root = self.root.rstrip("/")
        if self.mode is MirrorMode.PREFIX:
            return f"{root}/{url}"
        if not url.startswith("https://github.com/"):
            raise KitError("github.mirror_path_unsupported", url=url)
        return f"{root}/{url.removeprefix('https://github.com/')}"


class GitHub:
    """GitHub release lookup and URL construction with mirror-first candidates."""

    MIRROR = GH_PROXY
    MIRRORS = (GitHubMirror("gh-proxy", GH_PROXY, MirrorMode.PREFIX),)
    TTL = VERSION_TTL
    _UNSTABLE_TAG = re.compile(r"(?:^|[-_.])(nightly|snapshot|canary|alpha|beta|rc|pre|preview|dev)(?:[-_.]?\d|$)", re.IGNORECASE)

    @staticmethod
    def gh(url: str) -> list[str]:
        return [mirror.rewrite(url) for mirror in GitHub.MIRRORS] + [url]

    @staticmethod
    def asset_url(repo: str, tag: str, name: str) -> str:
        return f"https://github.com/{repo}/releases/download/{tag}/{name}"

    @staticmethod
    def latest_asset_url(repo: str, name: str) -> str:
        return f"https://github.com/{repo}/releases/latest/download/{name}"

    @staticmethod
    def is_unstable_tag(tag: str) -> bool:
        return bool(GitHub._UNSTABLE_TAG.search(tag or ""))

    @staticmethod
    def _headers() -> dict:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "scaffold-kit"}
        token = os.environ.get("GITHUB_API_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    @staticmethod
    def _api(repo: str, suffix: str = "") -> list[str]:
        url = f"https://api.github.com/repos/{repo}"
        if suffix:
            url = f"{url}/{suffix}"
        if os.environ.get("GITHUB_API_TOKEN") or os.environ.get("GITHUB_TOKEN"):
            return [url]
        prefix_mirrors = (m for m in GitHub.MIRRORS if m.mode is MirrorMode.PREFIX)
        return [mirror.rewrite(url) for mirror in prefix_mirrors] + [url]

    @staticmethod
    def repo_info(repo: str, *, moniker: str | None = None, ttl: float | None = None) -> dict | None:
        def load() -> dict | None:
            data = http_get_json(GitHub._api(repo), headers=GitHub._headers())
            return data if isinstance(data, dict) else None

        if ttl is None:
            return load()
        return VersionCache.remember(VersionKey("github", moniker or repo, query="repo"), load, ttl=ttl)

    @staticmethod
    def _usable_release(release: object, include_prerelease: bool) -> bool:
        if not isinstance(release, dict) or release.get("draft") or not release.get("tag_name"):
            return False
        if include_prerelease:
            return True
        return not release.get("prerelease") and not GitHub.is_unstable_tag(GitHub.release_version(release))

    @staticmethod
    def _release_list(repo: str, *, include_prerelease: bool) -> dict | None:
        items = http_get_json(GitHub._api(repo, "releases?per_page=30"), headers=GitHub._headers())
        if not isinstance(items, list):
            return None
        return next((release for release in items if GitHub._usable_release(release, include_prerelease)), None)

    @staticmethod
    def _fetch_latest(repo: str, include_prerelease: bool) -> dict | None:
        if not include_prerelease:
            data = http_get_json(GitHub._api(repo, "releases/latest"), headers=GitHub._headers())
            if isinstance(data, dict) and data.get("tag_name") and not data.get("draft") and not data.get("prerelease") and not GitHub.is_unstable_tag(GitHub.release_version(data)):
                return data
        return GitHub._release_list(repo, include_prerelease=include_prerelease)

    @staticmethod
    def latest_release(repo: str, *, moniker: str | None = None, ttl: float = VERSION_TTL, include_prerelease: bool = False, fresh: bool = False) -> dict | None:
        if fresh:
            return GitHub._fetch_latest(repo, include_prerelease)
        channel = "any" if include_prerelease else "stable"
        result = VersionCache.remember(VersionKey("github", moniker or repo, query="latest", channel=channel), lambda: GitHub._fetch_latest(repo, include_prerelease), ttl=ttl)
        return result if isinstance(result, dict) else None

    @staticmethod
    def release_version(release: dict | None) -> str:
        return str((release or {}).get("tag_name") or "").lstrip("v")

    @staticmethod
    def release_tag(release: dict | None) -> str:
        return str((release or {}).get("tag_name") or "")

    @staticmethod
    def release_date(release: dict | None) -> str:
        return str((release or {}).get("published_at") or "")[:10]

    @staticmethod
    def pick_asset(release: dict | None, predicate) -> tuple[str, str] | None:
        asset = next((asset for asset in (release or {}).get("assets") or [] if predicate(asset.get("name") or "")), None)
        if asset is None:
            return None
        return asset.get("name") or "", asset.get("browser_download_url") or ""

    @staticmethod
    def latest_asset(repo: str, predicate, *, moniker: str | None = None, ttl: float = VERSION_TTL, fallback: Fallback | None = None) -> tuple[str, str, str] | None:
        def load() -> tuple[str, str, str, str] | None:
            release = GitHub._fetch_latest(repo, False)
            hit = GitHub.pick_asset(release, predicate)
            if release is None or hit is None:
                return None
            return GitHub.release_version(release), hit[0], hit[1], GitHub.release_date(release)

        result = VersionCache.remember(VersionKey("github", moniker or repo, query="asset", channel="stable"), load, ttl=ttl, fallback=fallback)
        if isinstance(result, (list, tuple)) and len(result) >= 3:
            return str(result[0]), str(result[1]), str(result[2])
        return None


@dataclass(frozen=True)
class GitHubAsset:
    """Declarative single-release/single-asset specification with pinned fallback."""

    repo: str
    moniker: str
    match: object
    fallback: Fallback
    fallback_name: str
    tag: str = "v{version}"
    ttl: float = VERSION_TTL

    def __post_init__(self) -> None:
        if not self.repo or "/" not in self.repo:
            raise KitError("github.asset_repo_invalid", repo=self.repo)
        if not self.moniker or _cache_token(self.moniker) != self.moniker:
            raise KitError("github.asset_moniker_invalid", moniker=self.moniker)
        if not self.match or not self.fallback_name or not self.tag:
            raise KitError("github.asset_spec_invalid", repo=self.repo)

    def resolve(self) -> tuple[str, str, list[str]]:
        version = self.fallback.version
        tag = self.tag.format(version=version)
        name = self.fallback_name.format(version=version)
        fallback = replace(self.fallback, result=(version, name, GitHub.asset_url(self.repo, tag, name)))
        hit = GitHub.latest_asset(self.repo, self.match, moniker=self.moniker, ttl=self.ttl, fallback=fallback)
        if hit is None:
            raise KitError("release.no_asset", repo=self.repo)
        version, name, url = hit
        return version, name, GitHub.gh(url)


# --- generic: net.download ---
ARIA2_REPO = "aria2/aria2"
ARIA2_VERSION = "1.37.0"
ARIA2_TAG_TEMPLATE = "release-{version}"
ARIA2_NEXT_REPO = "AnInsomniacy/aria2-next"
ARIA2_NEXT_VERSION = "3.1.4"
ARIA2_NEXT_TAG_TEMPLATE = "v{version}"
ARIA2_PARALLEL = 4


@dataclass(frozen=True)
class Aria2Tool:
    name: str
    exe: Path
    minimum: str
    windows_arches: frozenset[Arch]

    @property
    def supported(self) -> bool:
        return not IS_WINDOWS or PLATFORM.arch in self.windows_arches


ARIA2C = Aria2Tool("aria2c", LOCAL_BIN / ("aria2c.exe" if IS_WINDOWS else "aria2c"), ARIA2_VERSION, frozenset({Arch.AMD64}))
ARIA2_NEXT = Aria2Tool("aria2-next", LOCAL_BIN / ("aria2-next.exe" if IS_WINDOWS else "aria2-next"), ARIA2_NEXT_VERSION, frozenset({Arch.AMD64, Arch.ARM64}))
_aria2_install_failed = False


@dataclass(frozen=True)
class Download:
    urls: list[str]
    dest: Path


def _aria2_version_ok(path: Path | str, tool: Aria2Tool) -> bool:
    if not Path(path).exists():
        return False
    version = parse_version(Process.version_text(path, "--version"))
    if not version:
        return False
    return not IS_WINDOWS or version >= parse_version(tool.minimum)


def _aria2_install_order() -> list[Aria2Tool]:
    return [ARIA2_NEXT, ARIA2C] if IS_WINDOWS else [ARIA2_NEXT]


def _aria2_paths(tool: Aria2Tool) -> list[str]:
    paths: list[str] = []
    if tool.exe.exists():
        paths.append(str(tool.exe))
    found = Process.locate(tool.name)
    if found and found not in paths:
        paths.append(found)
    return paths


def _find_tool(tool: Aria2Tool) -> str | None:
    if not tool.supported:
        return None
    return next((path for path in _aria2_paths(tool) if _aria2_version_ok(path, tool)), None)


def ensure_aria2() -> str | None:
    found = _find_tool(ARIA2_NEXT)
    if found:
        return found
    if not _aria2_install_failed:
        installed = _install_aria2()
        if installed:
            return str(installed.exe)
    return _find_tool(ARIA2C)


def _install_aria2() -> Aria2Tool | None:
    global _aria2_install_failed
    if not (IS_WINDOWS or PLATFORM.is_linux):
        emit("warn", "aria2.install_unsupported", platform=PLATFORM.os.value)
        _aria2_install_failed = True
        return None
    try:
        LOCAL_BIN.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        _aria2_install_failed = True
        emit("warn", "aria2.install_dir_failed", path=str(LOCAL_BIN), detail=str(exc))
        return None
    order = _aria2_install_order()
    for index, tool in enumerate(order):
        try:
            _install_aria2_tool(tool)
            emit("ok", "aria2.installed", tool=tool.name, version=tool.minimum, path=str(tool.exe))
            return tool
        except Exception as exc:  # noqa: BLE001 - any failure tries the next downloader
            last = index == len(order) - 1
            emit("warn", "aria2.install_failed", tool=tool.name, detail=str(exc), fallback_urllib=last)
    _aria2_install_failed = True
    return None


def _install_aria2_tool(tool: Aria2Tool) -> None:
    if tool.name == ARIA2_NEXT.name:
        _install_aria2_next(tool)
        return
    tag = ARIA2_TAG_TEMPLATE.format(version=ARIA2_VERSION)
    base = f"https://github.com/{ARIA2_REPO}/releases/download/{tag}/aria2-{ARIA2_VERSION}-win-64bit-build1.zip"
    with tempfile.TemporaryDirectory() as workspace:
        archive = Path(workspace) / "aria2.zip"
        Downloader._http_download(GitHub.gh(base), archive)
        tool.exe.write_bytes(extract_member(archive, "aria2c.exe"))


def _install_aria2_next(tool: Aria2Tool) -> None:
    asset = _aria2_next_asset()
    tag = ARIA2_NEXT_TAG_TEMPLATE.format(version=ARIA2_NEXT_VERSION)
    with tempfile.TemporaryDirectory() as workspace:
        staged = Path(workspace) / asset
        Downloader._http_download(GitHub.gh(GitHub.asset_url(ARIA2_NEXT_REPO, tag, asset)), staged)
        verify_digest(staged, _aria2_next_digest(asset))
        tool.exe.write_bytes(staged.read_bytes())
        if not IS_WINDOWS:
            tool.exe.chmod(tool.exe.stat().st_mode | 0o755)
        if not _aria2_version_ok(tool.exe, tool):
            tool.exe.unlink(missing_ok=True)
            raise KitError("aria2.next_unusable", platform=PLATFORM.os.value, arch=PLATFORM.arch.value)


def _aria2_next_asset() -> str:
    if IS_WINDOWS:
        arch = "x86_64" if PLATFORM.is_amd64 else "arm64"
        return f"aria2-next-{ARIA2_NEXT_VERSION}-windows-{arch}.exe"
    arch = "x86_64" if PLATFORM.is_amd64 else "aarch64"
    return f"aria2-next-{ARIA2_NEXT_VERSION}-linux-{arch}"


def _aria2_next_digest(asset: str) -> str | None:
    tag = ARIA2_NEXT_TAG_TEMPLATE.format(version=ARIA2_NEXT_VERSION)
    name = f"aria2-next-{ARIA2_NEXT_VERSION}-checksums.sha256"
    text = http_get_text(GitHub.gh(GitHub.asset_url(ARIA2_NEXT_REPO, tag, name)))
    return next((parts[0].lower() for line in (text or "").splitlines() if len(parts := line.split()) == 2 and parts[1].lstrip("*") == asset), None)


def run_aria2(aria2: str, args: list[str], *, label: str = "download.batch", **label_data: object) -> None:
    run_long_command([aria2, *args], label=label, **label_data)


class Downloader:
    """Batch downloader: aria2/aria2-next first, urllib fallback, staged commit."""

    @staticmethod
    def fetch(urls: str | list[str], dest: Path) -> bool:
        return bool(Downloader.fetch_all([Download(urls if isinstance(urls, list) else [urls], dest)]))

    @staticmethod
    def fetch_all(items: list[Download]) -> list[Path]:
        pending = [Download(list(item.urls), Path(item.dest)) for item in items if not Downloader.is_complete(Path(item.dest))]
        if not pending:
            return []
        todo = [item.dest for item in pending]
        aria2 = ensure_aria2()
        if aria2:
            pending = Downloader._download_with_aria2(aria2, pending)
            if pending:
                emit("warn", "download.aria2_exhausted")
        for item in pending:
            Downloader._http_download(item.urls, Downloader._staged(item.dest))
        Downloader._commit(pending)
        return todo

    @staticmethod
    def is_complete(dest: Path) -> bool:
        return dest.exists() and dest.stat().st_size > 0

    @staticmethod
    def _http_download(urls: list[str], dest: Path) -> None:
        last: Exception | None = None
        for url in urls:
            emit("info", "download.url", url=url)
            try:
                request = urllib.request.Request(url, headers={"User-Agent": "scaffold-kit"})
                with urllib.request.urlopen(request) as response, dest.open("wb") as out:
                    shutil.copyfileobj(response, out)
                Downloader._control(dest).unlink(missing_ok=True)
                emit("ok", "download.url_done", url=url)
                return
            except Exception as exc:  # noqa: BLE001 - try the next mirror
                emit("warn", "download.url_failed", url=url, error=type(exc).__name__, detail=str(exc))
                last = exc
        raise KitError("download.all_failed", urls=list(urls), error=str(last))

    @staticmethod
    def _control(path: Path) -> Path:
        return Path(str(path) + ".aria2")

    @staticmethod
    def _staged(dest: Path) -> Path:
        STAGING_DIR.mkdir(parents=True, exist_ok=True)
        return STAGING_DIR / dest.name

    @staticmethod
    def _commit_one(item: Download) -> None:
        staged = Downloader._staged(item.dest)
        if staged.exists():
            item.dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(staged), str(item.dest))

    @staticmethod
    def _commit(items: list[Download]) -> None:
        for item in items:
            Downloader._commit_one(item)

    @staticmethod
    def _aria2_batch(aria2: str, items: list[Download], conns: int) -> None:
        with tempfile.TemporaryDirectory() as workspace:
            spec = Path(workspace) / "aria2-input.txt"
            for item in items:
                item.dest.parent.mkdir(parents=True, exist_ok=True)
            lines = [line for item in items for line in ("\t".join(item.urls), f"  dir={item.dest.parent}", f"  out={item.dest.name}")]
            spec.write_text("\n".join(lines) + "\n", encoding="utf-8")
            run_aria2(
                aria2,
                [f"-i{spec}", f"-j{ARIA2_PARALLEL}", f"-x{conns}", f"-s{conns}", "-c", "--file-allocation=none"],
                label="download.batch",
                count=len(items),
                tool=Path(aria2).stem,
                connections=conns,
            )

    @staticmethod
    def _try_aria2_mode(aria2: str, pending: list[Download], conns: int, mode: str) -> bool:
        try:
            Downloader._aria2_batch(aria2, [Download(item.urls, Downloader._staged(item.dest)) for item in pending], conns)
        except KitError as exc:
            emit("warn", "download.aria2_mode_failed", tool=Path(aria2).stem, mode=mode, code=exc.code, detail=exc.details)
            return False
        Downloader._commit(pending)
        return True

    @staticmethod
    def _download_with_aria2(aria2: str, pending: list[Download]) -> list[Download]:
        if not pending:
            return pending
        succeeded = any(Downloader._try_aria2_mode(aria2, pending, conns, mode) for conns, mode in ((16, "multi"), (1, "single")))
        return [] if succeeded else pending


# --- generic: install.model ---
_MARKER_TEMPLATE = ".ltctm-{name}.version"
_WINDOWS_SYSTEM_ENV = ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "SystemRoot", "ProgramData")
_POSIX_SYSTEM_ROOTS = ("/usr", "/opt", "/snap", "/etc", "/var", "/bin", "/sbin", "/lib", "/lib64")


class InstallForm(Enum):
    SINGLE_FILE = "single-file"
    FILE_SET = "file-set"
    TREE = "tree"


class VersionPolicy(Enum):
    AT_LEAST = "at-least"
    MAJOR = "major"
    EXACT = "exact"

    def allows(self, installed: str, required: str) -> bool:
        current, wanted = parse_version(installed), parse_version(required)
        if not current:
            return False
        if self is VersionPolicy.EXACT:
            return current == wanted
        if self is VersionPolicy.MAJOR:
            return bool(wanted) and current[0] == wanted[0]
        return current >= wanted


class InstallAction(Enum):
    INSTALL = "install"
    UPGRADE = "upgrade"
    REINSTALL = "reinstall"
    SKIP = "skip"


class ForeignPolicy(Enum):
    OWN_ONLY = "own-only"
    REUSE_IF_SATISFIES = "reuse-if-satisfies"
    OFFICIAL_ONLY = "official-only"


@dataclass(frozen=True)
class Decision:
    """Assessment result: action, symbolic reason code, and observed versions/paths."""

    action: InstallAction
    reason: str
    installed_version: str = ""
    path: str = ""
    is_own: bool = False
    target_version: str = ""
    foreign_path: str = ""

    @property
    def usable(self) -> bool:
        return self.action is InstallAction.SKIP

    @property
    def requires_download(self) -> bool:
        return self.action in (InstallAction.INSTALL, InstallAction.UPGRADE, InstallAction.REINSTALL)


def _system_roots() -> tuple[Path, ...]:
    if IS_WINDOWS:
        values = [os.environ.get(name) for name in _WINDOWS_SYSTEM_ENV]
        return tuple(dict.fromkeys(Path(value) for value in values if value))
    return tuple(Path(root) for root in _POSIX_SYSTEM_ROOTS)


def _is_system_path(path: Path) -> bool:
    try:
        target = Path(path).expanduser().resolve()
    except OSError:
        target = Path(path)
    if not IS_WINDOWS and (target == Path("/usr/local") or Path("/usr/local") in target.parents):
        return False
    return any(target == root or root in target.parents for root in _system_roots())


def _same_path(found: str, target: Path) -> bool:
    try:
        return Path(found).resolve() == Path(target).resolve()
    except OSError:
        return False


@dataclass(frozen=True)
class Software:
    """Installation shape and version state for one software entry."""

    name: str
    form: InstallForm
    home: Path
    entries: tuple[str, ...] = field(default_factory=tuple)
    probe: tuple[str, ...] = ("--version",)
    system: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.form, InstallForm):
            raise KitError("install.form_invalid", name=self.name, form=str(self.form))
        if self.form is not InstallForm.SINGLE_FILE and not self.entries:
            raise KitError("install.entries_missing", name=self.name, form=self.form.value)
        if not self.system and _is_system_path(self.home):
            raise KitError("install.system_path", name=self.name, home=str(self.home))

    @property
    def entry(self) -> Path:
        if self.form is InstallForm.SINGLE_FILE:
            return self.home
        return self.home / self.entries[0]

    def expected_files(self) -> list[Path]:
        if self.form is InstallForm.SINGLE_FILE:
            return [self.home]
        return [self.home / name for name in self.entries]

    def missing(self) -> list[Path]:
        return [path for path in self.expected_files() if not path.exists()]

    def present(self) -> bool:
        return not self.missing()

    def foreign_installs(self) -> list[str]:
        hits = (shutil.which(self.name, path=directory) for directory in filter(None, os.environ.get("PATH", "").split(os.pathsep)))
        return list(dict.fromkeys(hit for hit in hits if hit and not _same_path(hit, self.entry)))

    def require_official_location(self) -> None:
        foreign = self.foreign_installs()
        if foreign:
            raise KitError("install.foreign_location", name=self.name, paths=foreign, entry=str(self.entry))

    @property
    def marker(self) -> Path:
        return self.home / _MARKER_TEMPLATE.format(name=self.name)

    def recorded_version(self) -> str:
        try:
            return self.marker.read_text(encoding="utf-8").strip()
        except OSError:
            return ""

    def installed_version(self) -> str:
        if self.probe:
            return Process.version_text(self.entry, *self.probe) if self.entry.exists() else ""
        return self.recorded_version()

    def verify(self) -> bool:
        return self.present() and bool(self.installed_version())

    def mark(self, version: str) -> None:
        if self.form is InstallForm.SINGLE_FILE:
            return
        try:
            self.marker.parent.mkdir(parents=True, exist_ok=True)
            self.marker.write_text(f"{version}\n", encoding="utf-8")
        except OSError as exc:
            emit("warn", "install.marker_write_failed", path=str(self.marker), detail=str(exc))

    def assess(self, version: str, *, policy: VersionPolicy = VersionPolicy.AT_LEAST, foreign: ForeignPolicy, pinned: bool = False, foreign_min: str = "", own: bool = False) -> Decision:
        if foreign is ForeignPolicy.OFFICIAL_ONLY:
            self.require_official_location()
            return self._decide(str(self.entry) if self.entry.exists() else None, version, policy)
        if own or pinned or foreign is ForeignPolicy.OWN_ONLY:
            return self._decide(str(self.entry) if self.entry.exists() else None, version, policy)
        if foreign is not ForeignPolicy.REUSE_IF_SATISFIES:
            raise KitError("install.foreign_policy_invalid", policy=str(foreign))

        found = Process.locate(self.name, self.entry)
        if found is None or _same_path(found, self.entry):
            return self._decide(found, version, policy)

        text = Process.version_text(found, *self.probe) if self.probe else ""
        if self._accepts_foreign(text, version, policy, foreign_min):
            return Decision(InstallAction.SKIP, "foreign-satisfies", text, found, False, version, found)

        local = str(self.entry) if self.entry.exists() else None
        decision = self._decide(local, version, policy)
        return replace(decision, foreign_path=found)

    @staticmethod
    def _accepts_foreign(text: str, version: str, policy: VersionPolicy, foreign_min: str) -> bool:
        if not text:
            return False
        if foreign_min and not VersionPolicy.AT_LEAST.allows(text, foreign_min):
            return False
        return bool(foreign_min) or policy.allows(text, version)

    def _decide(self, own_path: str | None, version: str, policy: VersionPolicy) -> Decision:
        if own_path is None:
            return Decision(InstallAction.INSTALL, "not-installed", "", str(self.entry), True, version)
        text = self.installed_version()
        path, is_own = own_path, True
        if not self.present():
            return Decision(InstallAction.REINSTALL, "incomplete", text, path, is_own, version)
        if policy.allows(text, version):
            return Decision(InstallAction.SKIP, "up-to-date", text, path, is_own, version)
        if policy is VersionPolicy.EXACT:
            return Decision(InstallAction.UPGRADE, "exact-version", text, path, is_own, version)
        if policy is VersionPolicy.MAJOR:
            return Decision(InstallAction.UPGRADE, "major-version", text, path, is_own, version)
        return Decision(InstallAction.UPGRADE, "upgrade", text, path, is_own, version)


# --- script: business.install_hugo.constants ---
# >>> LTCTM-UPDATABLE >>>
# script version
__version__ = "26.12.14.1"

# HUGO
HUGO_REPO = "gohugoio/hugo"
HUGO_VERSION = "0.172.4"
HUGO_VERSION_CHECKED_AT = "2026-12-19"
HUGO_TAG_TEMPLATE = "v{version}"
HUGO_MIN_VERSION = "0.146.0"
HUGO_RELEASED_AT = "2026-12-18"

# HEXTRA
HEXTRA_REPO = "imfing/hextra"
HEXTRA_VERSION = "0.13.0"
HEXTRA_VERSION_CHECKED_AT = "2026-12-19"
HEXTRA_TAG_TEMPLATE = "v{version}"
HEXTRA_RELEASED_AT = "2026-09-29"

# D2
D2_REPO = "d2lang/d2"
D2_FALLBACK_VERSION = "0.11.0"
D2_FALLBACK_CHECKED_AT = "2026-12-19"
D2_TAG_TEMPLATE = "v{version}"
D2_RELEASED_AT = "2026-12-09"
# <<< LTCTM-UPDATABLE <<<

D2_BINARY = "d2.exe" if IS_WINDOWS else "d2"
D2_ASSET_SUFFIX = f"-{'windows' if IS_WINDOWS else 'linux'}-{'arm64' if PLATFORM.is_arm64 else 'amd64'}.tar.gz"
D2_RELEASE = GitHubAsset(
    repo=D2_REPO,
    moniker="d2",
    match=lambda name: name.startswith("d2-v") and name.endswith(D2_ASSET_SUFFIX),
    fallback=Fallback(D2_FALLBACK_VERSION, D2_FALLBACK_CHECKED_AT, released_at=D2_RELEASED_AT),
    fallback_name=f"d2-v{{version}}{D2_ASSET_SUFFIX}",
    tag=D2_TAG_TEMPLATE,
)


class WindowsRoute:
    TAG = "windows-amd64"
    EXT = ".zip"

    @staticmethod
    def place(archive: Path, target: Path) -> None:
        target.write_bytes(extract_member(archive, "hugo.exe"))


class LinuxRoute:
    TAG = f"linux-{PLATFORM.arch}"
    EXT = ".tar.gz"

    @staticmethod
    def place(archive: Path, target: Path) -> None:
        target.write_bytes(extract_member(archive, "hugo"))
        target.chmod(target.stat().st_mode | 0o755)


ROUTE = WindowsRoute if IS_WINDOWS else LinuxRoute
HUGO_RELEASE = GitHubAsset(
    moniker="hugo",
    repo=HUGO_REPO,
    match=lambda name: name.startswith("hugo_extended_") and name.endswith(f"_{ROUTE.TAG}{ROUTE.EXT}"),
    fallback=Fallback(HUGO_VERSION, HUGO_VERSION_CHECKED_AT, released_at=HUGO_RELEASED_AT),
    fallback_name=f"hugo_extended_{HUGO_VERSION}_{ROUTE.TAG}{ROUTE.EXT}",
    tag=HUGO_TAG_TEMPLATE,
)


# --- script: business.install_hugo.logic ---
def hugo_software(site: Path) -> Software:
    return Software("hugo", InstallForm.SINGLE_FILE, site / "bin" / ("hugo.exe" if IS_WINDOWS else "hugo"), probe=("version",))


def hextra_software(site: Path) -> Software:
    return Software("hextra", InstallForm.TREE, site / "themes" / "hextra", entries=("theme.toml",), probe=())


def hugo_release(version: str) -> list[str]:
    asset = f"hugo_extended_{version}_{ROUTE.TAG}{ROUTE.EXT}"
    return GitHub.gh(GitHub.asset_url(HUGO_REPO, f"v{version}", asset))


def latest_hugo() -> tuple[str, list[str]]:
    version, _, urls = HUGO_RELEASE.resolve()
    return version, urls


def latest_hextra() -> str | None:
    def load() -> str | None:
        release = GitHub.latest_release(HEXTRA_REPO, moniker="hextra", fresh=True)
        return GitHub.release_version(release).removeprefix("v") or None

    return VersionCache.remember(VersionKey("github", "hextra", query="version", channel="stable"), load, fallback=Fallback(HEXTRA_VERSION, HEXTRA_VERSION_CHECKED_AT, released_at=HEXTRA_RELEASED_AT))


def local_hugo_state(sw: Software, version: str) -> Decision:
    return sw.assess(version, policy=VersionPolicy.EXACT, foreign=ForeignPolicy.OWN_ONLY)


def hugo_decision(hugo: Software, target: str, *, pinned: bool, own: bool) -> Decision:
    return hugo.assess(target, policy=VersionPolicy.EXACT, foreign=ForeignPolicy.REUSE_IF_SATISFIES, foreign_min=HUGO_MIN_VERSION, pinned=pinned, own=own)


def _emit_decision(component: str, decision: Decision, *, code: str = "component.check", extra: dict | None = None) -> None:
    emit(
        "info",
        code,
        component=component,
        reason=decision.reason,
        action=decision.action.value,
        installed=decision.installed_version,
        target=decision.target_version,
        path=decision.path,
        is_own=decision.is_own,
        foreign_path=decision.foreign_path,
        **(extra or {}),
    )


def install_hugo(sw: Software, version: str, urls: list[str], force: bool) -> None:
    decision = local_hugo_state(sw, version)
    if decision.action is InstallAction.SKIP and not force:
        emit(
            "skip",
            "component.available",
            component="hugo",
            reason=decision.reason,
            installed=decision.installed_version,
            target=decision.target_version,
            path=str(sw.home),
            action=decision.action.value,
        )
        return
    if decision.action is not InstallAction.INSTALL:
        emit(
            "info",
            "component.act",
            component="hugo",
            reason=decision.reason,
            action=decision.action.value,
            installed=decision.installed_version,
            target=decision.target_version,
            path=str(sw.home),
            is_own=decision.is_own,
        )
    emit("info", "install.start", component="hugo", version=version, path=str(sw.home))
    with tempfile.TemporaryDirectory(prefix="install-hugo-") as temp:
        archive = Path(temp) / PurePosixPath(urls[0].split("?")[0]).name
        Downloader.fetch(urls, archive)
        sw.home.parent.mkdir(parents=True, exist_ok=True)
        ROUTE.place(archive, sw.home)
    emit("ok", "component.installed", component="hugo", version=version, path=str(sw.home))


def _extract_hextra(archive: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    shutil.unpack_archive(str(archive), str(dest))


def install_hextra(sw: Software, version: str, force: bool) -> None:
    decision = sw.assess(version, policy=VersionPolicy.EXACT, foreign=ForeignPolicy.REUSE_IF_SATISFIES)
    if decision.action is InstallAction.SKIP and not force:
        emit(
            "skip",
            "component.available",
            component="hextra",
            reason=decision.reason,
            installed=decision.installed_version,
            target=decision.target_version,
            path=str(sw.home),
            action=decision.action.value,
        )
        return
    if decision.action is not InstallAction.INSTALL:
        emit(
            "info",
            "component.act",
            component="hextra",
            reason=decision.reason,
            action=decision.action.value,
            installed=decision.installed_version,
            target=decision.target_version,
            path=str(sw.home),
            is_own=decision.is_own,
        )
    emit("info", "install.start", component="hextra", version=version, path=str(sw.home))
    url = f"https://github.com/{HEXTRA_REPO}/archive/refs/tags/{HEXTRA_TAG_TEMPLATE.format(version=version)}.zip"
    with tempfile.TemporaryDirectory(prefix="hextra-install-") as temp:
        temp_path = Path(temp)
        archive = temp_path / f"hextra-{version}.zip"
        Downloader.fetch(GitHub.gh(url), archive)
        _extract_hextra(archive, temp_path)
        roots = [path for path in temp_path.iterdir() if path.is_dir()]
        if len(roots) != 1 or not (roots[0] / "theme.toml").exists():
            raise KitError("hextra.archive_layout", entries=[path.name for path in temp_path.iterdir()])
        if sw.home.exists():
            shutil.rmtree(sw.home)
        sw.home.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(roots[0], sw.home)
    sw.mark(version)
    emit("ok", "component.installed", component="hextra", version=version, path=str(sw.home))


def verify(hextra: Software, binary: Path) -> None:
    text = Process.version_text(binary, "version")
    if not text:
        raise KitError("verify.hugo_no_version", binary=str(binary))
    if not VersionPolicy.AT_LEAST.allows(text, HUGO_MIN_VERSION):
        raise KitError("verify.hugo_too_old", binary=str(binary), version=text, minimum=HUGO_MIN_VERSION)
    if not hextra.present():
        raise KitError("verify.hextra_incomplete", missing=[str(path) for path in hextra.missing()])
    emit("ok", "verify.ok", component="hugo", detail=text)
    emit("ok", "verify.ok", component="hextra", detail=f"{hextra.home} ({hextra.recorded_version() or '-'})")


def d2_software(site: Path) -> Software:
    return Software("d2", InstallForm.SINGLE_FILE, site / "bin" / D2_BINARY, probe=("--version",))


def d2_release() -> str:
    version, _asset, _urls = D2_RELEASE.resolve()
    return version


def d2_status(site: Path) -> str:
    own = site / "bin" / D2_BINARY
    if own.exists():
        return Process.version_text(str(own), "--version")
    found = Process.locate("d2")
    return Process.version_text(found, "--version") if found else ""


def d2_decision(site: Path) -> Decision:
    software = d2_software(site)
    version = d2_release()
    own = software.assess(version, foreign=ForeignPolicy.OWN_ONLY)
    if own.usable:
        return own
    kept = software.assess(version, foreign=ForeignPolicy.REUSE_IF_SATISFIES)
    return kept if kept.usable else own


def install_d2(software: Software, version: str, urls: list[str]) -> None:
    target = software.entry
    target.parent.mkdir(parents=True, exist_ok=True)
    emit("info", "install.start", component="d2", version=version, path=str(target))
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "d2.tar.gz"
        Downloader.fetch(urls, archive)
        target.write_bytes(extract_member(archive, D2_BINARY))
    if not IS_WINDOWS:
        target.chmod(target.stat().st_mode | 0o755)
    emit("ok", "component.installed", component="d2", version=version, path=str(target))


def ensure_d2_ready(site: Path, force: bool) -> None:
    software = d2_software(site)
    decision = d2_decision(site)
    if decision.usable and not force:
        emit(
            "skip",
            "component.available_plain",
            component="d2",
            reason=decision.reason,
            path=decision.path,
            installed=decision.installed_version,
            target=decision.target_version,
            action=decision.action.value,
        )
    else:
        version, _asset, urls = D2_RELEASE.resolve()
        if decision.action is not InstallAction.INSTALL:
            emit(
                "info",
                "component.act",
                component="d2",
                reason=decision.reason,
                action=decision.action.value,
                installed=decision.installed_version,
                target=decision.target_version,
                path=str(software.entry),
                is_own=decision.is_own,
            )
        install_d2(software, version, urls)
    text = d2_status(site)
    if not text:
        raise KitError("verify.d2_not_running", binary=str(software.entry))
    emit("ok", "verify.ok", component="d2", detail=text)


def check(site: Path, *, hugo_version: str | None = None, hextra_version: str | None = None, own: bool = False) -> int:
    hugo = hugo_software(site)
    hextra = hextra_software(site)
    target = hugo_version or latest_hugo()[0]
    decision = hugo_decision(hugo, target, pinned=bool(hugo_version), own=own)
    _emit_decision("hugo", decision)
    ok = decision.usable
    target_hextra = hextra_version or latest_hextra()
    if target_hextra is None:
        emit("warn", "hextra.version_missing")
        return 1
    decision = hextra.assess(target_hextra, policy=VersionPolicy.EXACT, foreign=ForeignPolicy.REUSE_IF_SATISFIES)
    _emit_decision("hextra", decision)
    d2 = d2_decision(site)
    _emit_decision("d2", d2)
    return 0 if ok and decision.usable and d2.usable else 1


def dry_run(site: Path, *, hugo_version: str | None = None, hextra_version: str | None = None, own: bool = False, force: bool = False) -> bool:
    hugo = hugo_software(site)
    hextra = hextra_software(site)
    if hugo_version:
        target, urls = hugo_version, hugo_release(hugo_version)
    else:
        target, urls = latest_hugo()
    decision = hugo_decision(hugo, target, pinned=bool(hugo_version), own=own)
    if decision.usable and not (force and decision.is_own):
        _emit_decision("hugo", decision, code="plan.skip")
    else:
        emit("info", "plan.install", component="hugo", version=target, path=str(hugo.home))
        emit("info", "plan.urls", urls=urls)
    target_hextra = hextra_version or latest_hextra()
    if target_hextra is None:
        emit("warn", "hextra.version_missing")
        return False
    emit("info", "plan.component", component="hextra", version=target_hextra, path=str(hextra.home))
    _emit_decision("d2", d2_decision(site), code="plan.component_reason")
    return True


def run_install(site: Path, *, hugo_version: str | None = None, hextra_version: str | None = None, own: bool = False, force: bool = False) -> None:
    hugo = hugo_software(site)
    hextra = hextra_software(site)
    if hugo_version:
        target, urls = hugo_version, hugo_release(hugo_version)
    else:
        target, urls = latest_hugo()
        emit("info", "target.resolved", component="hugo", version=target)
    decision = hugo_decision(hugo, target, pinned=bool(hugo_version), own=own)
    if decision.usable and not (force and decision.is_own):
        binary = Path(decision.path)
        emit(
            "ok",
            "component.skip",
            component="hugo",
            reason=decision.reason,
            installed=decision.installed_version,
            target=decision.target_version,
            path=str(binary),
            action=decision.action.value,
            is_own=decision.is_own,
        )
        if force:
            emit("info", "hugo.force_system_note")
    else:
        if decision.action is not InstallAction.INSTALL:
            emit(
                "info",
                "component.act",
                component="hugo",
                reason=decision.reason,
                action=decision.action.value,
                installed=decision.installed_version,
                target=decision.target_version,
                path=decision.path,
                is_own=decision.is_own,
            )
        install_hugo(hugo, target, urls, force)
        binary = hugo.home
    if hextra_version is None:
        hextra_version = latest_hextra()
        if hextra_version is None:
            raise KitError("hextra.version_unresolved")
        emit("info", "target.resolved", component="hextra", version=hextra_version)
    install_hextra(hextra, hextra_version, force)
    ensure_d2_ready(site, force)
    verify(hextra, binary)
    emit("ok", "verify.done", site=str(site))


# ===== HUMAN BRANCH =====
# --- generic: ui.data ---
def load_text(filename: str) -> str:
    """Read a UTF-8 text file from the pyz archive or beside the running script."""
    archive = Path(sys.argv[0]).resolve()
    try:
        if archive.is_file() and zipfile.is_zipfile(archive):
            with zipfile.ZipFile(archive) as bundle:
                return bundle.read(filename).decode("utf-8")
    except (OSError, KeyError, ValueError):
        pass
    local = Path(__file__).with_name(filename)
    try:
        return local.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return ""


def load_data(filename: str) -> dict:
    """Read a JSON object from embedded recipe data, the pyz archive, or beside the running script."""
    embedded = globals().get("_EMBEDDED_DATA")
    if isinstance(embedded, dict) and isinstance(embedded.get(filename), dict):
        return embedded[filename]
    try:
        data = json.loads(load_text(filename))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


# --- generic: ui.catalog ---
class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


CATALOG: dict[str, str] = {
    "command.start": "[run] {label}",
    "command.done": "[done] {label}",
    "label:download.batch": "download {count} file(s) ({tool}, {connections} connection(s))",
    "label:download.aria2": "download with {tool}",
    "process.run": "[run] {argv_text}",
    "entry.retry_hint": "fix the environment and rerun this script; it is idempotent",
    "entry.cancelled": "cancelled",
    "label:deferred.wait": "waiting for {name} (up to {timeout}s)",
    "deferred.started": "{name} started in background: {argv_text} (timeout {timeout}s)",
    "deferred.start_failed": "{name} background task failed to start ({error}: {detail})",
    "deferred.none": "no background tasks to wait for",
    "deferred.waiting": "waiting for {count} background task(s): {names}",
    "deferred.timeout": "{name} timed out ({timeout}s) and was terminated",
    "deferred.done": "{name} completed",
    "deferred.failed": "{name} failed (exit {returncode}): {tail}",
    "deferred.failed_list": "background tasks failed: {names}",
    "retry.failed": "{label} failed: {code} {detail}; trying next source",
    "retry.all_failed": "all attempts failed: {attempts}",
}

ERRORS: dict[str, str] = {
    "version.empty": "{tool} cannot be empty; example: 1.2.3 or v1.2.3",
    "version.invalid": "{tool} accepts a version or a registered channel; received {received}",
    "cli.bare_not_allowed": "multi-target scripts require name=version; received {received}",
    "cli.tool_version_empty": "--tool-version requires version or name=version; received {received}",
    "cli.unknown_tool": "unknown tool name {name}; allowed: {allowed}",
    "download.all_failed": "all download URLs failed: {error}",
    "process.failed": "command failed (exit {returncode}): {argv}",
    "process.timeout": "command timed out ({seconds}s): {argv}",
    "process.spawn_failed": "command cannot start ({error}): {argv}",
    "aria2.unavailable": "downloader unavailable and automatic installation failed",
}

LEVEL_PREFIX: dict[str, str] = {"task": "[task]", "info": "[*]", "ok": "[done]", "skip": "[skip]", "warn": "[!]", "step": "[step]", "command": "[run]"}


def configure_catalog(catalog: Mapping[str, str] | None = None, errors: Mapping[str, str] | None = None, level_prefix: Mapping[str, str] | None = None) -> None:
    """Merge project-specific human text into the active catalog."""
    if catalog:
        CATALOG.update(catalog)
    if errors:
        ERRORS.update(errors)
    if level_prefix:
        LEVEL_PREFIX.update(level_prefix)


def _compact(value: object) -> str:
    if isinstance(value, (list, tuple, dict)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return str(value)


def _format(template: str, data: Mapping[str, object]) -> str:
    prepared = _SafeDict({key: _compact(value) for key, value in data.items()})
    mapped = {key: CATALOG.get(f"{key}:{raw}", raw) for key in ("component", "reason", "action", "mode", "stage") if key in data for raw in (str(data[key]),)}
    prepared.update(mapped)
    if "argv" in data and isinstance(data["argv"], (list, tuple)):
        prepared["argv_text"] = " ".join(str(part) for part in data["argv"])
    if "urls" in data and isinstance(data["urls"], (list, tuple)):
        prepared["urls_text"] = ", ".join(str(part) for part in data["urls"])
    return template.format_map(prepared)


def render_code(code: str, data: Mapping[str, object] | None = None) -> str:
    details = data or {}
    template = CATALOG.get(code)
    if template is None:
        suffix = " ".join(f"{key}={_compact(value)}" for key, value in details.items() if key != "argv")
        return f"{code} {suffix}".strip()
    return _format(template, details)


def render_event(event) -> str:
    data = dict(event.data)
    if event.code in {"command.start", "command.done", "command.failed", "command.timeout"} and "label" in data:
        label = str(data["label"])
        template = CATALOG.get(f"label:{label}") or CATALOG.get(label) or label
        return _format(template, data)
    template = CATALOG.get(event.code)
    if template is None:
        suffix = " ".join(f"{key}={_compact(value)}" for key, value in data.items() if key != "argv")
        return f"{event.code} {suffix}".strip()
    return _format(template, data)


def render_failure(code: str, details: Mapping[str, object]) -> str:
    template = ERRORS.get(code) or CATALOG.get(code)
    if template is None:
        payload = json.dumps(dict(details), ensure_ascii=False, sort_keys=True, default=str)
        return f"{code} {payload}"
    return _format(template, details)


# --- generic: ui.progress ---
def _char_width(char: str) -> int:
    if unicodedata.combining(char):
        return 0
    return 2 if unicodedata.east_asian_width(char) in {"W", "F"} else 1


def _display_width(text: str) -> int:
    return sum(_char_width(char) for char in text)


def _truncate_display(text: str, width: int) -> str:
    if width <= 0:
        return ""
    if _display_width(text) <= width:
        return text
    used = 0

    def fits(char: str) -> bool:
        nonlocal used
        used += _char_width(char)
        return used <= width - 1

    return "".join(itertools.takewhile(fits, text)) + "…"


class Spinner:
    """Terminal progress spinner; silent on non-TTY output."""

    UTF8_FRAMES = "⣾⣽⣻⢿⡿⣟⣯⣷"
    ASCII_FRAMES = "|/-\\"

    def __init__(self, message: str):
        self.message = message
        self._frames = self.UTF8_FRAMES if os.name != "nt" and "utf" in ((getattr(sys.stdout, "encoding", "") or "").lower()) else self.ASCII_FRAMES
        self._index = 0
        self._drawn_width = 0
        self.active = Spinner.is_tty()

    @staticmethod
    def is_tty() -> bool:
        try:
            return sys.stdout.isatty()
        except (AttributeError, OSError):
            return False

    def _line(self) -> str:
        frame = self._frames[self._index]
        columns = max(20, shutil.get_terminal_size((80, 20)).columns)
        return _truncate_display(f"[*] {self.message} {frame}", columns - 1)

    def tick(self) -> None:
        if not self.active:
            return
        self._index = (self._index + 1) % len(self._frames)
        line = self._line()
        width = _display_width(line)
        padding = " " * max(0, self._drawn_width - width)
        sys.stdout.write("\r" + line + padding)
        sys.stdout.flush()
        self._drawn_width = width

    def clear(self) -> None:
        if not self.active or not self._drawn_width:
            return
        sys.stdout.write("\r" + " " * self._drawn_width + "\r")
        sys.stdout.flush()
        self._drawn_width = 0


def _console_progress(code: str, data: dict) -> Spinner:
    return Spinner(render_code(code, data))


# --- generic: ui.console ---
class ConsoleReporter:
    """Prints symbolic events as human text through the active catalog."""

    def __init__(self) -> None:
        self._announced: set[str] = set()

    def emit(self, event) -> None:
        prefix = LEVEL_PREFIX.get(event.level, f"[{event.level}]")
        text = render_event(event)
        if event.level == "command" and event.code == "command.start" and "label" in event.data:
            rendered = f"[*] {text}"
        else:
            rendered = f"{prefix} {text}"
        print(rendered, flush=True)

    def progress(self, code: str, data: dict):
        return _console_progress(code, data)


# --- generic: ui.window ---
def entrypoint(main) -> None:
    """Human entrypoint: console display and exit-code mapping."""
    console = ConsoleReporter()
    set_runtime(console, console.progress)
    try:
        main()
    except ManualStep as step:
        if not _report_terminal("manual", step.code, step.details):
            print(f"[*] {render_failure(step.code, step.details)}", flush=True)
        sys.exit(0)
    except KitError as exc:
        if not _report_terminal("failure", exc.code, exc.details):
            print(f"[-] {render_failure(exc.code, exc.details)}", file=sys.stderr)
            print(f"[-] {render_code('entry.retry_hint')}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        if not _report_terminal("cancelled"):
            print(f"\n[-] {render_code('entry.cancelled')}", file=sys.stderr)
        sys.exit(130)


def _report_terminal(method: str, *args) -> bool:
    """Delegate a terminal state to the active reporter; False means it only speaks human."""
    handler = getattr(get_reporter(), method, None)
    if handler is None:
        return False
    handler(*args)
    return True


# --- generic: ui.cli ---
class Cli:
    """Shared CLI surface: program name, version flag, common switches, epilog."""

    LABELS: ClassVar[dict[str, str]] = {
        "version_help": "show installer version and exit",
        "check_help": "read-only check; no downloads or writes",
        "dry_run_help": "print the plan; no downloads or writes",
        "json_help": "emit machine-readable NDJSON events on stdout; implies non-interactive",
        "own_help": "use the script-managed copy instead of another installation",
        "yes_help": "skip interactive confirmation when the default is safe",
        "force_help": "reinstall or upgrade the script-managed copy",
        "defaults": "Defaults:",
        "installed": "When installed:",
        "uninstall": "Uninstall:",
        "examples": "Examples:",
        "exit_codes": "Exit codes: 0 success or already satisfied; 1 failure; 2 argument error or missing required non-interactive choice; 130 cancelled",
        "form_help": "package form: system-installer / user-installer / portable",
    }

    @staticmethod
    def program_name(fallback: str) -> str:
        name = Path(sys.argv[0]).name
        if name.endswith((".pyz", ".py")) and name != "__main__.py":
            return name
        if name.startswith("ltctm-install"):
            return name
        return fallback

    @classmethod
    def add_form_argument(cls, parser: argparse.ArgumentParser, choices: list[str]) -> None:
        parser.add_argument("--form", choices=choices, default=None, help=cls.LABELS["form_help"])

    @staticmethod
    def format_text(template: str, context: dict | None = None) -> str:
        """Format a project-owned text template; field names may contain simple expressions."""

        class _Formatter(string.Formatter):
            def get_field(self, field_name, args, kwargs):
                return eval(field_name, globals(), context or {}), field_name

        return _Formatter().vformat(template, (), {})

    @classmethod
    def parser(cls, prog: str, description: str, *, version: str, epilog: str = "") -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(prog=prog, description=description, epilog=epilog, formatter_class=argparse.RawDescriptionHelpFormatter)
        parser.add_argument("-V", "--version", action="version", version=f"{prog} {version}", help=cls.LABELS["version_help"])
        return parser

    @classmethod
    def add_common(cls, parser: argparse.ArgumentParser, *, force: bool = False, yes: bool = False, own: bool = False) -> None:
        parser.add_argument("--json", action="store_true", help=cls.LABELS["json_help"])
        group = parser.add_mutually_exclusive_group()
        group.add_argument("--check", action="store_true", help=cls.LABELS["check_help"])
        group.add_argument("--dry-run", action="store_true", help=cls.LABELS["dry_run_help"])
        if own:
            parser.add_argument("--own", action="store_true", help=cls.LABELS["own_help"])
        if yes:
            parser.add_argument("-y", "--yes", action="store_true", help=cls.LABELS["yes_help"])
        if force:
            parser.add_argument("--force", action="store_true", help=cls.LABELS["force_help"])

    @staticmethod
    def _parse_tool_version(raw: str, primary: str, allowed: set[str] | None, prefixes: tuple[str, ...], channels: tuple[str, ...], allow_bare: bool) -> tuple[str, str]:
        name, sep, version = raw.partition("=")
        if not sep:
            if not allow_bare:
                raise KitError("cli.bare_not_allowed", received=raw)
            name, version = primary, name
        name, version = name.strip().lower(), version.strip()
        if not name or not version:
            raise KitError("cli.tool_version_empty", received=raw)
        if allowed is not None and name not in allowed:
            raise KitError("cli.unknown_tool", name=name, allowed=sorted(allowed))
        return name, normalize_version(version, prefixes=prefixes, channels=channels, tool=name)

    @staticmethod
    def tool_versions(
        values: list[str] | None, *, primary: str, allowed: set[str] | None = None, prefixes: tuple[str, ...] = ("v",), channels: tuple[str, ...] = (), allow_bare: bool = True
    ) -> dict[str, str]:
        return dict(Cli._parse_tool_version(raw, primary, allowed, prefixes, channels, allow_bare) for raw in values or [])

    @classmethod
    def epilog(cls, *, defaults: str, installed: str, uninstall: str, doc: str | None = None, examples: str | None = None) -> str:
        parts = [cls.LABELS["defaults"], defaults, "", cls.LABELS["installed"], installed, "", cls.LABELS["uninstall"], uninstall]
        if examples:
            parts += ["", cls.LABELS["examples"], examples]
        parts += ["", cls.LABELS["exit_codes"]]
        if doc:
            parts += ["", f"{cls.LABELS.get('doc', 'Doc')}: {doc}"]
        return "\n".join(parts)


# --- generic: ui.json ---
class JsonReporter:
    """Machine reporter: NDJSON event lines on stdout, terminal objects on stderr."""

    owns_stdout = True

    def emit(self, event) -> None:
        record = {"type": "event", "level": event.level, "code": event.code, "data": dict(event.data)}
        print(json.dumps(record, ensure_ascii=False, sort_keys=True, default=str), flush=True)

    def progress(self, code: str, data: dict):
        return NullProgress()

    def failure(self, code: str, details: dict) -> None:
        _terminal_record("error", code, details)

    def manual(self, code: str, details: dict) -> None:
        _terminal_record("manual", code, details)

    def cancelled(self) -> None:
        print(json.dumps({"type": "cancelled"}, ensure_ascii=False, sort_keys=True), file=sys.stderr, flush=True)


def _terminal_record(kind: str, code: str, details: dict) -> None:
    record = {"type": kind, "code": code, "details": dict(details)}
    print(json.dumps(record, ensure_ascii=False, sort_keys=True, default=str), file=sys.stderr, flush=True)


def use_json_output() -> None:
    """Switch the active runtime to machine-readable NDJSON output."""
    reporter = JsonReporter()
    set_runtime(reporter, reporter.progress)


# --- script: business.install_hugo.catalog ---
_TOOL_DATA = load_data("install_hugo.json")
configure_catalog(_TOOL_DATA.get("catalog", {}), _TOOL_DATA.get("errors", {}), _TOOL_DATA.get("levels", {}))


Cli.LABELS.update(
    {
        "version_help": "显示安装器自身版本，不安装任何东西",
        "check_help": "只读检查当前状态，不下载、不写入；已满足退出 0，否则 1",
        "dry_run_help": "只打印本次计划，不下载、不写入",
        "json_help": "以机器可读 JSON 事件流（NDJSON）输出到 stdout，并禁用交互",
        "own_help": "不用系统 Hugo，强制用 <站点目录>/bin 里的副本",
        "yes_help": "跳过交互确认（别处已装、清理 ~/.bashrc 等）；危险卸载仍需对应开关",
        "force_help": "已装同版本也强制重装或升级",
        "defaults": "默认行为:",
        "installed": "已安装时:",
        "uninstall": "卸载:",
        "examples": "示例:",
        "exit_codes": "退出码：0 成功或已满足；1 失败；2 参数错误或非交互缺必答项；130 已取消",
        "doc": "文档",
    }
)

_BASE_PROGRAM_NAME = Cli.program_name


@staticmethod
def _program_name(fallback: str) -> str:
    name = Path(sys.argv[0]).name
    if name.startswith("ltctm-install"):
        return name
    return _BASE_PROGRAM_NAME(fallback)


Cli.program_name = _program_name


# --- script: business.install_hugo.cli ---
def build_parser() -> argparse.ArgumentParser:
    _EPILOG = _TOOL_DATA.get("cli_epilog", {})
    _CONTEXT = locals()
    epilog = Cli.epilog(**{key: Cli.format_text(value, _CONTEXT) for key, value in _EPILOG.items()})
    parser = Cli.parser(Cli.program_name("install_hugo.py"), "安装 Hugo extended 与 Hextra 主题到指定站点目录（不改系统 Hugo）", version=__version__, epilog=epilog)
    parser.add_argument("site", type=Path, metavar="站点目录", help="站点目录：Hugo 装到 <站点目录>/bin，Hextra 装到 <站点目录>/themes/hextra")
    parser.add_argument("--tool-version", action="append", metavar="名字=版本", help=f"hugo=... 或 hextra=...，可重复；不填取最新（回退 Hugo {HUGO_VERSION} / Hextra {HEXTRA_VERSION}）")
    Cli.add_common(parser, force=True)
    parser.add_argument("--own", dest="own", action="store_true", help=Cli.LABELS["own_help"])
    return parser


def requested_versions(args: argparse.Namespace) -> tuple[str | None, str | None]:
    pinned = Cli.tool_versions(args.tool_version, primary="hugo", allowed={"hugo", "hextra"}, allow_bare=False)
    return pinned.get("hugo"), pinned.get("hextra")


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if args.json:
        use_json_output()
    site = args.site.expanduser().resolve()
    if not site.is_dir():
        raise KitError("site.missing", site=str(site))
    hugo_version, hextra_version = requested_versions(args)
    if args.check:
        sys.exit(check(site, hugo_version=hugo_version, hextra_version=hextra_version, own=args.own))
    if args.dry_run:
        dry_run(site, hugo_version=hugo_version, hextra_version=hextra_version, own=args.own, force=args.force)
        return
    run_install(site, hugo_version=hugo_version, hextra_version=hextra_version, own=args.own, force=args.force)


if __name__ == "__main__":
    entrypoint(main)

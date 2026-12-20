"""Shared web-evidence cache."""

from __future__ import annotations

from importlib.metadata import version as _package_version

__version__ = _package_version("web-evidence-cache")

from .cli import COMMANDS, Command, Flag, build_parser, main, validate  # noqa: F401
from .commands import (  # noqa: F401
    _clean_license,
    as_record,
    cmd_attempt,
    cmd_delete,
    cmd_export,
    cmd_fetch,
    cmd_import,
    cmd_init,
    cmd_query,
    open_cache,
    parse_selector_flags,
)
from .network import Browser, GitHub, Http  # noqa: F401
from .records import Parsed, clean_url, digest, normalize_url, parse_facts, parse_record, record_path, render_record, store_text, url_host  # noqa: F401
from .store import *
from .store import Cache, CacheError, Fact, NetworkError, NotFoundError, RecordError, Selector, SqliteError, UsageError  # noqa: F401

__all__ = [name for name in globals() if not name.startswith("_")]

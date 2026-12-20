"""Time, facts, errors, output, schema, and SQLite storage."""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# ==================== 存储 ====================


def _project_root() -> Path:
    """The invoking project's root: git top-level when inside a repo, else cwd."""
    root = Path.cwd()
    if not shutil.which("git"):
        return root
    try:
        result = subprocess.run(["git", "rev-parse", "--show-toplevel"], check=False, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return root
    output = (result.stdout or "").strip()
    return Path(output) if result.returncode == 0 and output else root


def internal_dir() -> Path:
    """Project-internal directory (configurable, default `<project>/.cache`)."""
    configured = os.environ.get("PROJECT_INTERNAL_DIR")
    if not configured:
        return _project_root() / ".cache"
    path = Path(configured).expanduser()
    return path if path.is_absolute() else _project_root() / path


def evidence_dir() -> Path:
    """Directory holding evidence.sqlite, imported/, and conventionally inbox/."""
    return internal_dir() / "evidence"


def default_db_path() -> Path:
    """Resolve the SQLite path: EVIDENCE_CACHE_DB, else <evidence-dir>/evidence.sqlite."""
    configured = os.environ.get("EVIDENCE_CACHE_DB")
    return Path(configured) if configured else evidence_dir() / "evidence.sqlite"


DEFAULT_DB = default_db_path()
SCHEMA_VERSION = 1

# 包仓库：npm 官方优先、npmmirror 兜底（镜像可能滞后）；PyPI 只有官方 JSON API。
NPM_REGISTRIES = ("https://registry.npmjs.org", "https://registry.npmmirror.com")
PYPI_API = "https://pypi.org/pypi/{package}/json"

PAGE_KINDS = ("homepage", "docs", "repo", "release", "changelog", "faq", "store", "issue", "article", "other")
SOURCE_KINDS = ("official", "third_party", "community")
FRONTMATTER_RE = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)
SLUG_RE = re.compile(r"[^0-9A-Za-z._-]+")
# facts 的 key 与 selector 的 tag 都指向同一项内容（version、stars…），共用一套写法。
# 除必要情况外以字母开头；本身以数字开头的术语（7z、360、123 网盘等）允许直接用数字开头。
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
SELECTOR_TYPES = ("json", "css", "xpath", "regex")

# frontmatter 里认的键；host 只是导出时方便人看，导入时按 url 重算。
KNOWN_KEYS = {"subject", "url", "host", "title", "summary", "facts", "page_kind", "source_kind", "published_at", "fetched_at", "http_status", "etag", "last_modified", "lang", "fetched_by", "notes"}
DERIVED_KEYS = {"host", "content_hash", "size_bytes"}


# Timestamps are stored as naive clock time in a fixed offset. Default UTC; set
# EVIDENCE_CACHE_TZ_OFFSET=8 (or another hour offset) to use a local clock instead.
def _resolve_timezone():
    """Use an explicit IANA zone, then a fixed offset, then the system local zone."""
    name = os.environ.get("EVIDENCE_CACHE_TZ")
    if name:
        try:
            return ZoneInfo(name)
        except ZoneInfoNotFoundError:
            pass
    offset = os.environ.get("EVIDENCE_CACHE_TZ_OFFSET")
    if offset:
        try:
            return timezone(timedelta(hours=float(offset)))
        except ValueError:
            pass
    return datetime.now().astimezone().tzinfo or UTC


TZ = _resolve_timezone()
DT_FORMAT = "%Y-%m-%d %H:%M"

PAGE_FIELDS = (
    "subject",
    "host",
    "url",
    "page_kind",
    "source_kind",
    "title",
    "summary",
    "content",
    "content_hash",
    "published_at",
    "fetched_at",
    "http_status",
    "etag",
    "last_modified",
    "lang",
    "size_bytes",
    "fetched_by",
    "notes",
)


# -- 值类型 -----------------------------------------------------------------


@dataclass(frozen=True)
class Fact:
    key: str
    value: str
    date: str


@dataclass(frozen=True)
class Selector:
    """host 上的一条抽取规则：取哪一项（tag）、用哪种方言（type）、表达式是什么（value）。"""

    tag: str
    type: str
    value: str


# -- 时间 -------------------------------------------------------------------


def now() -> datetime:
    return datetime.now(TZ).replace(microsecond=0)


def clock(value: object) -> datetime:
    """Any accepted time input -> naive clock time in the configured offset."""
    return parse_moment(value).replace(tzinfo=None)


def _parse_text_moment(text: str) -> datetime:
    """Parse an ISO/date-only string; date-only values become midnight."""
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        try:
            return datetime.combine(date.fromisoformat(text), time.min)
        except ValueError as error:
            raise ValueError(f"cannot parse datetime: {text}") from error


def parse_moment(value: object) -> datetime:
    """Parse ISO 8601 / 'YYYY-MM-DD HH:MM:SS' / date-only into an aware datetime in the configured offset."""
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, date):
        moment = datetime.combine(value, time.min)
    else:
        text = str(value).strip()
        if text.endswith(("Z", "z")):
            text = f"{text[:-1]}+00:00"
        moment = _parse_text_moment(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=TZ)
    return moment.astimezone(TZ).replace(microsecond=0)


def parse_published(value: object) -> datetime | date | str | None:
    """页面自身日期可能只有年月，解析不了就原样保留。"""
    if value is None:
        return None
    if isinstance(value, datetime):
        return clock(value)
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    if "T" in text or " " in text:
        try:
            return clock(text)
        except ValueError:
            return text
    try:
        return date.fromisoformat(text)
    except ValueError:
        return text


def parse_fact_date(value: object) -> str:
    """事实日期：只读到日子就存 `YYYY-MM-DD`，读到时刻就存 `YYYY-MM-DDTHH:MM:SS`。"""
    if isinstance(value, datetime):
        return iso(value)
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return iso(parse_moment(text))


def iso(value: object) -> str:
    """时间 → ISO 文本，不带偏移：`2026-11-18T15:00:00`（按 +08:00 理解）。"""
    if isinstance(value, datetime):
        return clock(value).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        text = value.strip()
        if "T" in text or " " in text:
            try:
                return clock(text).isoformat()
            except ValueError:
                return text
        return text
    return "" if value is None else str(value)


def db_value(value: object) -> object:
    """写库前把时间转成 ISO 文本；sqlite3 的默认 datetime 适配器已弃用。"""
    return iso(value) if isinstance(value, (datetime, date)) else value


# -- 错误 -------------------------------------------------------------------
#
# 命令里只在必要时记录结构化日志；错误由 main() 统一输出到 stderr 并映射为退出码。


class CacheError(Exception):
    """Expected failure with a short English code and stable exit status."""

    exit_code = 1
    kind = "error"
    code = "runtime_error"


class UsageError(CacheError):
    """Invalid command arguments; exit code matches argparse."""

    exit_code = 2
    kind = "usage"
    code = "invalid_args"


class RecordError(CacheError):
    """One Markdown record failed validation."""

    code = "invalid_record"


class NotFoundError(CacheError):
    """No matching record or path."""

    kind = "not_found"
    code = "not_found"


class NetworkError(CacheError):
    """External request failed (timeout, DNS, non-200)."""

    code = "network_error"


class SqliteError(CacheError):
    """SQLite reported an error."""

    code = "sqlite_error"


class BrowserInstallRequired(CacheError):
    """The browser fallback needs explicit approval from the calling agent or user."""

    kind = "browser_install_required"
    code = "browser_install_required"


# -- 输出 -------------------------------------------------------------------


def emit(payload: object) -> None:
    """Data channel: stdout is one JSON object, ASCII-only."""
    if isinstance(payload, dict):
        payload = {"schema_version": SCHEMA_VERSION, **payload}
    sys.stdout.write(json.dumps(payload, ensure_ascii=True) + "\n")


def log(message: str, *, level: str = "info") -> None:
    """Log channel: stderr is one JSON object per line."""
    sys.stderr.write(json.dumps({"schema_version": SCHEMA_VERSION, "level": level, "message": message}, ensure_ascii=True) + "\n")


def report(error: CacheError) -> int:
    """Error channel: stderr is one JSON object; exit code comes from the error."""
    record = {"schema_version": SCHEMA_VERSION, "ok": False, "error": {"kind": error.kind, "code": error.code, "message": str(error)}}
    sys.stderr.write(json.dumps(record, ensure_ascii=True) + "\n")
    return error.exit_code


# -- 数据库 -----------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS pages ( id INTEGER PRIMARY KEY, subject TEXT NOT NULL, host TEXT NOT NULL, url TEXT NOT NULL UNIQUE, page_kind TEXT NOT NULL DEFAULT 'other',
source_kind TEXT NOT NULL DEFAULT 'official', title TEXT, summary TEXT, content TEXT, content_hash TEXT, published_at DATETIME, fetched_at DATETIME NOT NULL, http_status INTEGER, etag TEXT,
last_modified TEXT, lang TEXT, size_bytes INTEGER, fetched_by TEXT, notes TEXT );
CREATE TABLE IF NOT EXISTS facts ( page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE, key TEXT NOT NULL, value TEXT NOT NULL, date DATETIME NOT NULL, PRIMARY KEY (page_id, key) );
CREATE TABLE IF NOT EXISTS hosts ( host TEXT PRIMARY KEY, oks INTEGER NOT NULL DEFAULT 0, fails INTEGER NOT NULL DEFAULT 0, fail_streak INTEGER NOT NULL DEFAULT 0, last_ok_at DATETIME,
last_fail_at DATETIME, last_error TEXT, policy TEXT, updated_at DATETIME );
CREATE TABLE IF NOT EXISTS selectors ( host TEXT NOT NULL REFERENCES hosts(host) ON DELETE CASCADE, tag TEXT NOT NULL, type TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY (host, tag) );
CREATE INDEX IF NOT EXISTS pages_subject ON pages(subject);
CREATE INDEX IF NOT EXISTS pages_host ON pages(host);
CREATE INDEX IF NOT EXISTS pages_fetched_at ON pages(fetched_at);
CREATE INDEX IF NOT EXISTS pages_subject_source ON pages(subject, source_kind);
CREATE INDEX IF NOT EXISTS facts_key ON facts(key);
CREATE INDEX IF NOT EXISTS facts_date ON facts(date);
CREATE INDEX IF NOT EXISTS hosts_last_fail ON hosts(last_fail_at);"""


def _schema_signature(connection: sqlite3.Connection) -> tuple:
    """表、显式索引与视图的完整签名，用来判断缓存结构是否与代码一致。"""

    def rows(sql: str) -> tuple:
        return tuple((row[0], row[1]) for row in connection.execute(sql))

    return (
        rows("SELECT name, sql FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"),
        rows("SELECT name, sql FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL ORDER BY name"),
        rows("SELECT name, sql FROM sqlite_master WHERE type = 'view' ORDER BY name"),
    )


def _expected_schema() -> tuple:
    """用当前代码的 SCHEMA 在内存库里建一份结构，作为兼容性判断的基准。"""
    connection = sqlite3.connect(":memory:")
    try:
        connection.executescript(SCHEMA)
        return _schema_signature(connection)
    finally:
        connection.close()


class Cache:
    """一条连接、一句 SQL 一件事：只封装真正用到的那几个动作，不引入 ORM。"""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.conn = self._open(path)

    @staticmethod
    def _open(path: Path) -> sqlite3.Connection:
        """Open with SQLite's own concurrency controls."""
        connection = sqlite3.connect(path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 30000")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    # -- 基础动作

    def select(self, sql: str, params: Sequence[object] = ()) -> list[dict[str, object]]:
        return [dict(row) for row in self.conn.execute(sql, params)]

    def select_one(self, sql: str, params: Sequence[object] = ()) -> dict[str, object] | None:
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    # -- 结构

    def _has_tables(self) -> bool:
        return self.conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' LIMIT 1").fetchone() is not None

    def _schema_matches(self) -> bool:
        return _schema_signature(self.conn) == _expected_schema()

    @contextlib.contextmanager
    def _rebuild_lock(self):
        """Serialize schema rebuilds through a separate SQLite lock database."""
        connection = sqlite3.connect(f"{self.path}.lock", timeout=30)
        try:
            connection.execute("PRAGMA busy_timeout = 30000")
            connection.execute("BEGIN IMMEDIATE")
            yield
        finally:
            connection.rollback()
            connection.close()

    def _reset(self) -> None:
        """Delete the cache and sidecars, then recreate it from the current schema."""
        self.conn.close()
        for suffix in ("", "-wal", "-shm"):
            Path(f"{self.path}{suffix}").unlink(missing_ok=True)
        self.conn = self._open(self.path)

    def ensure_schema(self) -> None:
        """Create tables and indexes; rebuild if the schema differs from this code."""
        if self.path.exists() and self._has_tables() and not self._schema_matches():
            with self._rebuild_lock():
                if self.path.exists() and self._has_tables() and not self._schema_matches():
                    log("evidence cache schema mismatch; rebuilding")
                    self._reset()
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # -- 页面

    def page_by_url(self, url: str) -> dict[str, object] | None:
        return self.select_one("SELECT * FROM pages WHERE url = ?", (url,))

    def page_by_id(self, page_id: int) -> dict[str, object] | None:
        return self.select_one("SELECT * FROM pages WHERE id = ?", (page_id,))

    def count_pages(self) -> int:
        row = self.select_one("SELECT COUNT(*) AS total FROM pages")
        return int(row["total"]) if row else 0

    def upsert_page(self, record: dict[str, object], facts: list[Fact] | None) -> str:
        """按 url 插入或合并：文件里没写的字段不会抹掉库里已有的值。"""
        values = {field: db_value(record.get(field)) for field in PAGE_FIELDS}
        existing = self.select_one("SELECT id FROM pages WHERE url = ?", (record["url"],))
        with self.conn:
            if existing is None:
                row = dict(values)
                row["page_kind"] = row["page_kind"] or "other"
                row["source_kind"] = row["source_kind"] or "official"
                placeholders = ", ".join("?" * len(row))
                cursor = self.conn.execute(f"INSERT INTO pages ({', '.join(row)}) VALUES ({placeholders})", tuple(row.values()))
                page_id = int(cursor.lastrowid or 0)
                outcome = "inserted"
            else:
                page_id = int(existing["id"])
                merged = {field: value for field, value in values.items() if value is not None}
                # fetched_at 每次抓取都要前移，即使正文没变。
                merged["fetched_at"] = values["fetched_at"]
                assignments = ", ".join(f"{field} = ?" for field in merged)
                self.conn.execute(f"UPDATE pages SET {assignments} WHERE id = ?", (*merged.values(), page_id))
                outcome = "updated"
            if facts is not None:
                self.replace_facts(page_id, facts)
        return outcome

    def replace_facts(self, page_id: int, facts: Sequence[Fact]) -> None:
        self.conn.execute("DELETE FROM facts WHERE page_id = ?", (page_id,))
        if facts:
            self.conn.executemany("INSERT INTO facts (page_id, key, value, date) VALUES (?, ?, ?, ?)", [(page_id, fact.key, fact.value, fact.date) for fact in facts])

    def facts_map(self, page_ids: Sequence[int]) -> dict[int, list[dict[str, object]]]:
        """一次取回多页的事实；按 key 排序，导出结果稳定。"""
        if not page_ids:
            return {}
        placeholders = ", ".join("?" * len(page_ids))
        rows = self.select(f"SELECT page_id, key, value, date FROM facts WHERE page_id IN ({placeholders}) ORDER BY page_id, key", tuple(page_ids))
        grouped: dict[int, list[dict[str, object]]] = {}
        for row in rows:
            grouped.setdefault(int(row["page_id"]), []).append({"key": row["key"], "value": row["value"], "date": row["date"]})
        return grouped

    # -- host

    @staticmethod
    def _host_update(existing: dict[str, object], *, ok: bool, count: bool, moment: str, error: str | None, policy: str | None) -> dict[str, object]:
        """已有一行时的增量字段：成功与失败分别更新计数、时间与错误。"""
        update: dict[str, object] = {"updated_at": moment}
        if count:
            update["oks"] = int(existing.get("oks") or 0) + (1 if ok else 0)
            update["fails"] = int(existing.get("fails") or 0) + (0 if ok else 1)
            update["fail_streak"] = 0 if ok else int(existing.get("fail_streak") or 0) + 1
            if ok:
                update["last_ok_at"] = moment
            else:
                update["last_fail_at"] = moment
                update["last_error"] = error
        if policy:
            update["policy"] = policy
        return update

    def touch_host(self, host: str, *, ok: bool, error: str | None = None, policy: str | None = None, selectors: Sequence[Selector] | None = None, count: bool = True) -> dict[str, object]:
        """记一次抓取结果：成功清零失败计数，失败累加；count=False 时只更新策略与选择器。"""
        if not host:
            raise UsageError("cannot touch a host without a name")
        moment = iso(now())
        existing = self.select_one("SELECT * FROM hosts WHERE host = ?", (host,))
        with self.conn:
            if existing is None:
                row: dict[str, object] = {
                    "host": host,
                    "oks": 1 if ok and count else 0,
                    "fails": 0 if ok or not count else 1,
                    "fail_streak": 0 if ok or not count else 1,
                    "last_ok_at": moment if ok and count else None,
                    "last_fail_at": moment if (not ok and count) else None,
                    "last_error": error if (not ok and count) else None,
                    "policy": policy,
                    "updated_at": moment,
                }
                fields = ", ".join(row)
                placeholders = ", ".join("?" * len(row))
                self.conn.execute(f"INSERT INTO hosts ({fields}) VALUES ({placeholders})", tuple(row.values()))
                state = row
            else:
                update = Cache._host_update(existing, ok=ok, count=count, moment=moment, error=error, policy=policy)
                assignments = ", ".join(f"{field} = ?" for field in update)
                self.conn.execute(f"UPDATE hosts SET {assignments} WHERE host = ?", (*update.values(), host))
                state = {**existing, **update}
            if selectors:
                self.set_selectors(host, selectors)
        return state

    def set_selectors(self, host: str, selectors: Sequence[Selector]) -> None:
        """同一 tag 覆盖、其他 tag 保留：改一条规则不必重写这个站的全部规则。"""
        self.conn.executemany(
            "INSERT INTO selectors (host, tag, type, value) VALUES (?, ?, ?, ?) ON CONFLICT(host, tag) DO UPDATE SET type = excluded.type, value = excluded.value",
            [(host, item.tag, item.type, item.value) for item in selectors],
        )

    def host_selectors(self, hosts: Sequence[str]) -> dict[str, list[dict[str, object]]]:
        """一次取回多个站的抽取规则，按 tag 排序。"""
        if not hosts:
            return {}
        placeholders = ", ".join("?" * len(hosts))
        rows = self.select(f"SELECT host, tag, type, value FROM selectors WHERE host IN ({placeholders}) ORDER BY host, tag", tuple(hosts))
        grouped: dict[str, list[dict[str, object]]] = {}
        for row in rows:
            grouped.setdefault(str(row["host"]), []).append({"tag": row["tag"], "type": row["type"], "value": row["value"]})
        return grouped


def where_sql(conditions: Sequence[str]) -> str:
    return f" WHERE {' AND '.join(conditions)}" if conditions else ""


def host_state(row: dict[str, object], selectors: Sequence[dict[str, object]], *, threshold: int, days: int) -> dict[str, object]:
    """给 host 行补 blocked 判断，并挂上这个站的抽取规则。"""
    last_fail = row.get("last_fail_at")
    recent = False
    if last_fail:
        try:
            recent = parse_moment(str(last_fail)) >= now() - timedelta(days=days)
        except ValueError:
            recent = False
    return {
        "host": row.get("host"),
        "oks": row.get("oks"),
        "fails": row.get("fails"),
        "fail_streak": row.get("fail_streak"),
        "last_ok_at": iso(row.get("last_ok_at")) if row.get("last_ok_at") else None,
        "last_fail_at": iso(row.get("last_fail_at")) if row.get("last_fail_at") else None,
        "last_error": row.get("last_error"),
        "policy": row.get("policy"),
        "selectors": list(selectors),
        "blocked": int(row.get("fail_streak") or 0) >= threshold and recent,
    }

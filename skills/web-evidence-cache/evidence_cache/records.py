"""Markdown record parsing, rendering, and storage adapters."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import yaml

from .store import (
    DERIVED_KEYS,
    FRONTMATTER_RE,
    KEY_RE,
    KNOWN_KEYS,
    PAGE_KINDS,
    SLUG_RE,
    SOURCE_KINDS,
    Cache,
    Fact,
    RecordError,
    UsageError,
    clock,
    iso,
    now,
    parse_fact_date,
    parse_moment,
    parse_published,
)

# ==================== 记录 ====================


@dataclass
class Parsed:
    record: dict[str, object]
    facts: list[Fact] | None  # None：文件里没写 facts，保留库里已有的
    warnings: list[str]


def normalize_url(url: str) -> str:
    """Drop the fragment, keep scheme/host/path/query verbatim."""
    parts = urlsplit(url.strip())
    if not parts.netloc:
        raise ValueError(f"not a full URL: {url}")
    return urlunsplit((parts.scheme or "https", parts.netloc, parts.path, parts.query, ""))


def url_host(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


def digest(*parts: str | None) -> str:
    payload = "\n".join(part for part in parts if part)
    return hashlib.sha256(payload.encode("utf-8", "replace")).hexdigest()[:16]


def clean_url(url: str) -> str:
    """命令行里的 URL：不完整属于用法问题，不是记录问题。"""
    try:
        return normalize_url(url)
    except ValueError as error:
        raise UsageError(str(error)) from None


def parse_facts(meta: dict[str, object]) -> list[Fact] | None:
    """facts 是 `key` / `value` / `date` 三元组的列表；缺日期就报错，别让事实失去核对时间。"""
    raw = meta.get("facts")
    if raw is None:
        return None
    if not isinstance(raw, (list, tuple)):
        raise RecordError("facts must be a list of key/value/date mappings")
    facts: list[Fact] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        label = f"facts[{index}]"
        if isinstance(item, str):
            raise RecordError(f"{label}: bare strings are not accepted; write - key: version / value: ... / date: ...")
        if not isinstance(item, dict):
            raise RecordError(f"{label}: expected a mapping with key, value and date")
        extra = sorted(set(map(str, item)) - {"key", "value", "date"})
        if extra:
            raise RecordError(f"{label}: unknown field(s): {', '.join(extra)}")
        key = str(item.get("key") or "").strip()
        if not key:
            raise RecordError(f"{label}: missing key")
        if not KEY_RE.match(key):
            raise RecordError(f"{label}: key must start with a letter or digit and use a-z, 0-9, '.', '_' or '-' (got {key!r})")
        if key in seen:
            raise RecordError(f"{label}: duplicate key {key!r}")
        value = str(item.get("value") if item.get("value") is not None else "").strip()
        if not value:
            raise RecordError(f"{label}: missing value for {key!r}")
        raw_date = item.get("date")
        if raw_date in (None, ""):
            raise RecordError(f"{label}: missing date for {key!r} (use YYYY-MM-DD)")
        try:
            stamp = parse_fact_date(raw_date)
        except ValueError:
            raise RecordError(f"{label}: cannot parse date {raw_date!r} for {key!r} (use YYYY-MM-DD)") from None
        facts.append(Fact(key, value, stamp))
        seen.add(key)
    return facts


class Frontmatter:
    """YAML frontmatter codec used by the record parser and renderer."""

    @staticmethod
    def load(text: str) -> dict:
        try:
            value = yaml.safe_load(text) or {}
        except yaml.YAMLError as error:
            raise ValueError(str(error)) from None
        return value

    @staticmethod
    def dump(meta: dict[str, object]) -> str:
        return yaml.safe_dump(meta, allow_unicode=True, sort_keys=False, default_flow_style=False).rstrip()


def parse_record(text: str) -> Parsed:
    """Parse one Markdown record into columns; returns (record, facts, warnings)."""
    match = FRONTMATTER_RE.match(text)
    if not match:
        raise RecordError("missing YAML frontmatter (file must start with ---)")
    try:
        meta = Frontmatter.load(match.group(1))
    except ValueError as error:
        raise RecordError(f"bad frontmatter: {str(error).replace(chr(10), ' ')}") from None
    if not isinstance(meta, dict):
        raise RecordError("frontmatter must be a mapping")

    warnings = [f"ignored unknown field: {key}" for key in meta if key not in KNOWN_KEYS and key not in DERIVED_KEYS]
    body = text[match.end() :].strip()

    subject = str(meta.get("subject") or "").strip()
    raw_url = str(meta.get("url") or "").strip()
    if not subject or not raw_url:
        raise RecordError("subject and url are required")
    try:
        url = normalize_url(raw_url)
    except ValueError as error:
        raise RecordError(str(error)) from None

    def pick(name: str) -> str | None:
        value = meta.get(name)
        return None if value is None or str(value).strip() == "" else str(value).strip()

    page_kind = pick("page_kind")
    source_kind = pick("source_kind")
    if page_kind and page_kind not in PAGE_KINDS:
        raise RecordError(f"unsupported page_kind: {page_kind} (choose from {', '.join(PAGE_KINDS)})")
    if source_kind and source_kind not in SOURCE_KINDS:
        raise RecordError(f"unsupported source_kind: {source_kind} (choose from {', '.join(SOURCE_KINDS)})")

    status = meta.get("http_status")
    record: dict[str, object] = {
        "subject": subject,
        "url": url,
        "host": url_host(url),
        "page_kind": page_kind,
        "source_kind": source_kind,
        "title": pick("title"),
        "summary": pick("summary"),
        "content": body or None,
        "published_at": parse_published(meta.get("published_at")),
        "http_status": int(status) if status not in (None, "") else None,
        "etag": pick("etag"),
        "last_modified": pick("last_modified"),
        "lang": pick("lang"),
        "fetched_by": pick("fetched_by"),
        "notes": pick("notes"),
    }
    fetched_at = pick("fetched_at")
    record["fetched_at"] = parse_moment(fetched_at) if fetched_at else now()
    if record["content"]:
        record["content_hash"] = digest(str(record["content"]))
        record["size_bytes"] = len(str(record["content"]).encode("utf-8"))
    return Parsed(record, parse_facts(meta), warnings)


def render_record(row: dict[str, object], facts: Sequence[dict[str, object]]) -> str:
    """Render one row as the same Markdown shape that `import` accepts."""
    meta: dict[str, object] = {"subject": row.get("subject"), "url": row.get("url"), "host": row.get("host"), "title": row.get("title"), "summary": row.get("summary")}
    if facts:
        meta["facts"] = [{"key": fact["key"], "value": fact["value"], "date": iso(fact["date"])} for fact in facts]
    meta["page_kind"] = row.get("page_kind")
    meta["source_kind"] = row.get("source_kind")
    if row.get("published_at"):
        meta["published_at"] = parse_published(row["published_at"])
    try:
        meta["fetched_at"] = clock(row.get("fetched_at"))
    except ValueError:
        meta["fetched_at"] = row.get("fetched_at")
    for key in ("http_status", "etag", "last_modified", "lang", "fetched_by", "notes"):
        if row.get(key) not in (None, ""):
            meta[key] = row[key]
    frontmatter = Frontmatter.dump(meta)
    body = str(row.get("content") or "").strip()
    return f"---\n{frontmatter}\n---\n\n{body}\n" if body else f"---\n{frontmatter}\n---\n"


def record_path(out_dir: Path, row: dict[str, object]) -> Path:
    parts = urlsplit(str(row["url"]))
    stem = SLUG_RE.sub("_", f"{parts.hostname or 'site'}{parts.path}".rstrip("/")) or "page"
    return out_dir / f"{stem[:80]}-{digest(str(row['url']))[:8]}.md"


def store_text(cache: Cache, text: str) -> tuple[str, list[str], str]:
    parsed = parse_record(text)
    return cache.upsert_page(parsed.record, parsed.facts), parsed.warnings, str(parsed.record["host"])

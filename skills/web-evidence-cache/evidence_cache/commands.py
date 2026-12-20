"""CLI command implementations."""

from __future__ import annotations

import argparse
import contextlib
import os
import sys
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from .network import GitHub, Http
from .records import clean_url, record_path, render_record, store_text, url_host
from .store import (
    FRONTMATTER_RE,
    KEY_RE,
    NPM_REGISTRIES,
    PYPI_API,
    SELECTOR_TYPES,
    Cache,
    CacheError,
    Fact,
    NetworkError,
    NotFoundError,
    Selector,
    UsageError,
    emit,
    host_state,
    iso,
    log,
    now,
    parse_published,
    where_sql,
)

# ==================== 通用 helpers ====================


def open_cache(args: argparse.Namespace) -> Cache:
    cache = Cache(args.db)
    cache.ensure_schema()
    return cache


def as_record(row: dict[str, object], facts: Sequence[dict[str, object]], *, with_content: bool = False) -> dict[str, object]:
    """Database row to JSON record: ISO times, facts list, optional content."""
    record = {key: value for key, value in row.items() if key != "content" or with_content}
    if record.get("fetched_at"):
        record["fetched_at"] = iso(record["fetched_at"])
    if record.get("published_at") is not None:
        record["published_at"] = iso(record["published_at"])
    record["facts"] = [{"key": fact["key"], "value": fact["value"], "date": iso(fact["date"])} for fact in facts]
    return record


def _positive(value: int, name: str) -> int:
    if value < 1:
        raise UsageError(f"{name} must be >= 1")
    return value


# ==================== commands ====================


def cmd_init(args: argparse.Namespace) -> int:
    cache = open_cache(args)
    emit({"ok": True, "db": str(cache.path), "pages": cache.count_pages()})
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    cache = open_cache(args)
    results: list[dict[str, object]] = []
    archived = 0

    def handle(name: str, text: str) -> None:
        try:
            outcome, warnings, host = store_text(cache, text)
        except CacheError as error:
            results.append({"source": name, "result": "failed", "error": str(error), "code": error.code})
            return
        # Importing a page means this host was just fetched successfully.
        cache.touch_host(host, ok=True)
        entry: dict[str, object] = {"source": name, "result": outcome, "host": host}
        if warnings:
            entry["warnings"] = warnings
        results.append(entry)

    if args.path == "-":
        handle("<stdin>", sys.stdin.buffer.read().decode("utf-8", "replace"))
    else:
        target = Path(args.path)
        if not target.exists():
            raise NotFoundError(f"path not found: {target}")
        files = sorted(target.glob("*.md")) if target.is_dir() else [target]
        if not files:
            raise NotFoundError(f"no .md files in {target}")
        for file in files:
            text = file.read_text(encoding="utf-8", errors="replace")
            # Skip non-record notes in a directory; a single bad file is an error.
            if target.is_dir() and not FRONTMATTER_RE.match(text):
                results.append({"source": file.name, "result": "skipped", "reason": "no frontmatter"})
                continue
            handle(file.name, text)
            if args.archive and target.is_dir() and results[-1]["result"] != "failed":
                archive_dir = Path(args.archive_dir) if args.archive_dir else cache.path.parent / "imported"
                archive_dir.mkdir(parents=True, exist_ok=True)
                file.replace(archive_dir / file.name)
                archived += 1

    counts = {"inserted": 0, "updated": 0, "failed": 0, "skipped": 0}
    for entry in results:
        counts[str(entry["result"])] += 1
    for entry in results:
        if entry["result"] == "failed":
            log(f"failed: {entry['source']}: {entry['error']}", level="error")
    emit({"ok": counts["failed"] == 0, **counts, "archived": archived, "results": results})
    return 1 if counts["failed"] else 0


def cmd_export(args: argparse.Namespace) -> int:
    cache = open_cache(args)

    if args.url:
        if args.output:
            raise UsageError("--url and --output cannot be combined")
        row = cache.page_by_url(clean_url(args.url))
        if row is None:
            raise NotFoundError(f"not found: {args.url}")
        facts = cache.facts_map([int(row["id"])]).get(int(row["id"]), [])
        # Exported Markdown is the only non-JSON stdout payload; write it as UTF-8.
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stdout.write(render_record(row, facts))
        return 0

    if not args.output:
        raise UsageError("multi-record export needs --output DIR; single record uses --url")
    where, params = [], []
    if args.subject:
        where.append("subject LIKE ?")
        params.append(f"%{args.subject}%")
    rows = cache.select(f"SELECT * FROM pages{where_sql(where)} ORDER BY subject, url", params)
    facts = cache.facts_map([int(row["id"]) for row in rows])
    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    for row in rows:
        page_facts = facts.get(int(row["id"]), [])
        record_path(out_dir, row).write_text(render_record(row, page_facts), encoding="utf-8", newline="\n")
    emit({"ok": True, "exported": len(rows), "directory": str(out_dir)})
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    cache = open_cache(args)
    if args.view == "page":
        return _query_page(cache, args)
    if args.view == "pages":
        return _query_pages(cache, args)
    if args.view == "summary":
        return _query_summary(cache, args)
    if args.view == "stats":
        return _query_stats(cache, args)
    if args.view == "hosts":
        return _query_hosts(cache, args)
    raise UsageError(f"unsupported view: {args.view}")


def _query_page(cache: Cache, args: argparse.Namespace) -> int:
    if (args.url is None) == (args.id is None):
        raise UsageError("page view needs exactly one of --url or --id")
    row = cache.page_by_id(args.id) if args.id is not None else cache.page_by_url(clean_url(args.url))
    if row is None:
        raise NotFoundError("no matching record")
    page_id = int(row["id"])
    facts = cache.facts_map([page_id]).get(page_id, [])
    emit({"ok": True, "view": "page", "page": as_record(row, facts, with_content=True)})
    return 0


def _query_pages(cache: Cache, args: argparse.Namespace) -> int:
    limit = _positive(args.limit, "--limit")
    where: list[str] = []
    params: list[object] = []
    if args.url is not None:
        where.append("p.url = ?")
        params.append(clean_url(args.url))
    if args.id is not None:
        where.append("p.id = ?")
        params.append(args.id)
    if args.subject:
        where.append("p.subject LIKE ?")
        params.append(f"%{args.subject}%")
    if args.host:
        where.append("p.host = ?")
        params.append(args.host)
    if args.source_kind:
        where.append("p.source_kind = ?")
        params.append(args.source_kind)
    if args.page_kind:
        where.append("p.page_kind = ?")
        params.append(args.page_kind)
    if args.search:
        pattern = f"%{args.search}%"
        where.append("(p.title LIKE ? OR p.summary LIKE ? OR p.content LIKE ? OR EXISTS (SELECT 1 FROM facts f WHERE f.page_id = p.id AND (f.key LIKE ? OR f.value LIKE ?)))")
        params.extend([pattern] * 5)
    cutoff: str | None = None
    if args.stale_days is not None:
        if args.stale_days < 0:
            raise UsageError("--stale-days must be >= 0")
        cutoff = iso(now() - timedelta(days=args.stale_days))
        where.append("p.fetched_at < ?")
        params.append(cutoff)
    order = "p.fetched_at ASC, p.subject" if cutoff else "p.fetched_at DESC, p.subject"
    rows = cache.select(f"SELECT p.* FROM pages p{where_sql(where)} ORDER BY {order} LIMIT ?", (*params, limit))
    facts = cache.facts_map([int(row["id"]) for row in rows])
    payload: dict[str, object] = {"ok": True, "view": "pages", "count": len(rows), "pages": [as_record(row, facts.get(int(row["id"]), [])) for row in rows]}
    if cutoff is not None:
        payload["stale_days"] = args.stale_days
        payload["cutoff"] = cutoff
    emit(payload)
    return 0


def _query_summary(cache: Cache, args: argparse.Namespace) -> int:
    like = f"%{args.subject}%" if args.subject else None
    rows = cache.select(
        """
        SELECT subject, COUNT(*) AS pages, SUM(source_kind = 'official') AS official, SUM(source_kind = 'third_party') AS third_party, COUNT(DISTINCT host) AS hosts, MIN(fetched_at) AS oldest,
        MAX(fetched_at) AS newest FROM pages WHERE (? IS NULL OR subject LIKE ?) GROUP BY subject ORDER BY newest DESC;""",
        (args.subject, like),
    )
    subjects = [{**row, "oldest": iso(row["oldest"]) if row.get("oldest") else None, "newest": iso(row["newest"]) if row.get("newest") else None} for row in rows]
    emit({"ok": True, "view": "summary", "count": len(subjects), "subjects": subjects})
    return 0


def _query_stats(cache: Cache, args: argparse.Namespace) -> int:
    total = cache.count_pages()
    by_source = {row["k"]: row["n"] for row in cache.select("SELECT source_kind AS k, COUNT(*) AS n FROM pages GROUP BY k ORDER BY k")}
    by_kind = {row["k"]: row["n"] for row in cache.select("SELECT page_kind AS k, COUNT(*) AS n FROM pages GROUP BY k ORDER BY k")}
    span = cache.select_one("SELECT MIN(fetched_at) AS a, MAX(fetched_at) AS b FROM pages") or {}
    emit(
        {
            "ok": True,
            "view": "stats",
            "db": str(cache.path),
            "total": total,
            "by_source": by_source,
            "by_page_kind": by_kind,
            "oldest": iso(span.get("a")) if span.get("a") else None,
            "newest": iso(span.get("b")) if span.get("b") else None,
        }
    )
    return 0


def _query_hosts(cache: Cache, args: argparse.Namespace) -> int:
    limit = _positive(args.limit, "--limit")
    _positive(args.threshold, "--threshold")
    if args.days < 0:
        raise UsageError("--days must be >= 0")
    where: list[str] = []
    params: list[object] = []
    if args.host:
        where.append("host = ?")
        params.append(args.host.strip().removeprefix("www."))
    if args.failing:
        where.append("fail_streak > 0")
    rows = cache.select(f"SELECT * FROM hosts{where_sql(where)} ORDER BY fail_streak DESC, updated_at DESC LIMIT ?", (*params, limit))
    selectors = cache.host_selectors([str(row["host"]) for row in rows])
    records = [host_state(row, selectors.get(str(row["host"]), []), threshold=args.threshold, days=args.days) for row in rows]
    if args.blocked:
        records = [record for record in records if record["blocked"]]
    emit({"ok": True, "view": "hosts", "count": len(records), "threshold": args.threshold, "days": args.days, "hosts": records})
    return 0


def cmd_delete(args: argparse.Namespace) -> int:
    cache = open_cache(args)
    if args.url:
        rows = cache.select("SELECT id FROM pages WHERE url = ?", (clean_url(args.url),))
    else:
        rows = cache.select("SELECT id FROM pages WHERE subject = ?", (args.subject,))
    if not rows:
        raise NotFoundError("no matching record")
    if not args.yes:
        raise UsageError(f"--yes required to delete {len(rows)} record(s)")
    with cache.conn:
        cache.conn.executemany("DELETE FROM pages WHERE id = ?", [(row["id"],) for row in rows])
    emit({"ok": True, "deleted": len(rows)})
    return 0


def parse_selector_flags(values: list[str] | None) -> list[Selector]:
    """Parse `--selector TAG=TYPE: EXPR`, for example `version=json: .tag_name`."""
    selectors: list[Selector] = []
    seen: set[str] = set()
    for item in values or []:
        tag, _, expression = item.partition("=")
        kind, colon, body = expression.partition(":")
        tag, kind, body = tag.strip(), kind.strip().lower(), body.strip()
        if not tag or not colon or not body:
            raise UsageError(f"selector must be TAG=TYPE: EXPR (json:, css:, xpath:, regex:), got: {item}")
        if not KEY_RE.match(tag):
            raise UsageError(f"selector tag must start with a letter or digit and use a-z, 0-9, '.', '_' or '-' (got {tag!r})")
        if kind not in SELECTOR_TYPES:
            raise UsageError(f"selector type must be one of {', '.join(SELECTOR_TYPES)}, got: {kind!r}")
        if tag in seen:
            raise UsageError(f"duplicate selector tag: {tag}")
        selectors.append(Selector(tag, kind, body))
        seen.add(tag)
    return selectors


def cmd_attempt(args: argparse.Namespace) -> int:
    cache = open_cache(args)
    host = args.host.strip().removeprefix("www.") if args.host else url_host(clean_url(args.url))
    if not host:
        raise UsageError("cannot derive host")
    _positive(args.threshold, "--threshold")
    if args.days < 0:
        raise UsageError("--days must be >= 0")
    selectors = parse_selector_flags(args.selector)

    if args.no_count:
        if not (args.policy or selectors):
            raise UsageError("--no-count needs --policy or --selector")
        state = cache.touch_host(host, ok=True, policy=args.policy, selectors=selectors, count=False)
        emit({"ok": True, "host": host, "result": "meta", **host_state(state, cache.host_selectors([host]).get(host, []), threshold=args.threshold, days=args.days)})
        return 0

    state = cache.touch_host(host, ok=not args.fail, error=args.error, policy=args.policy, selectors=selectors)
    emit({"ok": True, "host": host, "result": "failed" if args.fail else "ok", **host_state(state, cache.host_selectors([host]).get(host, []), threshold=args.threshold, days=args.days)})
    return 0


def _clean_license(value: object) -> str | None:
    """Reduce a registry license field to one short fact value."""
    if isinstance(value, dict):
        value = value.get("type") or value.get("name")
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    if not text or len(text) > 64:
        return None
    return text


def _store_package(cache: Cache, *, subject: str, url: str, title: str, summary: str | None, version: str, version_date: str, license_text: str | None, notes: str, checked_at: datetime) -> str:
    """Write one package registry record as page_kind=store; return inserted or updated."""
    checked = checked_at.date().isoformat()
    facts = [Fact("version", version, version_date)]
    if license_text:
        facts.append(Fact("license", license_text, checked))
    record = {
        "subject": subject,
        "url": url,
        "host": url_host(url),
        "page_kind": "store",
        "source_kind": "official",
        "title": title,
        "summary": summary,
        "published_at": None,
        "fetched_at": checked_at,
        "http_status": 200,
        "fetched_by": notes.split(":", 1)[0],
        "notes": notes,
    }
    return cache.upsert_page(record, facts)


def cmd_fetch(args: argparse.Namespace) -> int:
    cache = open_cache(args)
    target = args.target.strip()
    if not target:
        raise UsageError("--target cannot be empty")
    if args.source == "github":
        return _fetch_github(cache, args, target)
    if args.install_browser:
        raise UsageError("--install-browser is only valid with --source github")
    if args.source == "npm":
        return _fetch_npm(cache, args, target)
    if args.source == "pypi":
        return _fetch_pypi(cache, args, target)
    raise UsageError(f"unsupported source: {args.source}")


def _fetch_github(cache: Cache, args: argparse.Namespace, repo: str) -> int:
    repo = repo.strip("/")
    if repo.count("/") != 1:
        raise UsageError(f"--target for github must be owner/name, got: {args.target}")
    # Evidence must always be fetched fresh: bypass the version cache.
    with contextlib.redirect_stdout(sys.stderr):
        data = GitHub.repo_info(repo, allow_browser_install=args.install_browser)
        release = GitHub.latest_release(repo, fresh=True, allow_browser_install=args.install_browser)
    if data is None:
        cache.touch_host("api.github.com", ok=False, error="network error")
        raise NetworkError(f"github {repo}: could not load repository metadata (network or API limit; set GITHUB_API_TOKEN to raise quota)")
    cache.touch_host("api.github.com", ok=True)
    release = release or {}

    checked_at = now()
    payload: dict[str, object] = {
        "ok": True,
        "source": "github",
        "repo": data.get("full_name") or repo,
        "url": data.get("html_url"),
        "stars": data.get("stargazers_count"),
        "license": (data.get("license") or {}).get("spdx_id"),
        "archived": data.get("archived"),
        "pushed_at": data.get("pushed_at"),
        "description": data.get("description"),
        "version": release.get("tag_name"),
        "published_at": release.get("published_at"),
        "authenticated": bool(os.environ.get("GITHUB_API_TOKEN") or os.environ.get("GITHUB_TOKEN")),
        "checked_at": iso(checked_at),
    }
    if not payload["authenticated"]:
        log("GITHUB_API_TOKEN not set; anonymous limit is 60 req/h")

    if args.store:
        subject = args.subject or str(data.get("name") or repo)
        checked = checked_at.date().isoformat()
        facts: list[Fact] = []
        if payload["stars"] is not None:
            facts.append(Fact("stars", str(payload["stars"]), checked))
        if payload["license"]:
            facts.append(Fact("license", str(payload["license"]), checked))
        if payload["version"]:
            # A version fact is dated by its release date, not the fetch date.
            released = str(payload["published_at"] or "")[:10] or checked
            facts.append(Fact("version", str(payload["version"]), released))
        record = {
            "subject": subject,
            "url": payload["url"],
            "host": url_host(str(payload["url"])),
            "page_kind": "repo",
            "source_kind": "official",
            "title": payload["repo"],
            "summary": payload["description"],
            "published_at": parse_published(str(payload["published_at"])[:10]) if payload["published_at"] else None,
            "fetched_at": checked_at,
            "http_status": 200,
            "fetched_by": "github-api",
            "notes": "GitHub REST API: /repos + /releases/latest",
        }
        payload["subject"] = subject
        payload["stored"] = cache.upsert_page(record, facts or None)

    emit(payload)
    return 0


def _fetch_npm(cache: Cache, args: argparse.Namespace, package: str) -> int:
    encoded = quote(package, safe="")
    with contextlib.redirect_stdout(sys.stderr):
        data = Http.get_json([f"{base}/{encoded}/latest" for base in NPM_REGISTRIES])
    if not isinstance(data, dict) or not data.get("version"):
        cache.touch_host("registry.npmjs.org", ok=False, error="network error")
        raise NetworkError(f"npm {package}: could not load version metadata (network or package not found)")
    cache.touch_host("registry.npmjs.org", ok=True)

    checked_at = now()
    version = str(data["version"])
    license_text = _clean_license(data.get("license"))
    payload: dict[str, object] = {
        "ok": True,
        "source": "npm",
        "package": data.get("name") or package,
        "version": version,
        "license": license_text,
        "description": data.get("description"),
        "homepage": data.get("homepage"),
        "tarball": (data.get("dist") or {}).get("tarball"),
        "checked_at": iso(checked_at),
    }
    if args.store:
        subject = args.subject or package
        payload["subject"] = subject
        payload["stored"] = _store_package(
            cache,
            subject=subject,
            url=f"https://www.npmjs.com/package/{package}",
            title=str(payload["package"]),
            summary=data.get("description"),
            version=version,
            version_date=checked_at.date().isoformat(),  # /latest has no publish time
            license_text=license_text,
            notes="npm registry: /<pkg>/latest",
            checked_at=checked_at,
        )
    emit(payload)
    return 0


def _fetch_pypi(cache: Cache, args: argparse.Namespace, package: str) -> int:
    url = PYPI_API.format(package=quote(package, safe=""))
    with contextlib.redirect_stdout(sys.stderr):
        data = Http.get_json(url)
    info = data.get("info") if isinstance(data, dict) else None
    if not isinstance(info, dict) or not info.get("version"):
        cache.touch_host("pypi.org", ok=False, error="network error")
        raise NetworkError(f"PyPI {package}: could not load version metadata (network or package not found)")
    cache.touch_host("pypi.org", ok=True)

    checked_at = now()
    version = str(info["version"])
    license_text = _clean_license(info.get("license_expression") or info.get("license"))
    # Latest upload time: first valid upload_time_iso_8601 in urls.
    published_at = next((item.get("upload_time_iso_8601") for item in data.get("urls") or [] if isinstance(item, dict) and item.get("upload_time_iso_8601")), None)
    payload: dict[str, object] = {
        "ok": True,
        "source": "pypi",
        "package": info.get("name") or package,
        "version": version,
        "license": license_text,
        "description": info.get("summary"),
        "homepage": info.get("project_url") or info.get("home_page"),
        "published_at": published_at,
        "checked_at": iso(checked_at),
    }
    if args.store:
        subject = args.subject or package
        payload["subject"] = subject
        payload["stored"] = _store_package(
            cache,
            subject=subject,
            url=f"https://pypi.org/project/{package}/",
            title=str(payload["package"]),
            summary=info.get("summary"),
            version=version,
            version_date=str(published_at)[:10] if published_at else checked_at.date().isoformat(),
            license_text=str(license_text) if license_text else None,
            notes="PyPI JSON API: /pypi/<pkg>/json",
            checked_at=checked_at,
        )
    emit(payload)
    return 0

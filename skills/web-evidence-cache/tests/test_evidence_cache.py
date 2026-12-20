"""evidence cache 的单元测试：时间文本、记录解析、存储语义、命令契约。"""

from __future__ import annotations

import contextlib
import gc
import io
import json
import sqlite3
import subprocess
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

import pytest

import evidence_cache as wc
from evidence_cache import store as wc_store

RECORD = """---
subject: aria2c
url: https://aria2.github.io/#features
page_kind: homepage
source_kind: official
fetched_at: 2026-11-18T07:00:00Z
title: aria2
summary: 官方站。
facts:
  - key: version
    value: 1.37.0
    date: 2023-11-15
  - key: stars
    value: "43545"
    date: 2026-11-18
---

正文一段。
"""


class TimeTextTest(unittest.TestCase):
    """时间始终按 +08:00 理解，但落库文本不带偏移。"""

    def test_naive_text_is_read_as_cn_time(self):
        self.assertEqual(wc.parse_moment("2026-11-18T15:00:00").isoformat(), "2026-11-18T15:00:00+08:00")

    def test_offset_is_converted_to_cn_clock(self):
        self.assertEqual(wc.iso("2026-11-18T07:00:00Z"), "2026-11-18T15:00:00")
        self.assertEqual(wc.iso("2026-11-18 01:00:00+00:00"), "2026-11-18T09:00:00")
        self.assertEqual(wc.iso(datetime(2026, 11, 18, 7, 0, tzinfo=UTC)), "2026-11-18T15:00:00")

    def test_date_only_stays_a_date(self):
        self.assertEqual(wc.iso("2023-11-15"), "2023-11-15")
        self.assertEqual(wc.iso("2026-11-18T15:00:00"), "2026-11-18T15:00:00")


class RecordTest(unittest.TestCase):
    """frontmatter 是 agent 写的，错在哪要指到索引与字段。"""

    def test_parse_record(self):
        parsed = wc.parse_record(RECORD)
        self.assertEqual(parsed.record["host"], "aria2.github.io")  # www 前缀去掉，fragment 去掉
        self.assertEqual(parsed.record["url"], "https://aria2.github.io/")
        self.assertEqual(parsed.record["fetched_at"].isoformat(), "2026-11-18T15:00:00+08:00")
        self.assertEqual([fact.key for fact in parsed.facts or []], ["version", "stars"])
        self.assertEqual(parsed.warnings, [])

    def test_unknown_field_warns_but_imports(self):
        text = RECORD.replace("title: aria2\n", "title: aria2\nstars: 1\n")
        parsed = wc.parse_record(text)
        self.assertIn("ignored unknown field: stars", parsed.warnings)

    def test_facts_absent_keeps_existing(self):
        parsed = wc.parse_record("---\nsubject: x\nurl: https://x.example/\n---\n")
        self.assertIsNone(parsed.facts)

    def test_bare_string_fact_is_rejected(self):
        text = RECORD.replace("  - key: version\n    value: 1.37.0\n    date: 2023-11-15\n", "  - 1.37.0\n")
        with self.assertRaises(wc.RecordError) as caught:
            wc.parse_record(text)
        self.assertIn("facts[0]", str(caught.exception))

    def test_fact_needs_key_value_and_date(self):
        for body, expect in (
            ("  - value: 1.0\n    date: 2026-11-18\n", "missing key"),
            ("  - key: version\n    date: 2026-11-18\n", "missing value"),
            ("  - key: version\n    value: 1.0\n", "missing date"),
            ("  - key: Version\n    value: 1.0\n    date: 2026-11-18\n", "key must start with a letter or digit"),
            ("  - key: stars\n    value: 1\n    date: 2026-11-18\n  - key: stars\n    value: 2\n    date: 2026-11-18\n", "duplicate key"),
        ):
            text = "---\nsubject: x\nurl: https://x.example/\nfacts:\n" + body + "---\n"
            with self.subTest(expect=expect), self.assertRaises(wc.RecordError) as caught:
                wc.parse_record(text)
            self.assertIn(expect, str(caught.exception))

    def test_fact_key_may_start_with_digit(self):
        """7z、360、123 网盘这类本身以数字开头的术语允许直接作 key。"""
        text = RECORD.replace("  - key: version\n    value: 1.37.0\n    date: 2023-11-15\n", "  - key: 7z\n    value: 26.06\n    date: 2026-11-20\n")
        parsed = wc.parse_record(text)
        self.assertEqual(parsed.facts[0].key, "7z")

    def test_bad_page_kind(self):
        with self.assertRaises(wc.RecordError):
            wc.parse_record("---\nsubject: x\nurl: https://x.example/\npage_kind: blog\n---\n")

    def test_render_round_trip(self):
        parsed = wc.parse_record(RECORD)
        row = {**parsed.record, "id": 1}
        facts = [{"key": f.key, "value": f.value, "date": f.date} for f in parsed.facts or []]
        again = wc.parse_record(wc.render_record(row, facts))
        self.assertEqual(again.record, parsed.record)
        self.assertEqual(again.facts, parsed.facts)


class StorageTest(unittest.TestCase):
    """Cache 的语义：按 url 合并、facts 整页替换、级联删除、selector 按 tag 覆盖。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = wc.Cache(Path(self.tmp.name) / "t.sqlite")
        self.addCleanup(self.cache.conn.close)  # Windows 上不关连接就删不掉临时目录
        self.cache.ensure_schema()

    def test_merge_keeps_fields_and_replaces_facts(self):
        first = wc.parse_record(RECORD)
        self.assertEqual(self.cache.upsert_page(first.record, first.facts), "inserted")

        second = wc.parse_record('---\nsubject: aria2c\nurl: https://aria2.github.io/\nfacts:\n  - key: stars\n    value: "43600"\n    date: 2026-11-19\n---\n')
        self.assertEqual(self.cache.upsert_page(second.record, second.facts), "updated")

        row = self.cache.page_by_url("https://aria2.github.io/")
        assert row is not None
        self.assertEqual(row["title"], "aria2")  # 没写的字段保留
        self.assertGreater(str(row["fetched_at"]), "2026-11-18T15:00:00")  # fetched_at 前移
        facts = self.cache.facts_map([int(row["id"])])[int(row["id"])]
        self.assertEqual([(f["key"], f["value"]) for f in facts], [("stars", "43600")])

    def test_facts_absent_keeps_existing(self):
        first = wc.parse_record(RECORD)
        self.cache.upsert_page(first.record, first.facts)
        second = wc.parse_record("---\nsubject: aria2c\nurl: https://aria2.github.io/\ntitle: aria2\n---\n")
        self.cache.upsert_page(second.record, second.facts)
        row = self.cache.page_by_url("https://aria2.github.io/")
        assert row is not None
        self.assertEqual(len(self.cache.facts_map([int(row["id"])])[int(row["id"])]), 2)

    def test_delete_cascades_facts(self):
        parsed = wc.parse_record(RECORD)
        self.cache.upsert_page(parsed.record, parsed.facts)
        with self.cache.conn:
            self.cache.conn.execute("DELETE FROM pages")
        self.assertEqual(self.cache.select("SELECT * FROM facts"), [])

    def test_selectors_upsert_per_tag(self):
        self.cache.touch_host("github.com", ok=False, selectors=[wc.Selector("version", "json", ".tag_name")])
        self.cache.touch_host("github.com", ok=False, selectors=[wc.Selector("stars", "json", ".stargazers_count")])
        self.cache.touch_host("github.com", ok=False, selectors=[wc.Selector("version", "css", "span.tag")])
        selectors = self.cache.host_selectors(["github.com"])["github.com"]
        self.assertEqual([(s["tag"], s["type"], s["value"]) for s in selectors], [("stars", "json", ".stargazers_count"), ("version", "css", "span.tag")])

    def test_host_counters_and_blocked(self):
        for _ in range(3):
            row = self.cache.touch_host("gnu.org", ok=False, error="timeout")
        state = wc.host_state(row, [], threshold=3, days=7)
        self.assertEqual(state["fail_streak"], 3)
        self.assertTrue(state["blocked"])
        self.cache.touch_host("gnu.org", ok=True)
        row = self.cache.select_one("SELECT * FROM hosts WHERE host = 'gnu.org'")
        assert row is not None
        self.assertEqual(wc.host_state(row, [], threshold=3, days=7)["fail_streak"], 0)


class CommandTest(unittest.TestCase):
    """命令的对外契约：stdout 只有 JSON，退出码 0 / 1 / 2。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(gc.collect)  # 先回收 main() 里用完的连接，Windows 才能删文件
        self.db = Path(self.tmp.name) / "cli.sqlite"
        self.inbox = Path(self.tmp.name) / "inbox"
        self.inbox.mkdir()

    def run_main(self, *argv: str) -> tuple[int, str]:
        buffer, noise = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(noise):
            code = wc.main(["--db", str(self.db), *argv])
        return code, buffer.getvalue()

    def seed(self) -> None:
        (self.inbox / "aria2.md").write_text(RECORD, encoding="utf-8")
        code, out = self.run_main("import", str(self.inbox))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["inserted"], 1)

    def test_import_query_page_and_search(self):
        self.seed()
        code, out = self.run_main("query", "--view", "page", "--url", "https://aria2.github.io/")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["view"], "page")
        page = payload["page"]
        self.assertEqual(page["fetched_at"], "2026-11-18T15:00:00")
        self.assertEqual(page["facts"][0]["key"], "stars")

        code, out = self.run_main("query", "--view", "pages", "--search", "43545")
        self.assertEqual((code, json.loads(out)["count"]), (0, 1))

        # 列表视图默认不含正文；单页视图包含正文
        code, out = self.run_main("query", "--view", "pages")
        self.assertEqual(code, 0)
        self.assertNotIn("content", json.loads(out)["pages"][0])
        assert "正文一段" in page["content"]

    def test_query_summary_stats_and_hosts_views(self):
        self.seed()
        code, out = self.run_main("query", "--view", "summary")
        payload = json.loads(out)
        self.assertEqual((code, payload["view"], payload["subjects"][0]["subject"]), (0, "summary", "aria2c"))

        code, out = self.run_main("query", "--view", "stats")
        payload = json.loads(out)
        self.assertEqual((code, payload["total"], payload["by_source"].get("official")), (0, 1, 1))

        code, out = self.run_main("query", "--view", "hosts", "--host", "aria2.github.io")
        payload = json.loads(out)
        self.assertEqual((code, payload["hosts"][0]["host"], payload["hosts"][0]["oks"]), (0, "aria2.github.io", 1))

    def test_query_pages_stale_view(self):
        self.seed()
        code, out = self.run_main("query", "--view", "pages", "--stale-days", "0")
        payload = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(payload["stale_days"], 0)
        self.assertIn("cutoff", payload)
        self.assertEqual(payload["count"], 1)

    def test_export_then_import_round_trip(self):
        self.seed()
        review = Path(self.tmp.name) / "review"
        code, out = self.run_main("export", "--output", str(review))
        self.assertEqual((code, json.loads(out)["exported"]), (0, 1))

        other = Path(self.tmp.name) / "other.sqlite"
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            wc.main(["--db", str(other), "import", str(review)])
        first, second = sqlite3.connect(self.db), sqlite3.connect(other)
        self.addCleanup(first.close)
        self.addCleanup(second.close)
        for table, columns in (("pages", "url, fetched_at, published_at"), ("facts", "key, value, date")):
            self.assertEqual(sorted(first.execute(f"SELECT {columns} FROM {table}")), sorted(second.execute(f"SELECT {columns} FROM {table}")))

    def test_selector_attempt_reports_triples(self):
        code, out = self.run_main("attempt", "--host", "github.com", "--no-count", "--selector", "stars=json: .x")
        self.assertEqual(code, 0)
        host = json.loads(out)
        self.assertEqual(host["selectors"], [{"tag": "stars", "type": "json", "value": ".x"}])

    def test_record_failure_exits_1(self):
        (self.inbox / "bad.md").write_text("---\nsubject: x\n---\n", encoding="utf-8")
        code, out = self.run_main("import", str(self.inbox))
        payload = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(payload["failed"], 1)
        self.assertIn("required", payload["results"][0]["error"])

    def test_argparse_errors_exit_2(self):
        noise = io.StringIO()
        with self.assertRaises(SystemExit) as caught, contextlib.redirect_stderr(noise):
            wc.main(["--db", str(self.db), "query"])
        self.assertEqual(caught.exception.code, 2)
        error = json.loads(noise.getvalue())
        self.assertEqual(error["error"]["code"], "bad_args")

    def test_command_usage_errors_exit_2(self):
        self.seed()
        for argv in (
            ("delete", "--subject", "aria2c"),  # 缺 --yes
            ("attempt", "--host", "x", "--no-count", "--selector", "version=.tag"),  # 缺 type
            ("fetch", "--source", "github", "--target", "aria2"),  # 缺 owner/
            ("query", "--view", "page"),  # 缺 --url / --id
        ):
            with self.subTest(argv=argv):
                buffer, noise = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(noise):
                    code = wc.main(["--db", str(self.db), *argv])
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(noise.getvalue())["error"]["code"], "invalid_args")

    def test_missing_record_exits_1(self):
        buffer, noise = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(noise):
            code = wc.main(["--db", str(self.db), "query", "--view", "page", "--url", "https://nope.example/"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(noise.getvalue())["error"]["kind"], "not_found")


if __name__ == "__main__":
    unittest.main()


def test_ensure_schema_rebuilds_on_mismatch(tmp_path: Path) -> None:
    path = tmp_path / "cache.sqlite"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE pages (id INTEGER)")
    connection.commit()
    connection.close()

    cache = wc.Cache(path)
    try:
        cache.ensure_schema()
        columns = {row[1] for row in cache.conn.execute("PRAGMA table_info(pages)")}
        assert {"id", "subject", "url", "fetched_at"} <= columns
    finally:
        cache.conn.close()


def test_project_root_prefers_git_then_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(wc_store.shutil, "which", lambda _name: "git")
    repo = tmp_path / "repo"
    monkeypatch.setattr(wc_store.subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(args[0], 0, stdout=f"{repo}\n", stderr=""))
    assert wc_store._project_root() == repo

    monkeypatch.setattr(wc_store.subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(args[0], 128, stdout="", stderr="fatal: not a git repository"))
    assert wc_store._project_root() == tmp_path

    monkeypatch.setattr(wc_store.shutil, "which", lambda _name: None)
    assert wc_store._project_root() == tmp_path


def test_project_internal_dir_is_configurable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wc_store, "_project_root", lambda: tmp_path)
    monkeypatch.delenv("EVIDENCE_CACHE_DB", raising=False)
    monkeypatch.delenv("PROJECT_INTERNAL_DIR", raising=False)

    # 默认内部目录是 .cache；即使项目里有 cache/ 也不做名称猜测
    (tmp_path / "cache").mkdir()
    assert wc.internal_dir() == tmp_path / ".cache"
    assert wc.default_db_path() == tmp_path / ".cache" / "evidence" / "evidence.sqlite"
    assert wc.build_parser().parse_args(["init"]).db == tmp_path / ".cache" / "evidence" / "evidence.sqlite"

    # 相对路径按项目根解析
    monkeypatch.setenv("PROJECT_INTERNAL_DIR", "cache")
    assert wc.internal_dir() == tmp_path / "cache"
    assert wc.default_db_path() == tmp_path / "cache" / "evidence" / "evidence.sqlite"

    # 绝对路径原样使用
    monkeypatch.setenv("PROJECT_INTERNAL_DIR", str(tmp_path / "var" / "state"))
    assert wc.default_db_path() == tmp_path / "var" / "state" / "evidence" / "evidence.sqlite"

    # EVIDENCE_CACHE_DB 再覆盖到具体文件
    monkeypatch.setenv("EVIDENCE_CACHE_DB", str(tmp_path / "override.sqlite"))
    assert wc.default_db_path() == tmp_path / "override.sqlite"


def test_archive_defaults_beside_evidence_db_in_internal_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wc_store, "_project_root", lambda: tmp_path)
    monkeypatch.delenv("EVIDENCE_CACHE_DB", raising=False)
    monkeypatch.setenv("PROJECT_INTERNAL_DIR", "cache")
    inbox = tmp_path / "cache" / "evidence" / "inbox"
    inbox.mkdir(parents=True)
    (inbox / "demo.md").write_text(RECORD, encoding="utf-8")

    assert wc.main(["import", str(inbox), "--archive"]) == 0
    assert (tmp_path / "cache" / "evidence" / "evidence.sqlite").exists()
    assert (tmp_path / "cache" / "evidence" / "imported" / "demo.md").exists()
    assert not (inbox / "imported").exists()
    gc.collect()


def test_archive_directory_is_a_sibling(tmp_path: Path) -> None:
    """--archive must not create inbox/imported; it uses <db dir>/imported."""
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "demo.md").write_text(RECORD, encoding="utf-8")
    db = tmp_path / "cache.sqlite"
    assert wc.main(["--db", str(db), "import", str(inbox), "--archive"]) == 0
    assert (tmp_path / "imported" / "demo.md").exists()
    assert not (inbox / "imported").exists()


def test_github_falls_back_to_mirrors_then_proxy(monkeypatch) -> None:
    """Direct API, mirrors (without token), then Clash proxy; browser is last."""
    calls: list[tuple[str, dict[str, str], str | None]] = []

    def fake(urls, **kwargs):
        calls.append((urls, kwargs.get("headers") or {}, kwargs.get("proxy")))

    monkeypatch.setenv("GITHUB_API_TOKEN", "secret")
    monkeypatch.setattr(wc.Http, "get_json", staticmethod(fake))
    monkeypatch.setattr(wc.Browser, "ensure", staticmethod(lambda **kwargs: None))
    assert wc.GitHub.repo_info("owner/repo") is None
    api = "https://api.github.com/repos/owner/repo"
    assert calls[0][0] == api
    assert calls[0][1]["Authorization"] == "Bearer secret"
    mirrors = calls[1 : 1 + len(wc.GitHub.MIRRORS)]
    assert [call[0] for call in mirrors] == [f"{mirror}{api}" for mirror in wc.GitHub.MIRRORS]
    assert all("Authorization" not in call[1] for call in mirrors)
    assert calls[-1][0] == api and calls[-1][2] == wc.GitHub.PROXY
    assert calls[-1][1]["Authorization"] == "Bearer secret"


def test_browser_install_requires_approval(monkeypatch) -> None:
    """The CLI must never read stdin; it returns a machine-readable next step instead."""
    monkeypatch.setattr(wc.Browser, "runner", staticmethod(lambda: "uvx"))
    monkeypatch.delenv("EVIDENCE_INSTALL_BROWSER", raising=False)
    with pytest.raises(wc.BrowserInstallRequired) as caught:
        wc.Browser.ensure()
    assert caught.value.kind == "browser_install_required"
    assert "install-browser" in str(caught.value)

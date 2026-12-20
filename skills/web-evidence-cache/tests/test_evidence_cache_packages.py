"""evidence cache 的 npm / PyPI 命令测试：全部离线，只验证解析、落库与输出契约。"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

import evidence_cache as wc


def test_clean_license() -> None:
    assert wc._clean_license("MIT") == "MIT"
    assert wc._clean_license({"type": "ISC"}) == "ISC"
    assert wc._clean_license("x" * 100) is None
    assert wc._clean_license(None) is None


def test_npm_command_stores_version_and_license(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_json(urls, timeout=30, headers=None):
        url = urls if isinstance(urls, str) else urls[0]
        assert "registry.npmjs.org" in url or "registry.npmmirror.com" in url
        return {
            "name": "react",
            "version": "19.3.1",
            "license": "MIT",
            "description": "React is a JavaScript library",
            "homepage": "https://react.dev/",
            "dist": {"tarball": "https://registry.npmjs.org/react/-/react-19.3.1.tgz"},
        }

    monkeypatch.setattr(wc.Http, "get_json", fake_json)
    db = tmp_path / "cache.sqlite"
    code = wc.main(["--db", str(db), "fetch", "--source", "npm", "--target", "react", "--store", "--subject", "React"])
    payload = json.loads(capsys.readouterr().out)

    assert code == 0
    assert payload["source"] == "npm"
    assert payload["version"] == "19.3.1"
    assert payload["stored"] == "inserted"

    with sqlite3.connect(db) as conn:
        row = conn.execute("SELECT page_kind, source_kind, title, summary FROM pages WHERE subject = 'React'").fetchone()
        facts = dict(conn.execute("SELECT key, value FROM facts").fetchall())
    assert row == ("store", "official", "react", "React is a JavaScript library")
    assert facts == {"license": "MIT", "version": "19.3.1"}


def test_pypi_command_stores_version_and_release_date(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_json(urls, timeout=30, headers=None):
        url = urls if isinstance(urls, str) else urls[0]
        assert "pypi.org/pypi/requests/json" in url
        return {
            "info": {"name": "requests", "version": "2.34.2", "license_expression": "Apache-2.0", "summary": "Python HTTP for Humans.", "project_url": "https://pypi.org/project/requests/"},
            "urls": [{"upload_time_iso_8601": "2026-05-14T19:25:26.443000Z"}],
        }

    monkeypatch.setattr(wc.Http, "get_json", fake_json)
    db = tmp_path / "cache.sqlite"
    code = wc.main(["--db", str(db), "fetch", "--source", "pypi", "--target", "requests", "--store"])
    payload = json.loads(capsys.readouterr().out)

    assert code == 0
    assert payload["source"] == "pypi"
    assert payload["version"] == "2.34.2"
    assert payload["published_at"] == "2026-05-14T19:25:26.443000Z"

    with sqlite3.connect(db) as conn:
        facts = dict(conn.execute("SELECT key, value FROM facts").fetchall())
    assert facts == {"license": "Apache-2.0", "version": "2.34.2"}

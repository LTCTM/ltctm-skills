"""init_project 两种模式的目录结构、模板渲染与冲突保护测试。"""

from __future__ import annotations

import json
from pathlib import Path

import init_project
import pytest
import yaml


def test_mode_docs_creates_vault_at_root(tmp_path: Path) -> None:
    target = tmp_path / "my-wiki"
    assert init_project.main([str(target), "--mode", "docs", "--title", "我的文档", "--repo-url", "https://example.com/repo"]) == 0

    for relative in (
        "README.md",
        "AGENTS.md",
        "TOLARIA.md",
        "docs/getting-started/index.md",
        "attachments/.gitkeep",
        "diagrams/.gitkeep",
        ".scripts/wiki_build.py",
        ".scripts/wiki_builders.py",
        ".scripts/build_diagrams.py",
        ".scripts/deploy_hugo.py",
        ".scripts/pyproject.toml",
        ".init_hugo_env/install_hugo.py",
        ".web/hugo.yaml",
        ".web/.gitignore",
        ".web/layouts/docs/single.html",
        ".web/assets/css/custom.css",
        "justfile",
        ".gitignore",
        "deploy.config.example.toml",
        "my-wiki.code-workspace",
    ):
        assert (target / relative).is_file(), relative

    assert not (target / "docs-vault").exists()
    assert not (target / "app").exists()
    assert not (target / "types").exists()
    assert not (target / "views").exists()
    assert not (target / ".web" / "assets" / "icons").exists()

    config = yaml.safe_load((target / ".web" / "hugo.yaml").read_text(encoding="utf-8"))
    assert config["title"] == "我的文档"
    assert config["menu"]["main"][1]["url"] == "https://example.com/repo"

    home = (target / "README.md").read_text(encoding="utf-8")
    assert "# 我的文档" in home
    assert f"date: {init_project.date.today().isoformat()}" in home
    assert 'remote_name = "my-wiki"' in (target / "deploy.config.example.toml").read_text(encoding="utf-8")


def test_mode_code_creates_app_and_docs_vault(tmp_path: Path) -> None:
    target = tmp_path / "my-tool"
    assert init_project.main([str(target), "--mode", "code"]) == 0

    for relative in (
        "app/.gitkeep",
        "README.md",
        "AGENTS.md",
        "docs-vault/README.md",
        "docs-vault/AGENTS.md",
        "docs-vault/TOLARIA.md",
        "docs-vault/docs/getting-started/index.md",
        "docs-vault/attachments/.gitkeep",
        ".web/hugo.yaml",
        ".scripts/wiki_build.py",
        ".init_hugo_env/install_hugo.py",
        "justfile",
        "my-tool.code-workspace",
    ):
        assert (target / relative).is_file(), relative

    assert not (target / "TOLARIA.md").exists()
    assert not (target / "docs").exists()
    assert not (target / "docs-vault" / "types").exists()
    assert not (target / "docs-vault" / "views").exists()

    workspace = json.loads((target / "my-tool.code-workspace").read_text(encoding="utf-8"))
    assert [folder["path"] for folder in workspace["folders"]] == [".", "app", "docs-vault", ".web"]
    justfile = (target / "justfile").read_text(encoding="utf-8")
    assert "pre-docs: app-dist" in justfile
    assert ".web/bin:" in justfile

    config = yaml.safe_load((target / ".web" / "hugo.yaml").read_text(encoding="utf-8"))
    assert [item["name"] for item in config["menu"]["main"]] == ["搜索"]


def test_templates_leave_hugo_braces_and_no_unrendered_tokens(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    assert init_project.main([str(target), "--mode", "code", "--title", "Demo"]) == 0

    single = (target / ".web/layouts/docs/single.html").read_text(encoding="utf-8")
    assert '{{ partial "custom/note-type-icon.html" . }}' in single
    assert "{{ .Content }}" in single

    text_suffixes = {".md", ".yaml", ".toml", ".code-workspace", ".py"}
    leftovers = [
        str(path.relative_to(target))
        for path in target.rglob("*")
        if path.is_file() and (path.suffix in text_suffixes or path.name in {"justfile", ".gitignore"})
        for token in ("{{PROJECT_", "{{SITE_", "{{DATE}}", "{{REPO_MENU}}", "{{VAULT_LABEL}}")
        if token in path.read_text(encoding="utf-8")
    ]
    assert leftovers == []


def test_existing_files_block_overwrite_unless_forced(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    target = tmp_path / "demo"
    assert init_project.main([str(target), "--mode", "docs"]) == 0
    success = json.loads(capsys.readouterr().out)
    assert success["ok"] is True
    assert success["count"] > 0
    readme = target / "README.md"
    readme.write_text("user edit\n", encoding="utf-8")

    assert init_project.main([str(target), "--mode", "docs"]) == 1
    error = json.loads(capsys.readouterr().err)
    assert error["ok"] is False
    assert error["error"]["kind"] == "conflict"
    assert error["error"]["code"] == "files_exist"
    assert readme.read_text(encoding="utf-8") == "user edit\n"

    assert init_project.main([str(target), "--mode", "docs", "--force"]) == 0
    assert "# demo" in readme.read_text(encoding="utf-8")


def test_slugify_rejects_unmappable_names() -> None:
    assert init_project.slugify("My Cool Tool!") == "my-cool-tool"
    with pytest.raises(ValueError, match="--name"):
        init_project.slugify("纯中文目录")

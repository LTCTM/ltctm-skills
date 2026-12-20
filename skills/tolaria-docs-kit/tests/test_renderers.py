"""渲染器扩展点（Builder 注册表）、lead_quote 渲染器差异与部署参数测试。"""

from __future__ import annotations

from pathlib import Path

import pytest
import wiki_build
import wiki_builders
import yaml


def write_note(root: Path, relative: str, title: str, body: str = "", meta: str = "type: Guide\n_width: wide\n") -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{meta}---\n\n# {title}\n\n{body}\n", encoding="utf-8")
    return path


def test_builder_registry_accepts_custom_renderer(tmp_path: Path) -> None:
    assert "hugo" in wiki_builders.BUILDERS
    assert wiki_build.DEFAULT_TARGET == "hugo"
    assert wiki_build.TARGETS is wiki_builders.BUILDERS

    @wiki_builders.register_builder
    class DummyBuilder(wiki_builders.Builder):
        NAME = "dummy-test"
        DEFAULT_SITE_DIR = Path(".web-dummy")
        CONTENT_SUBDIR = "pages"
        ATTACHMENT_SUBDIR = "assets/attachments"
        INDEX_BASENAME = "home.md"
        DATE_KEY = "updated"

        def route_for(self, key: str) -> str:
            return f"/{self.key_path(key)}.html"

        def metadata(self, note: wiki_builders.Note) -> dict[str, object]:
            data = super().metadata(note)
            data["lead"] = note.lead_quote
            return data

    try:
        assert wiki_build.TARGETS["dummy-test"] is DummyBuilder

        vault = tmp_path / "vault"
        write_note(vault, "README.md", "首页", "> 首页摘要。\n\n- [[docs/guide/index|指南]]\n", meta="type: Guide\ndate: 2026-12-01\n_width: wide\n")
        write_note(vault, "docs/guide/index.md", "指南", "> 指南摘要。\n\n- [[docs/guide/page|页面]]\n")
        write_note(vault, "docs/guide/page.md", "页面", "> 页面摘要。\n\n正文。\n")
        attachment = vault / "attachments" / "pic.png"
        attachment.parent.mkdir(parents=True)
        attachment.write_bytes(b"png")

        builder = DummyBuilder(sidebar_order="links", sidebar_group_order="auto")
        out = builder.output_dir(tmp_path)
        assert wiki_build.build(vault, out, True, builder, repo_root=tmp_path) == 0

        home = out / "home.md"
        assert home.is_file()
        frontmatter = yaml.safe_load(home.read_text(encoding="utf-8").split("---\n", 2)[1])
        assert frontmatter["updated"].isoformat() == "2026-12-01"
        assert frontmatter["lead"] == "首页摘要。"
        assert (out / "guide" / "page.md").is_file()
        assert (tmp_path / ".web-dummy" / "assets" / "attachments" / "pic.png").read_bytes() == b"png"
    finally:
        wiki_builders.BUILDERS.pop("dummy-test", None)


def test_register_builder_rejects_empty_name() -> None:
    class NamelessBuilder(wiki_builders.Builder):
        NAME = ""
        DEFAULT_SITE_DIR = Path(".web-nameless")

    with pytest.raises(ValueError, match="NAME"):
        wiki_builders.register_builder(NamelessBuilder)


def test_lead_quote_and_strip_leading_blockquote(tmp_path: Path) -> None:
    short = write_note(tmp_path, "short.md", "短摘要", "> 第一行\n> 第二行\n\n正文段落。\n")
    note = wiki_builders.parse_note(short, "short", [])
    assert note.lead_quote == "第一行 第二行"
    assert note.description == "第一行 第二行"
    assert "> 第一行" in note.body
    stripped = wiki_builders.strip_leading_blockquote(note.body)
    assert "第一行" not in stripped
    assert stripped.lstrip().startswith("正文段落。")

    long_text = "长" * 300
    long_path = write_note(tmp_path, "long.md", "长摘要", f"> {long_text}\n\n正文。\n")
    long_note = wiki_builders.parse_note(long_path, "long", [])
    assert long_note.lead_quote == long_text
    assert len(long_note.description) == 240
    assert long_note.description.endswith("…")


def test_deploy_parser_supports_renderer_output_dir() -> None:
    import deploy_hugo

    args = deploy_hugo.build_parser().parse_args(["--site-dir", ".web-blume", "--out", ".web-blume/dist"])
    assert args.site_dir == Path(".web-blume")
    assert args.out == Path(".web-blume/dist")

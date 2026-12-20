"""在临时目录中实际运行脚手架产物的 wiki_build、build_diagrams 与单文件 install_hugo。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import init_project
import pytest
import yaml


def run_python(script: Path, *args: str, pythonpath: Path | None = None, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("VIRTUAL_ENV", None)
    if pythonpath is not None:
        env["PYTHONPATH"] = str(pythonpath)
    else:
        env.pop("PYTHONPATH", None)
    return subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True, encoding="utf-8", check=False, env=env, cwd=cwd)


@pytest.mark.parametrize("mode", ["docs", "code"])
def test_generated_wiki_build_and_diagram_check(tmp_path: Path, mode: str) -> None:
    target = tmp_path / f"proj-{mode}"
    assert init_project.main([str(target), "--mode", mode]) == 0
    scripts = target / ".scripts"
    vault = target if mode == "docs" else target / "docs-vault"

    # 加一个带 d2 引用与显式 weight 的页面，验证完整转换链路
    note = vault / "docs" / "getting-started" / "advanced.md"
    note.write_text(
        "---\ntype: Concept\ndate: 2026-12-01\nweight: 5\n---\n\n# 进阶\n\n> 进阶摘要。\n\n![图](attachments/images/demo.svg)\n\n返回 [[docs/getting-started/index|快速上手]]。\n", encoding="utf-8"
    )
    index_path = vault / "docs" / "getting-started" / "index.md"
    index_path.write_text(index_path.read_text(encoding="utf-8") + "\n- [[docs/getting-started/advanced|进阶]]\n", encoding="utf-8")
    svg = vault / "attachments" / "images" / "demo.svg"
    svg.parent.mkdir(parents=True, exist_ok=True)
    svg.write_text('<svg viewBox="0 0 100 50"></svg>\n', encoding="utf-8")

    diagrams = run_python(scripts / "build_diagrams.py", "--repo-root", str(target), "--check")
    assert diagrams.returncode == 0, diagrams.stdout + diagrams.stderr
    assert json.loads(diagrams.stdout)["ok"] is True

    build = run_python(scripts / "wiki_build.py", "--repo-root", str(target), "--strict")
    assert build.returncode == 0, build.stdout + build.stderr
    assert json.loads(build.stdout)["built"] >= 2

    out = target / ".web" / "content"
    assert (out / "_index.md").is_file()
    assert (out / "getting-started" / "_index.md").is_file()
    advanced = out / "getting-started" / "advanced.md"
    text = advanced.read_text(encoding="utf-8")
    assert "[快速上手](/getting-started/)" in text
    assert "![图](/attachments/images/demo.svg)" in text
    frontmatter = yaml.safe_load(text.split("---\n", 2)[1])
    assert frontmatter["weight"] == 5
    guide_frontmatter = yaml.safe_load((out / "getting-started" / "_index.md").read_text(encoding="utf-8").split("---\n", 2)[1])
    assert guide_frontmatter["params"]["noteIcon"] == "compass"
    assert guide_frontmatter["params"]["noteColor"] == "#3b82f6"
    assert (target / ".web" / "static" / "attachments" / "images" / "demo.svg").is_file()

    # 不依赖 d2 二进制：build_diagrams 在存在 .d2 源码但缺 SVG 时给出可读错误
    d2_src = vault / "diagrams" / "sample.d2"
    d2_src.write_text("vars: { d2-config: { layout-engine: elk } }\n# max-width: 420\na -> b\n", encoding="utf-8")
    check = run_python(scripts / "build_diagrams.py", "--repo-root", str(target), "--check")
    assert check.returncode == 1
    assert "missing output" in check.stderr
    error = json.loads(check.stderr)
    assert error["error"]["kind"] == "verify"
    assert error["error"]["code"] == "consistency_errors"


def test_meta_notes_are_not_published(tmp_path: Path) -> None:
    target = tmp_path / "proj-meta"
    assert init_project.main([str(target), "--mode", "docs"]) == 0
    scripts = target / ".scripts"

    # 即使放在发布内容块目录里、且没被 index.md 链接，type: Meta 也不参与发布和 --strict 校验
    hidden = target / "docs" / "getting-started" / "hidden.md"
    hidden.write_text("---\ntype: Meta\n_width: wide\n---\n\n# 内部说明\n\n不发布。\n", encoding="utf-8")
    # meta/ 与 docs/ 平级，其 index.md 与内部笔记都不发布
    internal = target / "meta" / "notes.md"
    internal.parent.mkdir(parents=True, exist_ok=True)
    internal.write_text("---\ntype: Meta\n_width: wide\n---\n\n# 其他内部说明\n", encoding="utf-8")
    assert (target / "meta" / "index.md").is_file()

    build = run_python(scripts / "wiki_build.py", "--repo-root", str(target), "--strict")
    assert build.returncode == 0, build.stdout + build.stderr
    out = target / ".web" / "content"
    assert (out / "_index.md").is_file()
    assert (out / "getting-started" / "_index.md").is_file()
    assert not (out / "getting-started" / "hidden.md").exists()
    assert not (out / "meta").exists()
    assert not (out / "docs").exists()
    assert not (out / "types").exists()


def test_wiki_build_clean_removes_old_site_outputs(tmp_path: Path) -> None:
    target = tmp_path / "proj-clean"
    assert init_project.main([str(target), "--mode", "docs"]) == 0
    scripts = target / ".scripts"
    site = target / ".web"
    config = site / "hugo.yaml"
    original_config = config.read_text(encoding="utf-8")

    build = run_python(scripts / "wiki_build.py", "--repo-root", str(target), "--strict")
    assert build.returncode == 0, build.stdout + build.stderr
    assert json.loads(build.stdout)["clean"] is True

    stale_page = site / "public" / "old.html"
    stale_page.parent.mkdir(parents=True, exist_ok=True)
    stale_page.write_text("old", encoding="utf-8")
    stale_attachment = site / "public" / "attachments" / "old.bin"
    stale_attachment.parent.mkdir(parents=True, exist_ok=True)
    stale_attachment.write_bytes(b"old")
    stale_resource = site / "resources" / "old.txt"
    stale_resource.parent.mkdir(parents=True, exist_ok=True)
    stale_resource.write_text("old", encoding="utf-8")

    # 默认不清 public/resources，旧构建文件会保留
    build = run_python(scripts / "wiki_build.py", "--repo-root", str(target), "--strict", "--no-clean")
    assert build.returncode == 0, build.stdout + build.stderr
    assert json.loads(build.stdout)["clean"] is False
    assert stale_page.exists() and stale_attachment.exists() and stale_resource.exists()

    # 默认（不加 --clean）就会先删除生成的站点产物再重建内容，但保留站点配置
    build = run_python(scripts / "wiki_build.py", "--repo-root", str(target), "--strict")
    assert build.returncode == 0, build.stdout + build.stderr
    assert json.loads(build.stdout)["clean"] is True
    assert not stale_page.exists() and not stale_attachment.exists() and not stale_resource.exists()
    assert not (site / "public").exists() and not (site / "resources").exists()
    assert (site / "content" / "_index.md").is_file()
    assert config.read_text(encoding="utf-8") == original_config


def test_wiki_build_template_defaults_to_hugo() -> None:
    import wiki_build
    import wiki_builders

    assert wiki_build.DEFAULT_TARGET == "hugo"
    assert set(wiki_build.TARGETS) == {"hugo"}
    assert wiki_builders.HugoBuilder.DEFAULT_SITE_DIR == Path(".web")
    assert wiki_builders.HugoBuilder().output_dir(Path("/repo")) == Path("/repo/.web/content")
    assert wiki_builders.HugoBuilder.CLEAN_SUBDIRS == ("public", "resources")


def test_install_hugo_is_py_scaffold_kit_single_file(tmp_path: Path) -> None:
    target = tmp_path / "proj"
    assert init_project.main([str(target), "--mode", "code"]) == 0
    init_dir = target / ".init_hugo_env"
    assert [path.name for path in init_dir.iterdir()] == ["install_hugo.py"]

    script = init_dir / "install_hugo.py"
    source = script.read_text(encoding="utf-8")
    for marker in ("# ===== MACHINE BRANCH =====", "# ===== HUMAN BRANCH =====", "_EMBEDDED_DATA = json.loads(", "LTCTM-softwares", "def ensure_aria2()", ".ltctm-{name}.version"):
        assert marker in source

    # 单独复制到空目录运行：内嵌 JSON 生效，不依赖同目录 sidecar 或 .scripts 环境
    isolated = tmp_path / "isolated" / "install_hugo.py"
    isolated.parent.mkdir()
    isolated.write_bytes(script.read_bytes())

    help_result = run_python(isolated, "--help", cwd=tmp_path)
    assert help_result.returncode == 0
    assert "Hugo extended" in help_result.stdout
    assert "默认行为" in help_result.stdout

    version = run_python(isolated, "--version", cwd=tmp_path)
    assert version.returncode == 0
    assert "install_hugo.py" in version.stdout

    existing_site = tmp_path / "existing-site"
    existing_site.mkdir()
    dry_run = run_python(isolated, str(existing_site), "--dry-run", cwd=tmp_path)
    assert dry_run.returncode == 0, dry_run.stdout + dry_run.stderr
    assert list(existing_site.iterdir()) == [], "--dry-run 不得写入站点目录"

    missing_site = tmp_path / "not-created"
    missing = run_python(isolated, str(missing_site), "--dry-run", cwd=tmp_path)
    assert missing.returncode == 1
    assert not missing_site.exists()


def test_install_hugo_template_matches_scaffold_recipe(tmp_path: Path) -> None:
    import shutil

    import build_installer

    try:
        kit = build_installer.resolve_scaffold_kit()
    except FileNotFoundError:
        pytest.skip("py-scaffold-kit 不在同级目录，跳过配方一致性核对")

    assemble = build_installer._load_module("assemble", kit / "scripts" / "assemble.py")
    work = tmp_path / "install_hugo"
    shutil.copytree(build_installer.RECIPE.parent, work, ignore=shutil.ignore_patterns("install_hugo.py", "__pycache__"))
    generated = assemble.run_recipe(work / "recipe.json")[0]
    template = init_project.TEMPLATES / "init_hugo_env" / "install_hugo.py"
    assert template.read_bytes() == generated.read_bytes(), "install_hugo.py 与配方不一致，请运行 scripts/build_installer.py"

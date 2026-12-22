"""sync_build 的 gitignore 匹配、FreeFileSync 兼容配置生成、zip/pyz 打包、apply 与 SSH 远端同步测试。"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import xml.etree.ElementTree as ET
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import init_project
import pytest
import sync_build
import sync_ffs

REAL_FFS = Path(r"C:\Program Files\FreeFileSync\FreeFileSync.exe")


def run_cli(*args: str) -> tuple[int, dict[str, object], dict[str, object] | None]:
    """Invoke sync_build.main in-process and capture its JSON stdout / stderr payloads."""
    out = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = sync_build.main(list(args))
    out_text = out.getvalue().strip()
    err_text = err.getvalue().strip()
    return code, json.loads(out_text) if out_text else {}, json.loads(err_text) if err_text else None


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)


def init_git_repo(repo: Path) -> None:
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test")


def write_files(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")


def scaffold_archive_project(tmp_path: Path, name: str = "demo-tool") -> Path:
    target = tmp_path / name
    assert init_project.main([str(target), "--mode", "code"]) == 0
    init_git_repo(target)
    git(target, "add", ".")
    git(target, "commit", "-qm", "init")
    write_files(
        target,
        {
            "app/new_module.py": "print('uncommitted but not ignored')\n",
            "app/sensitive_api_config.json": '{"endpoint": "http://localhost:8000"}\n',
            ".env": "SECRET=local\n",
            "output/dist/app.exe": "binary",
            "local_notes.md": "do not ship\n",
            ".syncignore": "local_notes.md\n",
            ".syncprotect": "app/sensitive_api_config.json\n",
            "sync.config.toml": 'exclude = ["examples/tmp/**"]\ncompare = "content"\ndeletion_policy = "permanent"\n',
            "examples/tmp/scratch.py": "x = 1\n",
        },
    )
    return target


def test_gitignore_matcher_and_walker_match_real_git(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    patterns = [
        "*.log",
        "!keep.log",
        "build/",
        "/dist/",
        "docs/*.tmp",
        "**/generated/*.py",
        "sub/**/deep.txt",
        "cache/**",
        "a/**/b",
        "file[0-9].txt",
        "!file5.txt",
        "space\\ .txt",
        "\\#hash.txt",
        "*.html",
        "!/.web/layouts/**/*.html",
        "*.txt",
        "!*_claims.txt",
        "词库/*.dat",
        "!词库/keep.dat",
    ]
    candidates = [
        "a.log",
        "x/y/a.log",
        "keep.log",
        "x/keep.log",
        "build/out.bin",
        "x/build/out.bin",
        "dist/app.js",
        "x/dist/app.js",
        "docs/a.tmp",
        "docs/sub/a.tmp",
        "docs/sub/deep.tmp",
        "generated/x.py",
        "m/n/generated/x.py",
        "sub/deep.txt",
        "sub/x/y/deep.txt",
        "cache/a/b.bin",
        "a/b",
        "a/x/b",
        "a/x/y/b",
        "file1.txt",
        "file5.txt",
        "fileA.txt",
        "space .txt",
        "#hash.txt",
        ".web/layouts/single.html",
        ".web/layouts/docs/single.html",
        "templates/report.html",
        "app/safe_words_claims.txt",
        "notes.txt",
        "词库/base.dat",
        "词库/keep.dat",
        "词库/sub/keep.dat",
    ]
    write_files(repo, {rel: "x\n" for rel in candidates})
    (repo / ".gitignore").write_text("\n".join(patterns) + "\n", encoding="utf-8")
    init_git_repo(repo)

    rules = sync_build.IgnoreRuleSet.from_lines(patterns)

    assert rules.matches("build") is False
    assert rules.matches("build", is_dir=True) is True

    for rel in candidates:
        proc = subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", "--no-index", "--", rel], capture_output=True, check=False)
        assert rules.matches(rel) is (proc.returncode == 0), f"gitignore mismatch for {rel}"

    git_files, using_git = sync_build.collect_candidates(repo, use_git=True)
    walked, using_git_walk = sync_build.collect_candidates(repo, use_git=False)
    assert using_git is True
    assert using_git_walk is False
    assert walked == git_files


def test_walker_honors_nested_gitignore_overrides(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    write_files(
        repo,
        {
            ".gitignore": "*.log\n!root.log\n",
            "root.log": "x",
            "keep.log": "x",
            "sub/.gitignore": "!keep.log\n/only-here.txt\n",
            "sub/keep.log": "x",
            "sub/drop.log": "x",
            "sub/only-here.txt": "x",
            "sub/nested/only-here.txt": "x",
            "sub/nested/.gitignore": "/only-here.txt\n",
            "sub/nested/drop.log": "x",
        },
    )
    walked, _ = sync_build.collect_candidates(repo, use_git=False)
    assert walked == [".gitignore", "root.log", "sub/.gitignore", "sub/keep.log", "sub/nested/.gitignore"]
    init_git_repo(repo)
    git_files, _ = sync_build.collect_candidates(repo, use_git=True)
    assert walked == git_files


def test_parse_ignore_lines_is_pure_gitignore_syntax() -> None:
    exclude = sync_build.parse_ignore_lines("# comment\nlocal.log\n!keep.log\n[abc].txt\n[protect]\n")
    protect = sync_build.parse_ignore_lines("config/*.yaml\n!config/default.yaml\n")
    assert exclude.matches("local.log") is True
    assert exclude.matches("keep.log") is False
    assert exclude.matches("a.txt") is True
    assert exclude.matches("[abc].txt") is False
    assert exclude.matches("[protect]") is False, "section-like lines are not special in pure gitignore syntax"
    assert protect.matches("config/prod.yaml") is True
    assert protect.matches("config/default.yaml") is False
    assert protect.matches("local.log") is False


def test_translate_gitignore_to_freefilesync_filters() -> None:
    assert sync_ffs.translate_gitignore_pattern("*.log") == "*\\*.log"
    assert sync_ffs.translate_gitignore_pattern("build/") == "*\\build\\"
    assert sync_ffs.translate_gitignore_pattern("/dist/") == "\\dist\\"
    assert sync_ffs.translate_gitignore_pattern("docs/*.tmp") == "\\docs\\*.tmp"
    assert sync_ffs.translate_gitignore_pattern("node_modules") == "*\\node_modules"
    assert sync_ffs.translate_gitignore_pattern("/.web/layouts/**/*.html") == "\\.web\\layouts\\*\\*.html"
    assert sync_ffs.translate_gitignore_pattern("/.web/assets/icons/**") == "\\.web\\assets\\icons\\"
    assert sync_ffs.translate_gitignore_pattern("!foo") is None
    assert sync_ffs.translate_gitignore_pattern("*_claims.txt", "sub") == "\\sub\\*_claims.txt"


def test_syncignore_negation_generates_two_pair_exceptions(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    write_files(repo, {".syncignore": "*\n!app/keep.py\n", "app/keep.py": "keep\n", "app/drop.txt": "drop\n", "README.md": "readme\n"})
    info = sync_ffs.collect_ffs_filters(repo, ["*", "!app/keep.py"], [])
    assert info.positive_excludes == ("*\\*",)
    assert info.negated_includes == ("\\app\\keep.py",)
    assert info.hard_excludes == ("sync.ffs_db", "sync.ffs_lock")

    code, payload, error = run_cli("--repo-root", str(repo), "--mode", "archive", "--out", "out.tar.gz")
    assert code == 0, error
    assert "app/keep.py" in payload["files"]
    assert "app/drop.txt" not in payload["files"]
    with tarfile.open(Path(str(payload["archive"])), "r:gz") as tf:
        handle = tf.extractfile("repo.ffs_gui")
        assert handle is not None
        root = ET.fromstring(handle.read().decode("utf-8"))
    pairs = root.findall("./FolderPairs/Pair")
    assert len(pairs) == 2
    assert [item.text for item in pairs[0].findall("./Filter/Exclude/Item")] == ["*\\*"]
    assert [item.text for item in pairs[1].findall("./Filter/Include/Item")] == ["\\app\\keep.py"]
    global_excludes = [item.text for item in root.findall("./Filter/Exclude/Item")]
    assert global_excludes[:2] == ["sync.ffs_db", "sync.ffs_lock"]
    assert "*\\*" not in global_excludes
    assert "\\app\\keep.py" not in global_excludes


def test_syncprotect_negation_emits_warning(tmp_path: Path) -> None:
    repo = tmp_path / "protect-proj"
    write_files(repo, {".syncprotect": "app/secrets.yaml\n!app/secrets.example.yaml\n", "app/secrets.yaml": "secret\n", "app/secrets.example.yaml": "example\n", "README.md": "readme\n"})
    info = sync_ffs.collect_ffs_filters(repo, [], ["app/secrets.yaml", "!app/secrets.example.yaml"])
    assert any("negated protect rule" in item and "!app/secrets.example.yaml" in item for item in info.warnings)
    assert info.hard_excludes == ("sync.ffs_db", "sync.ffs_lock", "\\app\\secrets.yaml")

    code, payload, error = run_cli("--repo-root", str(repo), "--mode", "archive", "--dry-run")
    assert code == 0, error
    assert any("negated protect rule" in item and "!app/secrets.example.yaml" in item for item in payload["warnings"])


def test_sync_config_out_path_and_cli_override(tmp_path: Path) -> None:
    repo = tmp_path / "out-proj"
    write_files(repo, {".gitignore": "*.zip\n*.tar.gz\n", "README.md": "readme\n", "sync.config.toml": 'out = "dist/release.zip"\n'})
    code, payload, error = run_cli("--repo-root", str(repo), "--mode", "archive")
    assert code == 0, error
    configured = (repo / "dist" / "release.zip").resolve()
    assert Path(str(payload["archive"])) == configured
    assert payload["format"] == "zip"
    assert configured.is_file()

    code, override, error = run_cli("--repo-root", str(repo), "--mode", "archive", "--out", "manual/override.tar.gz")
    assert code == 0, error
    overridden = (repo / "manual" / "override.tar.gz").resolve()
    assert Path(str(override["archive"])) == overridden
    assert override["format"] == "tar.gz"
    assert overridden.is_file()


def test_build_ffs_xml_variants_and_two_pair_exceptions() -> None:
    common = {
        "project": "demo",
        "positive_excludes": ["*\\*.txt", "*\\*.html"],
        "negated_includes": ["*\\*_claims.txt"],
        "hard_excludes": ["\\app\\sensitive_api_config.json", "sync.ffs_db"],
        "post_sync_command": "uv run --project .scripts just build",
    }
    mirror_xml = sync_ffs.build_ffs_xml(xml_type="BATCH", sync_variant="mirror", **common)
    root = ET.fromstring(mirror_xml)
    assert root.tag == "FreeFileSync"
    assert root.attrib == {"XmlType": "BATCH", "XmlFormat": "23"}
    diffs = root.find("./Synchronize/Differences")
    assert diffs is not None
    assert diffs.attrib == {"LeftOnly": "right", "LeftNewer": "right", "RightNewer": "right", "RightOnly": "right"}
    assert root.findtext("./Compare/Variant") == "Content"
    assert root.find("./Filter/SizeMax").attrib["Unit"] == "None"
    assert root.findtext("./GridViewType") == "Action"
    assert root.find("./Batch/ProgressDialog").attrib == {"Minimized": "true", "AutoClose": "true"}
    assert root.findtext("./Batch/ErrorDialog") == "Cancel"
    assert root.findtext("./PostSyncCommand") == "uv run --project .scripts just build"
    pairs = root.findall("./FolderPairs/Pair")
    assert len(pairs) == 2
    assert pairs[0].findtext("Left") == "%SYNC_LEFT%"
    pair1_excludes = [item.text for item in pairs[0].findall("./Filter/Exclude/Item")]
    assert pair1_excludes == ["*\\*.txt", "*\\*.html"]
    pair2_includes = [item.text for item in pairs[1].findall("./Filter/Include/Item")]
    assert pair2_includes == ["*\\*_claims.txt"]
    global_excludes = [item.text for item in root.findall("./Filter/Exclude/Item")]
    assert "\\app\\sensitive_api_config.json" in global_excludes
    assert "sync.ffs_db" in global_excludes

    update_root = ET.fromstring(sync_ffs.build_ffs_xml(xml_type="GUI", sync_variant="update", **{**common, "negated_includes": []}))
    update_diffs = update_root.find("./Synchronize/Differences")
    assert update_diffs is not None
    assert update_diffs.attrib == {"LeftOnly": "right", "LeftNewer": "right", "RightNewer": "none", "RightOnly": "none"}
    assert len(update_root.findall("./FolderPairs/Pair")) == 1
    assert update_root.find("./Batch") is None

    two_way_root = ET.fromstring(sync_ffs.build_ffs_xml(xml_type="BATCH", sync_variant="two-way", **{**common, "negated_includes": []}))
    changes = two_way_root.find("./Synchronize/Changes")
    assert changes is not None
    assert changes.find("Left").attrib == {"Create": "right", "Update": "right", "Delete": "right"}
    assert changes.find("Right").attrib == {"Create": "left", "Update": "left", "Delete": "left"}


def test_default_project_name_detects_root_or_app_uv_project(tmp_path: Path) -> None:
    repo = tmp_path / "repo-name"
    write_files(repo, {"README.md": "x\n", "app/pyproject.toml": '[project]\nname = "app-tool"\n'})
    assert sync_build.default_project_name(repo) == "app-tool"
    code, payload, error = run_cli("--repo-root", str(repo), "--mode", "archive", "--dry-run")
    assert code == 0, error
    assert payload["project"] == "app-tool"
    assert payload["ffs"]["ffs_gui"] == "app-tool.ffs_gui"
    assert payload["archive"] == str(repo / "app-tool-sync.tar.gz")

    # 根 pyproject.toml 优先；根解析失败或缺少 project.name 时继续探测 app/pyproject.toml
    write_files(repo, {"pyproject.toml": '[project]\nname = "root-tool"\n'})
    assert sync_build.default_project_name(repo) == "root-tool"
    write_files(repo, {"pyproject.toml": "[broken"})
    assert sync_build.default_project_name(repo) == "app-tool"
    write_files(repo, {"pyproject.toml": '[project]\nversion = "1.0"\n'})
    assert sync_build.default_project_name(repo) == "app-tool"

    write_files(repo, {"pyproject.toml": "[tool.other]\nvalue = 1\n", "app/pyproject.toml": "[broken"})
    assert sync_build.default_project_name(repo) == "repo-name"


def test_archive_mode_creates_freefilesync_bundle(tmp_path: Path) -> None:
    target = scaffold_archive_project(tmp_path)
    code, payload, error = run_cli("--repo-root", str(target), "--mode", "archive")
    assert code == 0, error
    assert payload["ok"] is True
    assert payload["using_git"] is True
    assert payload["project"] == "demo-tool"
    assert payload["sync_variant"] == "update"
    assert payload["compare"] == "content"
    files = payload["files"]
    assert "app/new_module.py" in files
    assert ".syncignore" in files
    assert ".syncprotect" in files
    assert "app/sensitive_api_config.json" not in files
    assert "local_notes.md" not in files
    assert "examples/tmp/scratch.py" not in files
    assert all(not item.startswith((".env", "output/", ".git/", ".venv/")) for item in files)
    assert payload["protected"] == ["app/sensitive_api_config.json"]
    assert payload["skipped_protected"] == ["app/sensitive_api_config.json"]
    assert set(payload["excluded"]) == {"local_notes.md", "examples/tmp/scratch.py"}

    archive = Path(str(payload["archive"]))
    assert archive.name == "demo-tool-sync.tar.gz"
    assert payload["format"] == "tar.gz"
    with tarfile.open(archive, "r:gz") as tf:
        names = set(tf.getnames())
        for required in (
            "files/app/new_module.py",
            "files/README.md",
            "demo-tool.ffs_gui",
            "demo-tool.ffs_batch",
            "apply-sync.cmd",
            "apply-sync.sh",
            "sync_build.pyz",
            "SYNC-README.md",
            ".sync-payload.json",
        ):
            assert required in names, required
        assert "files/app/sensitive_api_config.json" not in names
        assert "files/local_notes.md" not in names
        assert not any(name.startswith(("files/output/", "files/.venv/", "files/.git/")) for name in names)

        def read_member(name: str) -> str:
            handle = tf.extractfile(name)
            assert handle is not None, name
            return handle.read().decode("utf-8")

        doc = json.loads(read_member(".sync-payload.json"))
        assert doc["sync_variant"] == "update"
        assert doc["protected"] == ["app/sensitive_api_config.json"]
        assert doc["rules"]["gitignore"]
        assert doc["ffs"]["positive_excludes"]
        gui_root = ET.fromstring(read_member("demo-tool.ffs_gui"))
        batch_root = ET.fromstring(read_member("demo-tool.ffs_batch"))
        assert gui_root.attrib["XmlType"] == "GUI"
        assert batch_root.attrib["XmlType"] == "BATCH"
        assert batch_root.find("./Batch/ErrorDialog").text == "Cancel"

    # --mirror 生成镜像方向，--include-protected 允许把受保护配置放进首次安装包；.zip 后缀仍生成 zip
    code, payload_mirror, _ = run_cli("--repo-root", str(target), "--mode", "archive", "--mirror", "--include-protected", "--out", "mirror.zip")
    assert code == 0
    assert payload_mirror["sync_variant"] == "mirror"
    assert payload_mirror["format"] == "zip"
    assert payload_mirror["skipped_protected"] == []
    with zipfile.ZipFile(target / "mirror.zip") as zf:
        assert "files/app/sensitive_api_config.json" in zf.namelist()
        mirror_root = ET.fromstring(zf.read("demo-tool.ffs_batch").decode("utf-8"))
        assert mirror_root.find("./Synchronize/Differences").attrib["RightOnly"] == "right"

    # --format 显式覆盖后缀推断
    code, payload_forced, _ = run_cli("--repo-root", str(target), "--mode", "archive", "--format", "zip", "--out", "forced.tar.gz")
    assert code == 0
    assert payload_forced["format"] == "zip"
    assert zipfile.is_zipfile(target / "forced.tar.gz")


def test_built_pyz_runs_standalone_and_self_extracts(tmp_path: Path) -> None:
    pyz = tmp_path / "sync_build.pyz"
    pyz.write_bytes(sync_build.build_pyz_bytes())
    assert zipfile.is_zipfile(pyz)
    with zipfile.ZipFile(pyz) as zf:
        names = set(zf.namelist())
        assert "__main__.py" in names
        assert "assets/apply-sync.cmd.template" in names
        assert "assets/SYNC-README.md.template" in names
        assert "pathspec/__init__.py" in names
        assert not any("__pycache__" in name for name in names)
        assert "lxml" not in zf.read("__main__.py").decode("utf-8")

    help_proc = subprocess.run([sys.executable, str(pyz), "--help"], capture_output=True, text=True, encoding="utf-8", check=False)
    assert help_proc.returncode == 0
    assert "apply-bundle" in help_proc.stdout

    resources_dir = tmp_path / "resources"
    proc = subprocess.run([sys.executable, str(pyz), "--mode", "extract-resources", "--out", str(resources_dir)], capture_output=True, text=True, encoding="utf-8", check=False)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["ok"] is True
    for name in ("apply-sync.cmd.template", "apply-sync.sh.template", "SYNC-README.md.template"):
        assert (resources_dir / name).is_file(), name

    # write-ffs 在本地 sync_build.py（lxml）中提供，pyz 自包含（内嵌 pathspec，不依赖 lxml）
    ffs_dir = tmp_path / "write-ffs"
    code, payload, error = run_cli("--mode", "write-ffs", "--out", str(ffs_dir), "--mirror")
    assert code == 0, error
    assert payload["ok"] is True
    assert (ffs_dir / "write-ffs.ffs_gui").is_file()
    assert (ffs_dir / "write-ffs.ffs_batch").is_file()
    assert (ffs_dir / "apply-sync.cmd").is_file()
    assert (ffs_dir / "apply-sync.sh").is_file()
    root = ET.fromstring((ffs_dir / "write-ffs.ffs_batch").read_text(encoding="utf-8"))
    assert root.find("./Synchronize/Differences").attrib["LeftOnly"] == "right"
    assert root.findtext("./FolderPairs/Pair/Left") == "%SYNC_LEFT%"

    target_dir = tmp_path / "literal-target"
    (ffs_dir / "files").mkdir()
    (ffs_dir / "files" / "a.py").write_text("x", encoding="utf-8")
    (ffs_dir / ".sync-payload.json").write_text(json.dumps({"project": "demo", "ffs": {}, "rules": {}, "protected": []}), encoding="utf-8")
    code, _, error = run_cli("--mode", "write-ffs", "--out", str(ffs_dir), "--target", str(target_dir), "--mirror")
    assert code == 0, error
    literal_root = ET.fromstring((ffs_dir / "demo.ffs_batch").read_text(encoding="utf-8"))
    assert literal_root.findtext("./FolderPairs/Pair/Left") == str((ffs_dir / "files").resolve())
    assert literal_root.findtext("./FolderPairs/Pair/Right") == str(target_dir.resolve())


def test_apply_mode_applies_archive_with_protection_and_mirror(tmp_path: Path) -> None:
    source = scaffold_archive_project(tmp_path, "src-tool")
    code, payload, error = run_cli("--repo-root", str(source), "--mode", "archive", "--mirror")
    assert code == 0, error
    archive = Path(str(payload["archive"]))
    assert archive.name == "src-tool-sync.tar.gz"

    dest = tmp_path / "target-proj"
    write_files(
        dest,
        {
            "README.md": "old readme\n",
            "b.py": "old unwanted\n",
            "app/sensitive_api_config.json": '{"endpoint": "https://prod.example.com"}\n',
            ".venv/keep.txt": "linux venv\n",
            "output/old.bin": "keep ignored\n",
        },
    )

    code, dry, _ = run_cli("--mode", "apply", "--archive", str(archive), "--dest", str(dest), "--dry-run")
    assert code == 0
    assert dry["dry_run"] is True
    assert "b.py" in dry["deleted"]
    assert "old readme" in (dest / "README.md").read_text(encoding="utf-8")

    marker = tmp_path / "build-marker.txt"
    code, applied, error = run_cli(
        "--mode", "apply", "--archive", str(archive), "--dest", str(dest), "--cmd", f"\"{sys.executable}\" -c \"from pathlib import Path; Path(r'{marker}').write_text('built')\""
    )
    assert code == 0, error
    assert applied["mirror"] is True
    assert "b.py" in applied["deleted"]
    assert not (dest / "b.py").exists()
    assert "old readme" not in (dest / "README.md").read_text(encoding="utf-8")
    assert "src-tool" in (dest / "README.md").read_text(encoding="utf-8")
    assert (dest / "app" / "new_module.py").is_file()
    assert (dest / "app" / "sensitive_api_config.json").read_text(encoding="utf-8").strip() == '{"endpoint": "https://prod.example.com"}'
    assert (dest / ".venv" / "keep.txt").is_file()
    # 目标端独有且未被 .gitignore 忽略/未受保护的 output/old.bin 会被 --mirror 清理
    assert not (dest / "output" / "old.bin").exists()
    assert (dest / ".sync-build-files").is_file()
    assert (dest / ".sync-build-protect").read_text(encoding="utf-8").strip() == "app/sensitive_api_config.json"
    assert marker.read_text(encoding="utf-8") == "built"


def test_dry_run_and_cli_error_codes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "proj"
    assert init_project.main([str(target), "--mode", "docs"]) == 0

    code, payload, _ = run_cli("--repo-root", str(target), "--mode", "archive", "--dry-run")
    assert code == 0
    assert payload["dry_run"] is True
    assert payload["format"] == "tar.gz"
    assert not list(target.glob("*.tar.gz")) and not list(target.glob("*.zip"))
    assert payload["ffs"]["ffs_gui"] == "proj.ffs_gui"

    code, _, error = run_cli("--repo-root", str(target), "--mode", "ssh")
    assert code == 1
    assert error is not None and error["error"]["code"] == "config_invalid"

    monkeypatch.delenv("SYNC_TEST_HOST", raising=False)
    code, _, error = run_cli("--repo-root", str(target), "--mode", "ssh", "--ssh-user", "builder", "--host-env", "SYNC_TEST_HOST")
    assert code == 1
    assert error is not None and error["error"]["code"] == "host_env_missing"

    code, payload, _ = run_cli("--repo-root", str(target), "--mode", "ssh", "--ssh-user", "builder", "--host-env", "SYNC_TEST_HOST", "--dry-run")
    assert code == 0
    assert payload["target"] == "builder@<$SYNC_TEST_HOST>"
    assert payload["remote"] == "builds/proj"

    for bad_args in (["--remote-base", "../escape"], ["--remote-name", "a/b"], ["--ssh-user=-oProxyCommand=x"]):
        code, _, error = run_cli("--repo-root", str(target), "--mode", "ssh", "--ssh-user", "builder", "--host-env", "SYNC_TEST_HOST", *bad_args)
        assert code == 1
        assert error is not None and error["error"]["code"] == "config_invalid"

    code, _, error = run_cli("--repo-root", str(target), "--mode", "archive", "--protect-file", "missing-protect")
    assert code == 1
    assert error is not None and error["error"]["code"] == "config_invalid"

    empty = tmp_path / "empty"
    write_files(empty, {".gitignore": "*\n"})
    code, _, error = run_cli("--repo-root", str(empty), "--mode", "archive")
    assert code == 1
    assert error is not None and error["error"]["code"] == "no_files"


def test_ssh_failure_reports_exit_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "proj"
    assert init_project.main([str(target), "--mode", "docs"]) == 0
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    if os.name == "nt":
        fake_ssh = fake_bin / "ssh.cmd"
        fake_ssh.write_text("@echo off\r\nexit /b 7\r\n", encoding="utf-8")
    else:
        fake_ssh = fake_bin / "ssh"
        fake_ssh.write_text("#!/bin/sh\nexit 7\n", encoding="utf-8")
        fake_ssh.chmod(0o755)
    monkeypatch.setenv("PATH", str(fake_bin) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setenv("SYNC_TEST_HOST", "example.com")

    code, _, error = run_cli("--repo-root", str(target), "--mode", "ssh", "--ssh-user", "builder", "--host-env", "SYNC_TEST_HOST")
    assert code == 1
    assert error is not None
    assert error["error"]["code"] == "ssh_failed"
    assert error["error"]["exit_code"] == 7


def _find_posix_sh() -> str | None:
    if os.name != "nt":
        return "/bin/sh" if Path("/bin/sh").is_file() else shutil.which("sh")
    candidate = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "sh.exe"
    return str(candidate) if candidate.is_file() else None


@pytest.mark.skipif(_find_posix_sh() is None, reason="POSIX sh (Linux/macOS or Git Bash) is required to test the remote sync script")
def test_remote_script_end_to_end_with_pyz(tmp_path: Path) -> None:
    sh = _find_posix_sh()
    assert sh is not None
    repo = scaffold_archive_project(tmp_path, "remote-tool")
    home = tmp_path / "remote-home"
    args = sync_build.build_parser().parse_args(
        [
            "--repo-root",
            str(repo),
            "--mode",
            "ssh",
            "--ssh-user",
            "builder",
            "--host-env",
            "UNUSED",
            "--remote-base",
            "builds",
            "--remote-name",
            "demo",
            "--cmd",
            "echo built >> build.log",
            "--dry-run",
        ]
    )
    plan = sync_build.build_plan(args)
    assert plan.ssh is not None

    # 在临时 bin 中提供 python3 包装器，让远端脚本在 Git Bash 下直接执行内嵌 sync_build.pyz
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    py_exe = sys.executable.replace("\\", "/")
    wrapper = fake_bin / "python3"
    wrapper.write_text(f'#!/bin/sh\nexec "{py_exe}" "$@"\n', encoding="utf-8", newline="\n")
    wrapper.chmod(0o755)

    def push(delete: list[str]) -> None:
        buf = io.BytesIO()
        sync_build.stream_payload(buf, plan, delete=delete)
        env = os.environ.copy()
        env["HOME"] = str(home)
        env["PATH"] = f"{fake_bin.as_posix()}:{env.get('PATH', '')}"
        script = sync_build.render_remote_script(plan.ssh, plan, build=True)
        proc = subprocess.run([sh, "-c", script], input=buf.getvalue(), capture_output=True, env=env, check=False)
        assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")

    dest = home / "builds" / "demo"
    write_files(dest, {"b.py": "old unwanted\n", "app/sensitive_api_config.json": '{"endpoint": "https://prod.example.com"}\n', ".venv/keep.txt": "venv\n"})
    push(["b.py"])
    assert (dest / "app" / "new_module.py").is_file()
    assert not (dest / "b.py").exists()
    assert (dest / "app" / "sensitive_api_config.json").read_text(encoding="utf-8").strip() == '{"endpoint": "https://prod.example.com"}'
    assert (dest / ".venv" / "keep.txt").is_file()
    assert (dest / "build.log").read_text(encoding="utf-8") == "built\n"
    assert (dest / ".sync-build-files").is_file()
    assert not (dest / ".venv" / "x").exists()


@pytest.mark.skipif(not REAL_FFS.is_file(), reason="FreeFileSync 14.x is not installed at the default Windows path")
def test_real_freefilesync_mirror_and_update(tmp_path: Path) -> None:
    source = scaffold_archive_project(tmp_path, "ffs-demo")
    write_files(source, {"app/word_library/base/safe_words_claims.txt": "new claims\n", "README.md": "new readme content v2\n"})
    write_files(source, {".gitignore": "*.txt\n!*_claims.txt\n.venv/\noutput/\n"})
    git(source, "add", ".gitignore")
    git(source, "commit", "-qm", "gitignore with txt rules")

    # Mirror 模式：清除 b.py、同步反选回来的 *_claims.txt、保留受保护的配置与忽略目录
    code, payload, error = run_cli("--repo-root", str(source), "--mode", "archive", "--mirror", "--out", "mirror.zip")
    assert code == 0, error
    mirror_extract = tmp_path / "mirror-extracted"
    with zipfile.ZipFile(Path(str(payload["archive"]))) as zf:
        zf.extractall(mirror_extract)

    # 模拟目标电脑上已有的项目目录：先铺好与快照一致的基线，再制造少量差异/多余文件/本地配置
    target = tmp_path / "target-pc"
    shutil.copytree(mirror_extract / "files", target)
    write_files(
        target,
        {
            "README.md": "old readme content v1\n",
            "b.py": "old unwanted\n",
            "app/word_library/base/safe_words_claims.txt": "old claims\n",
            "app/sensitive_api_config.json": '{"endpoint": "https://prod.example.com"}\n',
            ".venv/lib.py": "venv\n",
            "output/app.exe": "bin\n",
        },
    )
    env = os.environ.copy()
    env["SYNC_LEFT"] = str(mirror_extract / "files")
    env["SYNC_RIGHT"] = str(target)
    proc = subprocess.run([str(REAL_FFS), str(mirror_extract / "ffs-demo.ffs_batch")], capture_output=True, text=True, encoding="utf-8", timeout=90, env=env, check=False)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert not (target / "b.py").exists()
    assert (target / "README.md").read_text(encoding="utf-8") == "new readme content v2\n"
    assert (target / "app" / "word_library" / "base" / "safe_words_claims.txt").read_text(encoding="utf-8") == "new claims\n"
    assert (target / "app" / "sensitive_api_config.json").read_text(encoding="utf-8").strip() == '{"endpoint": "https://prod.example.com"}'
    assert (target / ".venv" / "lib.py").is_file()
    assert (target / "output" / "app.exe").is_file()

    # Update 模式：不删除目标端多出来的文件（b.py / leftover.py 都保留）
    code, payload, error = run_cli("--repo-root", str(source), "--mode", "archive", "--out", "update.zip")
    assert code == 0, error
    update_extract = tmp_path / "update-extracted"
    with zipfile.ZipFile(Path(str(payload["archive"]))) as zf:
        zf.extractall(update_extract)
    write_files(target, {"leftover.py": "keep me\n", "b.py": "stay in update mode\n"})
    env["SYNC_LEFT"] = str(update_extract / "files")
    env["SYNC_RIGHT"] = str(target)
    proc = subprocess.run([str(REAL_FFS), str(update_extract / "ffs-demo.ffs_batch")], capture_output=True, text=True, encoding="utf-8", timeout=90, env=env, check=False)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert (target / "leftover.py").is_file()
    assert (target / "b.py").is_file()


def test_sync_bundle_pyz_embeds_pathspec_and_not_lxml() -> None:
    import ast

    script_dir = Path(sync_build.__file__).resolve().parent
    tree = ast.parse((script_dir / "sync_bundle.py").read_text(encoding="utf-8"))
    imported = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    imported |= {node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}
    assert imported <= (set(sys.stdlib_module_names) | {"__future__", "pathspec"}), f"unexpected imports: {imported - set(sys.stdlib_module_names)}"
    assert "lxml" in (script_dir / "sync_ffs.py").read_text(encoding="utf-8")
    with zipfile.ZipFile(io.BytesIO(sync_build.build_pyz_bytes())) as zf:
        names = set(zf.namelist())
        assert "pathspec/__init__.py" in names
        assert "pathspec/gitignore.py" in names
        assert "lxml" not in zf.read("__main__.py").decode("utf-8")


def test_sync_build_pyz_ready_without_uv(tmp_path: Path) -> None:
    target = scaffold_archive_project(tmp_path, "no-uv-tool")
    code, payload, error = run_cli("--repo-root", str(target), "--mode", "archive")
    assert code == 0, error
    with tarfile.open(Path(str(payload["archive"])), "r:gz") as tf:
        readme_handle = tf.extractfile("SYNC-README.md")
        cmd_handle = tf.extractfile("apply-sync.cmd")
        assert readme_handle is not None and cmd_handle is not None
        readme = readme_handle.read().decode("utf-8")
        cmd = cmd_handle.read().decode("utf-8")
        assert "python sync_build.pyz" in readme
        assert "uv run --no-project python sync_build.pyz" not in readme
        assert "uv run --no-project python sync_build.pyz" not in cmd
        assert "apply-sync.cmd" in readme
        assert "FreeFileSync" in readme
        assert "no-uv-tool.ffs_gui" in cmd


def test_module_entrypoint_help() -> None:
    proc = subprocess.run([sys.executable, str(Path(sync_build.__file__)), "--help"], capture_output=True, text=True, encoding="utf-8", check=False)
    assert proc.returncode == 0
    assert "--mode" in proc.stdout
    assert "FreeFileSync" in proc.stdout

"""Tests for the block library, assembler, and branch-purity checks."""

from __future__ import annotations

import ast
import importlib.util
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import assemble
import check_blocks
import recipe_build
import vendor

SKILL = Path(__file__).resolve().parents[1]
MANIFEST = SKILL / "manifest.json"
KIT_DIR = SKILL / "kit"


def _stdlib_only_imports(source: str) -> list[str]:
    tree = ast.parse(source)
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.append(node.module.split(".")[0])
    return modules


def test_manifest_blocks_are_clean() -> None:
    assert check_blocks.check_manifest(MANIFEST) == []


def test_each_kit_file_contains_multiple_blocks() -> None:
    for path in KIT_DIR.glob("*.pyfrag"):
        assert len(assemble.extract_blocks(path)) >= 2, path.name


def test_machine_blocks_use_standard_library_only() -> None:
    import json

    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for block_id, info in data["blocks"].items():
        if info["branch"] != "machine":
            continue
        blocks = assemble.extract_blocks(SKILL / info["file"])
        for module in _stdlib_only_imports(blocks[block_id]):
            assert module in sys.stdlib_module_names, f"{block_id} imports non-stdlib module {module}"


def test_assemble_hoists_and_deduplicates_imports(tmp_path: Path) -> None:
    first = tmp_path / "first.py"
    first.write_text(
        "# >>> SCAFFOLD demo.a >>>\nimport json\nfrom pathlib import Path\n\n\ndef a() -> str:\n    return json.dumps({'x': 1}) + str(Path('.'))\n# <<< SCAFFOLD demo.a <<<\n", encoding="utf-8"
    )
    second = tmp_path / "second.py"
    second.write_text(
        "# >>> SCAFFOLD demo.b >>>\nimport json\nfrom pathlib import Path\nfrom typing import ClassVar\n\n\nVALUES: ClassVar[dict[str, int]] = {'one': 1}\n\n\ndef b(p: Path) -> str:\n    return json.dumps(VALUES) + str(p)\n# <<< SCAFFOLD demo.b <<<\n",
        encoding="utf-8",
    )
    content = assemble.assemble(["demo.a", "demo.b"], [first, second], manifest={}, prune=False)
    assert content.count("import json") == 1
    assert content.count("from pathlib import Path") == 1
    assert "# >>> SCAFFOLD" not in content
    assert "# --- script: demo.a ---" in content
    assert "# --- script: demo.b ---" in content
    assert assemble.MACHINE_MARKER in content and assemble.HUMAN_MARKER in content
    assert content.index("import json") < content.index(assemble.MACHINE_MARKER)
    compile(content, "assembled.py", "exec")


def test_assembled_machine_events_reach_collecting_reporter(tmp_path: Path) -> None:
    business = tmp_path / "business.py"
    business.write_text(
        "# >>> SCAFFOLD demo.machine >>>\ndef do_work() -> int:\n    emit('info', 'demo.started', count=2)\n    emit('warn', 'demo.failed', code='E1', detail='boom')\n    return 2\n# <<< SCAFFOLD demo.machine <<<\n\n"
        "# >>> SCAFFOLD demo.human >>>\nconfigure_catalog({'demo.started': 'started {count}'})\n# <<< SCAFFOLD demo.human <<<\n",
        encoding="utf-8",
    )
    sources = [KIT_DIR / "machine_core.pyfrag", KIT_DIR / "human_messages.pyfrag", business]
    content = assemble.assemble(
        ["core.errors", "core.events", "core.platform", "ui.catalog", "demo.machine", "demo.human"],
        sources,
        manifest=assemble.load_manifest(MANIFEST),
        requires={"demo.machine.branch": "machine", "demo.human.branch": "human"},
        prune=False,
    )
    assert "# --- generic: core.errors ---" in content
    assert "# --- generic: ui.catalog ---" in content
    assert "# --- script: demo.machine ---" in content
    assert "# --- script: demo.human ---" in content
    target = tmp_path / "assembled_demo.py"
    target.write_text(content, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("assembled_demo", target)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["assembled_demo"] = module
    spec.loader.exec_module(module)
    reporter = module.CollectingReporter()
    module.set_runtime(reporter)
    assert module.do_work() == 2
    assert reporter.codes() == ["demo.started", "demo.failed"]
    assert reporter.events[0].data == {"count": 2}
    assert reporter.events[1].data == {"code": "E1", "detail": "boom"}
    assert module.render_event(reporter.events[0]) == "started 2"
    assert module.PLATFORM.os.value in {"windows", "linux", "macos"}


def _load_assembled(tmp_path: Path, name: str, content: str):
    target = tmp_path / f"{name}.py"
    target.write_text(content, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(name, target)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_json_reporter_streams_ndjson_on_stdout(tmp_path: Path, capsys) -> None:
    business = tmp_path / "business.py"
    business.write_text("# >>> SCAFFOLD demo.machine >>>\ndef do_work() -> int:\n    emit('info', 'demo.started', count=2)\n    return 0\n# <<< SCAFFOLD demo.machine <<<\n", encoding="utf-8")
    sources = [KIT_DIR / "machine_core.pyfrag", KIT_DIR / "human_console.pyfrag", business]
    content = assemble.assemble(
        ["core.errors", "core.events", "core.platform", "ui.json", "demo.machine"], sources, manifest=assemble.load_manifest(MANIFEST), requires={"demo.machine.branch": "machine"}, prune=False
    )
    module = _load_assembled(tmp_path, "assembled_json", content)
    assert not module.json_output_active()
    module.use_json_output()
    assert module.json_output_active()
    assert module.do_work() == 0
    out_lines = capsys.readouterr().out.splitlines()
    assert json.loads(out_lines[0]) == {"type": "event", "level": "info", "code": "demo.started", "data": {"count": 2}}
    module.JsonReporter().failure("demo.boom", {"x": 1})
    captured = capsys.readouterr()
    assert captured.out == ""
    assert json.loads(captured.err.splitlines()[0]) == {"type": "error", "code": "demo.boom", "details": {"x": 1}}


def test_json_mode_folds_child_output_into_events(tmp_path: Path, capsys) -> None:
    business = tmp_path / "business.py"
    business.write_text(
        "# >>> SCAFFOLD demo.machine >>>\nimport sys\n\n\ndef speak() -> str:\n    result = Process.run([sys.executable, '-c', 'print(\"child-hello\")'])\n    return result.stdout\n# <<< SCAFFOLD demo.machine <<<\n",
        encoding="utf-8",
    )
    sources = [KIT_DIR / "machine_core.pyfrag", KIT_DIR / "human_console.pyfrag", business]
    content = assemble.assemble(
        ["core.errors", "core.events", "core.platform", "core.paths", "core.process", "ui.json", "demo.machine"],
        sources,
        manifest=assemble.load_manifest(MANIFEST),
        requires={"demo.machine.branch": "machine"},
        prune=False,
    )
    module = _load_assembled(tmp_path, "assembled_folded", content)
    module.use_json_output()
    assert module.speak().strip() == "child-hello"
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [line["code"] for line in lines] == ["process.run", "process.output"]
    assert lines[1]["data"]["output"] == "child-hello"


def test_entrypoint_delegates_terminal_states_to_json_reporter(tmp_path: Path, capsys) -> None:
    import pytest

    business = tmp_path / "business.py"
    business.write_text("# >>> SCAFFOLD demo.machine >>>\ndef boom() -> None:\n    raise KitError('demo.boom', x=1)\n# <<< SCAFFOLD demo.machine <<<\n", encoding="utf-8")
    sources = [KIT_DIR / "machine_core.pyfrag", KIT_DIR / "human_messages.pyfrag", KIT_DIR / "human_console.pyfrag", KIT_DIR / "human_entry.pyfrag", business]
    content = assemble.assemble(
        ["core.errors", "core.events", "core.platform", "ui.catalog", "ui.progress", "ui.console", "ui.json", "ui.window", "demo.machine"],
        sources,
        manifest=assemble.load_manifest(MANIFEST),
        requires={"demo.machine.branch": "machine"},
        prune=False,
    )
    module = _load_assembled(tmp_path, "assembled_entry", content)

    def json_main() -> None:
        module.use_json_output()
        module.boom()

    with pytest.raises(SystemExit) as caught:
        module.entrypoint(json_main)
    assert caught.value.code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert json.loads(captured.err.splitlines()[-1]) == {"type": "error", "code": "demo.boom", "details": {"x": 1}}

    def manual_main() -> None:
        module.use_json_output()
        raise module.ManualStep("demo.manual", step="run-again")

    with pytest.raises(SystemExit) as caught:
        module.entrypoint(manual_main)
    assert caught.value.code == 0
    captured = capsys.readouterr()
    assert json.loads(captured.err.splitlines()[-1]) == {"type": "manual", "code": "demo.manual", "details": {"step": "run-again"}}

    def cancel_main() -> None:
        module.use_json_output()
        raise KeyboardInterrupt

    with pytest.raises(SystemExit) as caught:
        module.entrypoint(cancel_main)
    assert caught.value.code == 130
    captured = capsys.readouterr()
    assert json.loads(captured.err.splitlines()[-1]) == {"type": "cancelled"}

    def human_main() -> None:
        module.boom()

    with pytest.raises(SystemExit) as caught:
        module.entrypoint(human_main)
    assert caught.value.code == 1
    captured = capsys.readouterr()
    assert "demo.boom" in captured.err


def test_embed_data_inlines_json_and_survives_pruning(tmp_path: Path) -> None:
    import json

    import pytest

    data_file = tmp_path / "messages.json"
    data_file.write_text(json.dumps({"catalog": {"demo.hello": "你好 {name}"}}, ensure_ascii=False), encoding="utf-8")
    business = tmp_path / "business.pyfrag"
    business.write_text(
        "# >>> SCAFFOLD demo.machine >>>\nVALUE = 1\n# <<< SCAFFOLD demo.machine <<<\n\n"
        '# >>> SCAFFOLD demo.human >>>\n_DATA = load_data("messages.json")\nconfigure_catalog(_DATA["catalog"])\n# <<< SCAFFOLD demo.human <<<\n',
        encoding="utf-8",
    )
    recipe = tmp_path / "recipe.json"
    recipe.write_text(
        json.dumps(
            {
                "skill_sources": ["kit/machine_core", "kit/human_messages"],
                "sources": ["business"],
                "embed_data": ["messages.json"],
                "requires": {"demo.machine": ["core.errors"], "demo.human.branch": "human", "demo.human": ["ui.data", "ui.catalog", "demo.machine"]},
                "blocks": ["core.errors", "ui.data", "ui.catalog", "demo.machine", "demo.human"],
                "outputs": ["out/demo.py"],
            }
        ),
        encoding="utf-8",
    )
    target = assemble.run_recipe(recipe)[0]
    data_file.unlink()

    assert check_blocks.check_script(target) == []
    text = target.read_text(encoding="utf-8")
    assert text.index("_EMBEDDED_DATA =") < text.index(assemble.MACHINE_MARKER)

    spec = importlib.util.spec_from_file_location("embedded_demo", target)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["embedded_demo"] = module
    spec.loader.exec_module(module)
    assert module.VALUE == 1
    assert module.load_data("messages.json") == {"catalog": {"demo.hello": "你好 {name}"}}
    assert module.CATALOG["demo.hello"] == "你好 {name}"

    bad = tmp_path / "bad.json"
    bad.write_text("[1, 2]", encoding="utf-8")
    recipe.write_text(json.dumps({"sources": ["business"], "embed_data": ["bad.json"], "blocks": ["demo.machine"], "outputs": ["out/bad.py"]}), encoding="utf-8")
    with pytest.raises(assemble.ScaffoldError, match="must be an object") as caught:
        assemble.run_recipe(recipe)
    assert caught.value.code == "embed_data_not_object"


def test_sqlite_cache_handles_concurrent_writes(tmp_path: Path) -> None:
    business = tmp_path / "cache_business.py"
    business.write_text(
        "# >>> SCAFFOLD demo.cache >>>\ndef touch(index: int) -> int:\n    return VersionCache.remember(VersionKey('test', f'key-{index}'), lambda: index, ttl=0)\n# <<< SCAFFOLD demo.cache <<<\n",
        encoding="utf-8",
    )
    content = assemble.assemble(
        ["core.errors", "core.events", "core.platform", "core.paths", "release.cache", "demo.cache"],
        [KIT_DIR / "machine_core.pyfrag", KIT_DIR / "machine_release.pyfrag", business],
        manifest=assemble.load_manifest(MANIFEST),
        requires={"demo.cache.branch": "machine", "demo.cache": ["release.cache"]},
        prune=False,
    )
    target = tmp_path / "cache_demo.py"
    target.write_text(content, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("cache_demo", target)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["cache_demo"] = module
    spec.loader.exec_module(module)
    module.VersionCache.PATH = tmp_path / "cache.sqlite"
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sorted(pool.map(module.touch, range(20))) == list(range(20))
    assert (tmp_path / "cache.sqlite").exists()


def test_mtime_us_truncates_to_microseconds(tmp_path: Path) -> None:
    import os

    path = tmp_path / "stamp.txt"
    path.write_text("x", encoding="utf-8")
    assert recipe_build.mtime_us(tmp_path / "missing.txt") == 0
    os.utime(path, ns=(2_000_000_900, 2_000_000_900))
    assert recipe_build.mtime_us(path) == 2_000_000


def test_stale_and_copy_helpers(tmp_path: Path) -> None:
    import os

    source = tmp_path / "source.txt"
    target = tmp_path / "out" / "target.txt"
    source.write_text("one", encoding="utf-8")
    assert recipe_build.is_stale([source], [])
    assert recipe_build.is_stale([source], [target])
    assert recipe_build.copy_if_newer(source, target)
    assert target.read_text(encoding="utf-8") == "one"
    assert not recipe_build.copy_if_newer(source, target)
    os.utime(source, ns=(2_000_000_900, 2_000_000_900))
    os.utime(target, ns=(2_000_000_000, 2_000_000_000))
    assert not recipe_build.is_stale([source], [target])
    assert not recipe_build.copy_if_newer(source, target)
    os.utime(source, ns=(2_000_001_000, 2_000_001_000))
    assert recipe_build.is_stale([source], [target])
    assert recipe_build.copy_if_newer(source, target)
    assert not recipe_build.is_stale([source], [target])
    target.unlink()
    assert recipe_build.is_stale([source], [target])


def test_recipe_build_incremental(tmp_path: Path) -> None:
    import json
    import os

    project = tmp_path / "project"
    project.mkdir()
    business = project / "business.pyfrag"
    business.write_text("# >>> SCAFFOLD demo.machine >>>\nVALUE = 1\n# <<< SCAFFOLD demo.machine <<<\n", encoding="utf-8")
    extra = project / "extra.json"
    extra.write_text("{}", encoding="utf-8")
    sidecar = project / "prompt.md"
    sidecar.write_text("# demo prompt\n", encoding="utf-8")
    recipe = project / "recipe.json"
    recipe.write_text(
        json.dumps(
            {
                "header": '#!/usr/bin/env python3\n"""demo."""',
                "manifest": "manifest.json",
                "skill_sources": ["kit/machine_core"],
                "sources": ["business"],
                "sidecars": ["prompt.md"],
                "blocks": ["core.errors", "demo.machine"],
                "outputs": ["out.py"],
            }
        ),
        encoding="utf-8",
    )
    stamp_dir = tmp_path / "stamps"
    output = (project / "out.py").resolve()
    assert recipe_build.recipe_outputs(recipe) == [output]
    inputs = recipe_build.recipe_inputs(recipe, extra_inputs=[extra])
    assert recipe.resolve() in inputs
    assert recipe_build.ASSEMBLER.resolve() in inputs
    assert business.resolve() in inputs
    assert extra.resolve() in inputs
    assert sidecar.resolve() in inputs
    assert recipe_build.build_recipe(recipe, extra_inputs=[extra], stamp_dir=stamp_dir)
    stamp = recipe_build.recipe_stamp_path(recipe, stamp_dir)
    assert stamp.exists()
    assert output.exists()
    built = output.read_text(encoding="utf-8")
    assert "# --- generic: core.errors ---" in built
    assert "# --- script: demo.machine ---" in built
    assert not recipe_build.build_recipe(recipe, extra_inputs=[extra], stamp_dir=stamp_dir)
    output_mtime = output.stat().st_mtime_ns
    os.utime(extra, ns=(output_mtime + 1_000_000_000, output_mtime + 1_000_000_000))
    assert not recipe_build.build_recipe(recipe, extra_inputs=[extra], stamp_dir=stamp_dir)
    original = business.stat()
    business.write_text("# >>> SCAFFOLD demo.machine >>>\nVALUE = 2\n# <<< SCAFFOLD demo.machine <<<\n", encoding="utf-8")
    os.utime(business, ns=(original.st_atime_ns, original.st_mtime_ns))
    assert recipe_build.recipe_is_stale(recipe, extra_inputs=[extra], stamp_dir=stamp_dir)
    assert recipe_build.build_recipe(recipe, extra_inputs=[extra], stamp_dir=stamp_dir)
    assert "VALUE = 2" in output.read_text(encoding="utf-8")
    extra.write_text('{"changed": true}', encoding="utf-8")
    assert recipe_build.build_recipe(recipe, extra_inputs=[extra], stamp_dir=stamp_dir)
    assert recipe_build.build_recipe(recipe, extra_inputs=[extra], force=True, stamp_dir=stamp_dir)
    stamp.unlink()
    assert recipe_build.recipe_is_stale(recipe, extra_inputs=[extra], stamp_dir=stamp_dir)
    assert recipe_build.build_recipe(recipe, extra_inputs=[extra], stamp_dir=stamp_dir)


def test_vendor_includes_recipe_build(tmp_path: Path) -> None:
    import vendor

    target = tmp_path / "vendored"
    vendor.vendor(target)
    assert (target / "kit").is_dir()
    assert (target / "manifest.json").exists()
    for name in ("assemble.py", "check_blocks.py", "recipe_build.py"):
        assert (target / "scripts" / name).exists(), name
    spec = importlib.util.spec_from_file_location("vendored_recipe_build", target / "scripts" / "recipe_build.py")
    assert spec and spec.loader
    vendored = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vendored)
    assert vendored.KIT_ROOT == target.resolve()
    assert vendored.ASSEMBLER == (target / "scripts" / "assemble.py").resolve()


def test_self_updater_copies_payload_and_writes_command(tmp_path: Path) -> None:
    business = tmp_path / "updater.pyfrag"
    business.write_text(
        "# >>> SCAFFOLD demo.updater >>>\n"
        "def install_updater(target: Path, source: Path):\n"
        "    return SelfUpdater.install('demo-upgrade', target, source=source, source_names=('install-demo',), extensions=('.pyz',))\n"
        "# <<< SCAFFOLD demo.updater <<<\n",
        encoding="utf-8",
    )
    content = assemble.assemble(
        ["core.errors", "core.events", "core.platform", "install.updater", "demo.updater"],
        [KIT_DIR / "machine_core.pyfrag", KIT_DIR / "machine_install.pyfrag", business],
        manifest=assemble.load_manifest(MANIFEST),
        requires={"demo.updater": ["install.updater"]},
        prune=False,
    )
    target = tmp_path / "assembled_updater.py"
    target.write_text(content, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("assembled_updater", target)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["assembled_updater"] = module
    spec.loader.exec_module(module)
    source = tmp_path / "install-demo.pyz"
    source.write_bytes(b"payload")
    result = module.install_updater(tmp_path / "bin", source)
    assert result is not None
    assert result.payload.name == "demo-upgrade.pyz"
    assert result.payload.read_bytes() == b"payload"
    assert result.command.exists()
    assert "demo-upgrade.pyz" in result.command.read_text(encoding="utf-8", errors="ignore")
    skipped = module.SelfUpdater.install("demo-upgrade", tmp_path / "other", source=source, source_names=("install-other",), extensions=(".pyz",))
    assert skipped is None


def test_cli_scripts_emit_machine_json(tmp_path: Path, capsys) -> None:
    source = tmp_path / "business.pyfrag"
    source.write_text("# >>> SCAFFOLD demo.machine >>>\nVALUE = 1\n# <<< SCAFFOLD demo.machine <<<\n", encoding="utf-8")
    output = tmp_path / "out.py"
    assert assemble.main(["--source", str(source), "--block", "demo.machine", "--output", str(output)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == 1 and payload["ok"] is True and payload["outputs"] == [str(output)]

    assert assemble.main(["--recipe", str(tmp_path / "missing.json")]) == 1
    error = json.loads(capsys.readouterr().err)
    assert error["error"]["code"] == "io_error"

    good = tmp_path / "good.py"
    good.write_text(f"from __future__ import annotations\n{assemble.MACHINE_MARKER}\nVALUE = 1\n{assemble.HUMAN_MARKER}\n# human\n", encoding="utf-8")
    assert check_blocks.main([str(good)]) == 0
    checked = json.loads(capsys.readouterr().out)
    assert checked["ok"] is True and checked["scripts"] == 1

    bad = tmp_path / "bad.py"
    bad.write_text("VALUE = 1\n", encoding="utf-8")
    assert check_blocks.main([str(bad)]) == 1
    failed = json.loads(capsys.readouterr().err)
    assert failed["error"]["kind"] == "verify" and failed["error"]["code"] == "block_errors"

    target = tmp_path / "vendored"
    assert vendor.main(["--target", str(target)]) == 0
    vendored = json.loads(capsys.readouterr().out)
    assert vendored["ok"] is True and "scripts/assemble.py" in vendored["files"]


def test_check_script_flags_machine_text(tmp_path: Path) -> None:
    bad = tmp_path / "bad.py"
    bad.write_text(f"from __future__ import annotations\n{assemble.MACHINE_MARKER}\ndef f():\n    print('bad')\n{assemble.HUMAN_MARKER}\n# human\n", encoding="utf-8")
    errors = check_blocks.check_script(bad)
    assert any("print()" in error for error in errors)

    cjk = tmp_path / "cjk.py"
    cjk.write_text(f"from __future__ import annotations\n{assemble.MACHINE_MARKER}\nMESSAGE = '中文'\n{assemble.HUMAN_MARKER}\n# human\n", encoding="utf-8")
    assert any("CJK" in error for error in check_blocks.check_script(cjk))

    kana = tmp_path / "kana.py"
    kana.write_text(f"from __future__ import annotations\n{assemble.MACHINE_MARKER}\nMESSAGE = 'インストール'\n{assemble.HUMAN_MARKER}\n# human\n", encoding="utf-8")
    assert any("CJK" in error for error in check_blocks.check_script(kana))

    hangul = tmp_path / "hangul.py"
    hangul.write_text(f"from __future__ import annotations\n{assemble.MACHINE_MARKER}\nMESSAGE = '설치'\n{assemble.HUMAN_MARKER}\n# human\n", encoding="utf-8")
    assert any("CJK" in error for error in check_blocks.check_script(hangul))

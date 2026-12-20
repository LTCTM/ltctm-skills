"""Assemble install_hugo.py with py-scaffold-kit and sync the template (stdlib only; machine output)."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
RECIPE = SKILL_ROOT / "assets" / "installer-src" / "install_hugo" / "recipe.json"
TEMPLATE_OUTPUT = SKILL_ROOT / "assets" / "templates" / "init_hugo_env" / "install_hugo.py"
DEFAULT_SCAFFOLD_KIT = SKILL_ROOT.parent / "py-scaffold-kit"
SCHEMA_VERSION = 1


class BlockCheckError(Exception):
    """Raised when the generated script fails scaffold branch checks."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("block check failed")
        self.errors = errors


def emit(payload: dict[str, object]) -> None:
    print(json.dumps({"schema_version": SCHEMA_VERSION, **payload}, ensure_ascii=True))


def emit_error(kind: str, code: str, message: str, **details: object) -> None:
    payload = {"schema_version": SCHEMA_VERSION, "ok": False, "error": {"kind": kind, "code": code, "message": message, **details}}
    print(json.dumps(payload, ensure_ascii=True), file=sys.stderr)


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        emit_error("usage", "bad_args", message)
        raise SystemExit(2)


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def resolve_scaffold_kit(explicit: Path | None = None) -> Path:
    raw = explicit or Path(os.environ.get("PY_SCAFFOLD_KIT") or DEFAULT_SCAFFOLD_KIT)
    candidate = raw.expanduser().resolve()
    if not (candidate / "scripts" / "assemble.py").is_file() or not (candidate / "manifest.json").is_file():
        raise FileNotFoundError(f"scaffold kit not found: {candidate}")
    return candidate


def build(scaffold_kit: Path, force: bool = False) -> tuple[Path, bool]:
    """Assemble install_hugo.py via py-scaffold-kit, verify branch purity, and refresh the template copy."""
    _load_module("assemble", scaffold_kit / "scripts" / "assemble.py")
    recipe_build = _load_module("recipe_build", scaffold_kit / "scripts" / "recipe_build.py")
    check_blocks = _load_module("check_blocks", scaffold_kit / "scripts" / "check_blocks.py")

    data = json.loads(RECIPE.read_text(encoding="utf-8"))
    extra = [RECIPE.parent / item for item in data.get("embed_data", [])]
    recipe_build.build_recipe(RECIPE, extra_inputs=extra, force=force)

    generated = (RECIPE.parent / "install_hugo.py").resolve()
    errors = check_blocks.check_script(generated)
    if errors:
        raise BlockCheckError(errors)

    updated = not TEMPLATE_OUTPUT.exists() or TEMPLATE_OUTPUT.read_bytes() != generated.read_bytes()
    if updated:
        TEMPLATE_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(generated, TEMPLATE_OUTPUT)
    return TEMPLATE_OUTPUT, updated


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(description=__doc__)
    parser.add_argument("--scaffold-kit", type=Path, default=None, help="py-scaffold-kit root (default: PY_SCAFFOLD_KIT or sibling ../py-scaffold-kit)")
    parser.add_argument("--force", action="store_true", help="force reassembly even when the recipe is up to date")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        kit = resolve_scaffold_kit(args.scaffold_kit)
        path, updated = build(kit, force=args.force)
    except FileNotFoundError as exc:
        emit_error("error", "scaffold_kit_missing", str(exc))
        return 1
    except BlockCheckError as exc:
        emit_error("verify", "block_errors", str(exc), errors=exc.errors)
        return 1
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        emit_error("error", "build_failed", str(exc))
        return 1
    emit({"ok": True, "updated": updated, "path": str(path), "relative": path.relative_to(SKILL_ROOT).as_posix()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

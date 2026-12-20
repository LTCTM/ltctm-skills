"""Incremental build helpers for SCAFFOLD recipes.

A recipe is rebuilt when outputs are missing or when a fast content fingerprint
changes; file mtimes are stored in microseconds for fallback checks and
conditional copies. Project-specific extra inputs are passed explicitly. This
module can be imported from a vendored copy or run as:

  python recipe_build.py --recipe path/to/recipe.json [--force] [--extra-input path ...] [--stamp-dir dir]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Sequence
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parents[1]
ASSEMBLER = KIT_ROOT / "scripts" / "assemble.py"
DEFAULT_STAMP_DIR = Path(tempfile.gettempdir()) / "py-scaffold-kit-build"
BLOCK_SUFFIX = ".pyfrag"
STAMP_VERSION = 1
HASH_CHUNK = 1 << 20
SCHEMA_VERSION = 1


def emit(payload: dict[str, object]) -> None:
    print(json.dumps({"schema_version": SCHEMA_VERSION, **payload}, ensure_ascii=True))


def emit_error(kind: str, code: str, message: str, **details: object) -> None:
    payload = {"schema_version": SCHEMA_VERSION, "ok": False, "error": {"kind": kind, "code": code, "message": message, **details}}
    print(json.dumps(payload, ensure_ascii=True), file=sys.stderr)


class Parser(argparse.ArgumentParser):
    """ArgumentParser that writes usage errors as machine-readable JSON."""

    def error(self, message: str) -> None:
        emit_error("usage", "bad_args", message)
        raise SystemExit(2)


def mtime_us(path: Path) -> int:
    """Return mtime in integer microseconds, or 0 when the path cannot be stat'ed."""
    try:
        return path.stat().st_mtime_ns // 1000
    except OSError:
        return 0


def file_digest(path: Path) -> str:
    """Return a fast BLAKE2b content digest for one file."""
    hasher = hashlib.blake2b(digest_size=16)
    with path.open("rb") as handle:
        while chunk := handle.read(HASH_CHUNK):
            hasher.update(chunk)
    return hasher.hexdigest()


def is_stale(inputs: Sequence[Path], outputs: Sequence[Path]) -> bool:
    """Return True when any output is missing or older than the newest input (microseconds)."""
    if not outputs or any(not path.exists() for path in outputs):
        return True
    newest = max((mtime_us(path) for path in inputs), default=0)
    return min(mtime_us(path) for path in outputs) < newest


def copy_if_newer(source: Path, target: Path) -> bool:
    """Copy source to target only when target is missing or older; return True if copied."""
    if not source.exists() or (target.exists() and mtime_us(source) <= mtime_us(target)):
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    return True


def recipe_outputs(recipe_path: Path) -> list[Path]:
    """Resolve the recipe's declared outputs relative to the recipe directory."""
    recipe_path = recipe_path.resolve()
    data = json.loads(recipe_path.read_text(encoding="utf-8"))
    return [(recipe_path.parent / item).resolve() for item in data.get("outputs", [])]


def _source_candidate(base: Path, item: str) -> Path:
    """Resolve a recipe source entry; entries without extension use .pyfrag."""
    exact = (base / item).resolve()
    if exact.exists() or item.endswith(BLOCK_SUFFIX):
        return exact
    return (base / f"{item}{BLOCK_SUFFIX}").resolve()


def recipe_inputs(recipe_path: Path, *, extra_inputs: Iterable[Path] = ()) -> list[Path]:
    """Resolve generic recipe inputs plus project-provided extra inputs.

    Generic inputs are the recipe file, scripts/assemble.py, the manifest,
    every kit/*.pyfrag file, declared skill_sources and project sources.
    """
    recipe_path = recipe_path.resolve()
    data = json.loads(recipe_path.read_text(encoding="utf-8"))
    paths = [recipe_path, ASSEMBLER, KIT_ROOT / str(data.get("manifest") or "manifest.json")]
    kit_dir = KIT_ROOT / "kit"
    if kit_dir.is_dir():
        paths.extend(kit_dir.glob("*.pyfrag"))
    for item in data.get("skill_sources", []):
        paths.append(_source_candidate(KIT_ROOT, item))
    for item in data.get("sources", []):
        paths.append(_source_candidate(recipe_path.parent, item))
    for item in data.get("sidecars", []):
        paths.append((recipe_path.parent / item).resolve())
    for item in data.get("embed_data", []):
        paths.append((recipe_path.parent / item).resolve())
    paths.extend(Path(item).resolve() for item in extra_inputs)
    return paths


def recipe_stamp_path(recipe_path: Path, stamp_dir: Path | None = None) -> Path:
    """Return the JSON build-stamp path for a recipe."""
    recipe_path = recipe_path.resolve()
    key = hashlib.blake2b(str(recipe_path).encode("utf-8"), digest_size=8).hexdigest()
    root = (stamp_dir or DEFAULT_STAMP_DIR).resolve()
    return root / f"{recipe_path.parent.name}-{key}.json"


def _file_entry(path: Path) -> tuple[str, dict[str, object]] | None:
    resolved = path.resolve()
    try:
        stat = resolved.stat()
        if not resolved.is_file():
            return None
        digest = file_digest(resolved)
    except OSError:
        return None
    return str(resolved), {"size": stat.st_size, "mtime_us": stat.st_mtime_ns // 1000, "digest": digest}


def _file_entries(paths: Sequence[Path]) -> dict[str, dict[str, object]] | None:
    entries = [_file_entry(path) for path in paths]
    if any(entry is None for entry in entries):
        return None
    return dict(entry for entry in entries if entry is not None)


def _entries_match(stored: object, paths: Sequence[Path]) -> bool:
    if not isinstance(stored, dict):
        return False
    current = _file_entries(paths)
    if current is None or set(stored) != set(current):
        return False
    return all(isinstance(saved := stored.get(path), dict) and saved.get("size") == entry["size"] and saved.get("digest") == entry["digest"] for path, entry in current.items())


def _read_stamp(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or data.get("version") != STAMP_VERSION:
        return None
    return data


def _write_stamp(path: Path, inputs: Sequence[Path], outputs: Sequence[Path]) -> None:
    input_entries = _file_entries(inputs)
    output_entries = _file_entries(outputs)
    if input_entries is None or output_entries is None:
        return
    data = {"version": STAMP_VERSION, "inputs": input_entries, "outputs": output_entries}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def recipe_is_stale(recipe_path: Path, *, extra_inputs: Iterable[Path] = (), stamp_dir: Path | None = None) -> bool:
    """Return True when outputs are missing or their content fingerprint no longer matches inputs."""
    inputs = recipe_inputs(recipe_path, extra_inputs=extra_inputs)
    outputs = recipe_outputs(recipe_path)
    if not outputs or any(not path.exists() for path in outputs):
        return True
    stamp = _read_stamp(recipe_stamp_path(recipe_path, stamp_dir))
    if stamp is None:
        return True
    return not (_entries_match(stamp.get("inputs"), inputs) and _entries_match(stamp.get("outputs"), outputs))


def build_recipe(recipe_path: Path, *, extra_inputs: Iterable[Path] = (), force: bool = False, stamp_dir: Path | None = None) -> bool:
    """Assemble a recipe when stale or forced, then refresh its build stamp; return True when it ran."""
    extras = list(extra_inputs)
    if not force and not recipe_is_stale(recipe_path, extra_inputs=extras, stamp_dir=stamp_dir):
        return False
    recipe_path = recipe_path.resolve()
    result = subprocess.run([sys.executable, str(ASSEMBLER), "--recipe", str(recipe_path)], check=False, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"assemble failed with exit code {result.returncode}")
    inputs = recipe_inputs(recipe_path, extra_inputs=extras)
    outputs = recipe_outputs(recipe_path)
    _write_stamp(recipe_stamp_path(recipe_path, stamp_dir), inputs, outputs)
    return True


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(description="Incrementally assemble a SCAFFOLD recipe.")
    parser.add_argument("--recipe", type=Path, required=True, help="JSON recipe with sources, blocks, and outputs.")
    parser.add_argument("--extra-input", type=Path, action="append", default=[], help="Project-specific extra input file (repeatable).")
    parser.add_argument("--stamp-dir", type=Path, help="Directory for JSON build stamps (default: system temp py-scaffold-kit-build).")
    parser.add_argument("--force", action="store_true", help="Assemble even when outputs are up to date.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        built = build_recipe(args.recipe, extra_inputs=args.extra_input, force=args.force, stamp_dir=args.stamp_dir)
    except (OSError, ValueError, RuntimeError) as exc:
        emit_error("error", "build_failed", str(exc))
        return 1
    emit({"ok": True, "built": built, "recipe": str(args.recipe.resolve())})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

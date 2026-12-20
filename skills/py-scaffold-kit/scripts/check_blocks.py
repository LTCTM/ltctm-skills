"""Verify SCAFFOLD block purity and generated script branch separation.

Checks:
  - every manifest block exists and is unique;
  - machine-branch blocks contain no CJK characters and no print() calls;
  - optional generated scripts keep their machine section CJK-free and print-free.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from assemble import HUMAN_MARKER, MACHINE_MARKER, ScaffoldError, extract_blocks

SKILL = Path(__file__).resolve().parents[1]
CJK = re.compile(r"[\u1100-\u11ff\u3000-\u303f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef]")
PRINT_CALL = re.compile(r"(?<![A-Za-z0-9_.])print\s*\(")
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


def cjk_hits(text: str) -> list[str]:
    return sorted(set(CJK.findall(text)))


def _manifest_block_errors(block_id: str, info: dict, known: dict, seen: set[str]) -> list[str]:
    path = SKILL / info["file"]
    if not path.exists():
        return [f"missing file for {block_id}: {path}"]
    blocks = extract_blocks(path)
    if block_id not in blocks:
        return [f"block {block_id} not found in {path}"]
    errors = [f"duplicate block id {block_id}"] if block_id in seen else []
    seen.add(block_id)
    if info.get("branch") == "machine":
        hits = cjk_hits(blocks[block_id])
        if hits:
            errors.append(f"machine block {block_id} contains CJK characters: {''.join(hits[:20])}")
        if PRINT_CALL.search(blocks[block_id]):
            errors.append(f"machine block {block_id} calls print()")
    errors.extend(f"block {block_id} requires unknown block {dep}" for dep in info.get("requires", []) if dep not in known)
    return errors


def check_manifest(manifest_path: Path) -> list[str]:
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    known = data.get("blocks", {})
    seen: set[str] = set()
    return [error for block_id, info in known.items() for error in _manifest_block_errors(block_id, info, known, seen)]


def check_script(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []
    if MACHINE_MARKER not in text or HUMAN_MARKER not in text:
        errors.append(f"{path}: missing machine/human branch markers")
        return errors
    machine = text.split(MACHINE_MARKER, 1)[1].split(HUMAN_MARKER, 1)[0]
    hits = cjk_hits(machine)
    if hits:
        errors.append(f"{path}: machine branch contains CJK characters: {''.join(hits[:20])}")
    if PRINT_CALL.search(machine):
        errors.append(f"{path}: machine branch calls print()")
    human = text.split(HUMAN_MARKER, 1)[1]
    if not human.strip():
        errors.append(f"{path}: human branch is empty")
    return errors


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(description="Check SCAFFOLD block purity and generated scripts.")
    parser.add_argument("--manifest", type=Path, default=SKILL / "manifest.json")
    parser.add_argument("scripts", nargs="*", type=Path, help="Generated scripts to check.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        errors = check_manifest(args.manifest)
        for script in args.scripts:
            errors.extend(check_script(script))
    except (OSError, ValueError, ScaffoldError) as exc:
        emit_error("error", "check_failed", str(exc))
        return 1
    if errors:
        emit_error("verify", "block_errors", f"{len(errors)} error(s)", errors=errors)
        return 1
    emit({"ok": True, "manifest": str(args.manifest), "blocks": len(json.loads(args.manifest.read_text(encoding="utf-8")).get("blocks", {})), "scripts": len(args.scripts)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

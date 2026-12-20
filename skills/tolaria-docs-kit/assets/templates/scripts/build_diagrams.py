"""Compile d2 diagram sources into attachments/ and check diagram consistency."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import wiki_builders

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


DIAGRAMS_DIR = "diagrams"
MAX_WIDTH_RE = re.compile(r"(?m)^\s*#\s*max-width:\s*(\d+)\s*$")
SVG_OPEN_RE = re.compile(r"<svg\b[^>]*>")
VIEWBOX_RE = re.compile(r'viewBox="[-\d.]+ [-\d.]+ ([\d.]+) ([\d.]+)"')
SIZE_ATTR_RE = re.compile(r'\s+(?:width|height)="[^"]*"')
# 产物子目录与源码目录独立命名：源码目录将来再改名（如加点隐藏）不影响已发布的 attachments 路径
OUTPUT_SUBDIR = "diagrams"
ATTACHMENTS_DIR = "attachments"
# install_hugo.py 把 d2 装到站点目录的 bin（与 Hugo 同目录）；编译时优先用它，其次才查 PATH
DEFAULT_SITE_DIR = Path(".web")


def diagram_pairs(root: Path) -> list[tuple[Path, Path]]:
    """Pair every .d2 source with its mirrored .svg output path."""
    src_root = root / DIAGRAMS_DIR
    if not src_root.is_dir():
        return []
    return [(src, root / ATTACHMENTS_DIR / OUTPUT_SUBDIR / src.relative_to(src_root).with_suffix(".svg")) for src in sorted(src_root.rglob("*.d2"))]


def find_d2(repo_root: Path, site_dir: Path = DEFAULT_SITE_DIR) -> str | None:
    """d2 可执行文件：站点目录里的副本优先（install_hugo.py 装的），其次 PATH。"""
    candidates = (repo_root / site_dir / "bin" / name for name in ("d2.exe", "d2"))
    found = next((str(candidate) for candidate in candidates if candidate.exists()), None)
    return found or shutil.which("d2")


def source_max_width(src: Path) -> int | None:
    """Read the `# max-width: <px>` display width declared in a d2 source."""
    match = MAX_WIDTH_RE.search(src.read_text(encoding="utf-8"))
    return int(match.group(1)) if match else None


def apply_max_width(dest: Path, max_width: int) -> None:
    """Embed the display width in the SVG root so the page CSS caps it at that width."""
    text = dest.read_text(encoding="utf-8")
    tag = SVG_OPEN_RE.search(text)
    if tag is None:
        return
    box = VIEWBOX_RE.search(tag.group(0))
    if box is None:
        return

    width, height = float(box.group(1)), float(box.group(2))
    scaled_height = max(1, round(max_width * height / width))
    opening = SIZE_ATTR_RE.sub("", tag.group(0)).removesuffix(">").rstrip()
    updated = text[: tag.start()] + f'{opening} width="{max_width}" height="{scaled_height}">' + text[tag.end() :]
    if updated != text:
        dest.write_text(updated, encoding="utf-8", newline="\n")


def apply_max_widths(pairs: list[tuple[Path, Path]]) -> None:
    """Apply every declared width to its generated SVG, including unchanged recompiles."""
    targets = [(dest, max_width) for src, dest in pairs if dest.exists() and (max_width := source_max_width(src)) is not None]
    for dest, max_width in targets:
        apply_max_width(dest, max_width)


def svg_has_width(dest: Path, max_width: int) -> bool:
    """Check that a generated SVG root already carries the declared display width."""
    match = SVG_OPEN_RE.search(dest.read_text(encoding="utf-8"))
    return bool(match and re.search(rf'\bwidth="{max_width}"', match.group(0)))


def compile_diagrams(root: Path, pairs: list[tuple[Path, Path]], repo_root: Path | None = None, site_dir: Path = DEFAULT_SITE_DIR) -> int:
    """Compile each .d2 whose .svg is missing or older than the source."""
    d2 = find_d2(root if repo_root is None else repo_root, site_dir)
    if d2 is None:
        if pairs:
            emit_error("error", "d2_missing", "d2 not found in site bin or PATH; run install_hugo.py or install d2")
            return 1
        return 0

    stale = [(src, dest) for src, dest in pairs if not dest.exists() or dest.stat().st_mtime < src.stat().st_mtime]
    for src, dest in stale:
        dest.parent.mkdir(parents=True, exist_ok=True)
        result = subprocess.run([d2, str(src), str(dest)], check=False)
        if result.returncode != 0:
            emit_error("error", "d2_failed", f"d2 failed for {src.relative_to(root)}", exit_code=result.returncode)
            return 1
    return 0


def _pair_errors(root: Path, src: Path, dest: Path) -> list[str]:
    label = src.relative_to(root)
    max_width = source_max_width(src)
    errors = [f"{label}: missing '# max-width: <px>' directive"] if max_width is None else []
    if not dest.exists():
        return [*errors, f"{label}: missing output {dest.relative_to(root)}; run build_diagrams.py"]
    if dest.stat().st_mtime < src.stat().st_mtime:
        errors.append(f"{label}: output {dest.relative_to(root)} is older than source; recompile")
    elif max_width is not None and not svg_has_width(dest, max_width):
        errors.append(f"{dest.relative_to(root)}: max-width does not match source; recompile")
    return errors


def _note_attachment_refs(root: Path, note_path: Path) -> list[tuple[str, str]]:
    key = note_path.relative_to(root).as_posix()
    text = note_path.read_text(encoding="utf-8")
    return [(key, match.group(1)) for match in wiki_builders.ATTACHMENT_RE.finditer(text)]


def check_consistency(root: Path, pairs: list[tuple[Path, Path]]) -> list[str]:
    """Validate source/output/reference consistency without compiling."""
    attachments = root / ATTACHMENTS_DIR
    svg_root = attachments / OUTPUT_SUBDIR
    errors = [error for src, dest in pairs for error in _pair_errors(root, src, dest)]

    known = {dest.resolve() for _, dest in pairs}
    if svg_root.is_dir():
        errors.extend(f"{svg.relative_to(root)}: no matching .d2 source; delete it or restore the source" for svg in sorted(svg_root.rglob("*.svg")) if svg.resolve() not in known)

    warnings: list[str] = []
    refs = [ref for note_path in wiki_builders.source_files(root, warnings) for ref in _note_attachment_refs(root, note_path)]
    referenced: dict[str, list[str]] = defaultdict(list)
    for key, ref in refs:
        referenced[ref].append(key)
    errors.extend(f"attachment discovery: {message}" for message in warnings)
    errors.extend(f"{keys[0]}: references missing attachment attachments/{ref}" for ref, keys in sorted(referenced.items()) if not (attachments / ref).is_file())
    errors.extend(f"{dest.relative_to(root)}: not referenced by any note" for _src, dest in pairs if (ref := dest.relative_to(attachments).as_posix()) not in referenced)
    return errors


def main() -> int:
    """Parse arguments, compile diagrams unless --check, then validate."""
    parser = Parser(prog="build_diagrams.py", description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=wiki_builders.REPO_ROOT, help="repository root holding the site bin directory")
    parser.add_argument("--root", type=Path, default=None, help="vault root (default: <repo-root>/docs-vault when present, else <repo-root>)")
    parser.add_argument("--site-dir", type=Path, default=DEFAULT_SITE_DIR, help="site directory relative to --repo-root (default: .web)")
    parser.add_argument("--check", action="store_true", help="only validate, do not compile")
    args = parser.parse_args()

    repo_root: Path = args.repo_root.expanduser().resolve()
    root = wiki_builders.resolve_vault_root(args.root, repo_root)
    pairs = diagram_pairs(root)

    if not args.check:
        code = compile_diagrams(root, pairs, repo_root=repo_root, site_dir=args.site_dir)
        if code != 0:
            return code
        apply_max_widths(pairs)

    errors = check_consistency(root, pairs)
    if errors:
        emit_error("verify", "consistency_errors", f"{len(errors)} consistency error(s)", errors=errors)
        return 1

    emit({"ok": True, "diagrams": len(pairs), "check": bool(args.check)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

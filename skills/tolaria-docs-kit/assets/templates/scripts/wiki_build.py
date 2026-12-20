"""Build a static wiki from the Tolaria vault using a registered renderer target."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import wiki_builders

# Renderer targets come from wiki_builders.BUILDERS; the default is Hugo + Hextra.
TARGETS: dict[str, type[wiki_builders.Builder]] = wiki_builders.BUILDERS
DEFAULT_TARGET = "hugo"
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


def _remove_path(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


def build(root: Path, out: Path, strict: bool, builder: wiki_builders.Builder, repo_root: Path | None = None, clean: bool = True) -> int:
    """Convert the vault with the selected builder and return an exit code."""
    repo_root = root if repo_root is None else repo_root
    warnings: list[str] = []
    notes = wiki_builders.load_notes(root, warnings)
    if not notes:
        emit_error("error", "no_notes", "no notes found")
        return 1

    for note in notes.values():
        note.route = builder.route_for(note.key)

    for note in notes.values():
        note.body, note.linked_keys, note.linked_order = wiki_builders.rewrite_links(note.body, note.key, notes, warnings)

    index_keys = (key for key in notes if key == wiki_builders.ROOT_NOTE or key.endswith("/index"))
    for key in index_keys:
        missing = wiki_builders.required_children(key, notes) - notes[key].linked_keys
        warnings.extend(f"{key}: index does not link child '{child}'" for child in sorted(missing))

    if clean:
        for target in builder.clean_paths(repo_root, extra=(out,)):
            _remove_path(target)
    elif out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    builder.write(notes, out)

    attachments = root / "attachments"
    public = builder.attachment_dir(repo_root)
    if public.exists():
        shutil.rmtree(public)
    if attachments.is_dir():
        public.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(attachments, public)

    if warnings and strict:
        emit_error("verify", "strict_warnings", f"{len(warnings)} warning(s) in strict mode", warnings=warnings, target=builder.NAME)
        return 1
    emit({"ok": True, "target": builder.NAME, "built": len(notes), "out": str(out), "warnings": warnings, "strict": strict, "clean": clean})
    return 0


def main() -> int:
    """Parse command-line arguments and run the conversion."""
    parser = Parser(prog="wiki_build.py", description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=wiki_builders.REPO_ROOT, help="repository root holding the site directory (default: script's parent directory)")
    parser.add_argument("--root", type=Path, default=None, help="vault root (default: <repo-root>/docs-vault when present, else <repo-root>)")
    parser.add_argument("--target", choices=tuple(TARGETS), default=DEFAULT_TARGET, help=f"renderer target to emit (default: {DEFAULT_TARGET}; register more in wiki_builders.BUILDERS)")
    parser.add_argument("--site-dir", type=Path, default=None, help="site directory relative to --repo-root (default: the target's default site directory)")
    parser.add_argument("--out", type=Path, default=None, help="output directory (default: <site-dir>/<target content subdir>)")
    parser.add_argument(
        "--sidebar-order",
        choices=wiki_builders.SIDEBAR_ORDERS,
        default=wiki_builders.DEFAULT_SIDEBAR_ORDER,
        help="default sidebar ordering strategy; index.md frontmatter sidebar_order overrides it per directory",
    )
    parser.add_argument(
        "--sidebar-group-order",
        choices=wiki_builders.SIDEBAR_GROUP_ORDERS,
        default=wiki_builders.DEFAULT_SIDEBAR_GROUP_ORDER,
        help="default directory-vs-page group order; index.md frontmatter sidebar_group_order overrides it per directory",
    )
    parser.add_argument("--strict", action="store_true", help="fail on warnings")
    parser.add_argument(
        "--clean",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="remove previous generated site outputs (content, attachments, public/dist, caches) before building; enabled by default, use --no-clean to keep old outputs",
    )
    args = parser.parse_args()

    repo_root: Path = args.repo_root.expanduser().resolve()
    root = wiki_builders.resolve_vault_root(args.root, repo_root)
    builder = TARGETS[args.target](site_dir=args.site_dir, sidebar_order=args.sidebar_order, sidebar_group_order=args.sidebar_group_order)
    out = args.out or builder.output_dir(repo_root)
    out = out.expanduser().resolve() if out.is_absolute() else (repo_root / out).resolve()
    return build(root, out, args.strict, builder, repo_root=repo_root, clean=args.clean)


if __name__ == "__main__":
    raise SystemExit(main())

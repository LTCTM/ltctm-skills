"""Initialize a Tolaria + Hugo (Hextra) project skeleton (stdlib only; docs or code layout)."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = SKILL_ROOT / "assets" / "templates"
TOKEN_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
SCHEMA_VERSION = 1


@dataclass(frozen=True)
class Plan:
    """Planned file operations before touching disk."""

    writes: tuple[tuple[Path, str], ...]
    copies: tuple[tuple[Path, Path], ...]


class ConflictError(Exception):
    """Raised when target files already exist and --force was not passed."""

    def __init__(self, files: list[Path]) -> None:
        super().__init__("target files already exist")
        self.files = files


def emit(payload: dict[str, object]) -> None:
    print(json.dumps({"schema_version": SCHEMA_VERSION, **payload}, ensure_ascii=True))


def emit_error(kind: str, code: str, message: str, **details: object) -> None:
    payload = {"schema_version": SCHEMA_VERSION, "ok": False, "error": {"kind": kind, "code": code, "message": message, **details}}
    print(json.dumps(payload, ensure_ascii=True), file=sys.stderr)


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        emit_error("usage", "bad_args", message)
        raise SystemExit(2)


def slugify(raw: str) -> str:
    """Turn a directory or display name into a kebab-case project slug."""
    slug = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")
    if not slug:
        raise ValueError(f"cannot derive slug from {raw!r}; pass --name")
    return slug


def render(text: str, context: dict[str, str]) -> str:
    """Replace {{UPPER_SNAKE}} tokens only; Hugo template braces like {{ .Title }} stay intact."""
    missing = {token for token in TOKEN_RE.findall(text) if token not in context}
    if missing:
        raise ValueError(f"missing template token(s): {', '.join(sorted(missing))}")
    return TOKEN_RE.sub(lambda match: context[match.group(1)], text)


def build_context(target: Path, name: str | None, title: str | None, description: str | None, repo_url: str | None, mode: str) -> dict[str, str]:
    project_title = (title or target.name).strip()
    repo_menu = ""
    if repo_url and repo_url.strip():
        url = json.dumps(repo_url.strip(), ensure_ascii=False)
        repo_menu = f"    - name: 仓库\n      weight: 2\n      url: {url}\n      params:\n        icon: github"
    return {
        "PROJECT_NAME": name or slugify(target.name),
        "PROJECT_TITLE": project_title,
        "SITE_DESCRIPTION": (description or f"{project_title} 的文档与知识库。").strip(),
        "DATE": date.today().isoformat(),
        "VAULT_LABEL": "仓库根目录的 Tolaria vault" if mode == "docs" else "docs-vault/ Tolaria 文档库",
        "REPO_MENU": repo_menu,
    }


def _tree_files(source: Path) -> list[Path]:
    ignored = {"__pycache__", ".ruff_cache", ".pytest_cache"}
    return sorted(path for path in source.rglob("*") if path.is_file() and not any(part in ignored for part in path.parts))


def _template_writes(source_dir: Path, dest_dir: Path, context: dict[str, str], renames: dict[str, str] | None = None) -> tuple[list[tuple[Path, str]], list[tuple[Path, Path]]]:
    writes: list[tuple[Path, str]] = []
    copies: list[tuple[Path, Path]] = []
    for src in _tree_files(source_dir):
        rel = src.relative_to(source_dir).as_posix()
        if renames and rel in renames:
            rel = renames[rel]
        is_template = src.name.endswith(".tpl")
        if is_template:
            rel = rel.removesuffix(".tpl")
        dest = dest_dir / rel
        if is_template:
            writes.append((dest, render(src.read_text(encoding="utf-8"), context)))
        else:
            copies.append((src, dest))
    return writes, copies


def plan_project(target: Path, mode: str, context: dict[str, str]) -> Plan:
    """Build the full file plan for mode='docs' (vault at root) or mode='code' (app/ + docs-vault/)."""
    writes, copies = [], []

    def add(source_dir: Path, dest_dir: Path, renames: dict[str, str] | None = None) -> None:
        new_writes, new_copies = _template_writes(source_dir, dest_dir, context, renames)
        writes.extend(new_writes)
        copies.extend(new_copies)

    add(TEMPLATES / "scripts", target / ".scripts")
    add(TEMPLATES / "init_hugo_env", target / ".init_hugo_env")
    add(TEMPLATES / "site", target / ".web", {"gitignore": ".gitignore"})
    add(TEMPLATES / "common", target)

    vault_base = target if mode == "docs" else target / "docs-vault"
    add(TEMPLATES / "vault", vault_base)
    writes.extend([(vault_base / "attachments" / ".gitkeep", ""), (vault_base / "diagrams" / ".gitkeep", "")])

    mode_dir = TEMPLATES / ("mode-docs" if mode == "docs" else "mode-code")
    add(mode_dir, target, {"gitignore": ".gitignore", "project.code-workspace.tpl": f"{context['PROJECT_NAME']}.code-workspace"})
    if mode == "code":
        writes.append((target / "app" / ".gitkeep", ""))

    return Plan(tuple(writes), tuple(copies))


def apply_plan(plan: Plan, force: bool = False) -> list[Path]:
    """Preflight existing destinations, then write rendered files and copy static assets."""
    destinations = [dest for dest, _ in plan.writes] + [dest for _, dest in plan.copies]
    conflicts = [dest for dest in destinations if dest.exists()]
    if conflicts and not force:
        raise ConflictError(conflicts)

    written = []
    for dest, content in plan.writes:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8", newline="\n")
        written.append(dest)
    for src, dest in plan.copies:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        written.append(dest)
    return sorted(written)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(description=__doc__)
    parser.add_argument("target", type=Path, help="target project directory")
    parser.add_argument("--mode", choices=("docs", "code"), required=True, help="docs: vault at repo root; code: app/ + docs-vault/")
    parser.add_argument("--name", default=None, help="kebab-case project name (default: derived from target directory)")
    parser.add_argument("--title", default=None, help="site and home page title (default: directory name)")
    parser.add_argument("--description", default=None, help="site description")
    parser.add_argument("--repo-url", default=None, help="optional repository URL for the navbar link")
    parser.add_argument("--force", action="store_true", help="overwrite existing target files")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    target = args.target.expanduser().resolve()
    try:
        context = build_context(target, args.name, args.title, args.description, args.repo_url, args.mode)
        plan = plan_project(target, args.mode, context)
        written = apply_plan(plan, force=args.force)
    except ConflictError as exc:
        emit_error("conflict", "files_exist", "target files already exist", files=[str(path) for path in exc.files])
        return 1
    except (OSError, ValueError) as exc:
        emit_error("error", "init_failed", str(exc))
        return 1

    emit({"ok": True, "mode": args.mode, "target": str(target), "count": len(written), "files": [str(path) for path in written]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

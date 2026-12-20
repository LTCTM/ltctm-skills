"""Assemble selected SCAFFOLD blocks into one self-contained Python script.

Usage:
  python assemble.py --recipe recipe.json
  python assemble.py --source kit/machine_core.pyfrag --block core.errors --output out.py
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections.abc import Iterable
from pathlib import Path

BEGIN = re.compile(r"^# >>> SCAFFOLD ([a-z0-9_.]+) >>>\s*$")
END = re.compile(r"^# <<< SCAFFOLD ([a-z0-9_.]+) <<<\s*$")
MACHINE_MARKER = "# ===== MACHINE BRANCH ====="
HUMAN_MARKER = "# ===== HUMAN BRANCH ====="
SKILL_ROOT = Path(__file__).resolve().parents[1]
BLOCK_SUFFIX = ".pyfrag"
SCHEMA_VERSION = 1


class ScaffoldError(Exception):
    """Expected failure carrying a short machine code and JSON details."""

    def __init__(self, code: str, message: str, **details: object) -> None:
        super().__init__(message)
        self.code = code
        self.details = details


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


def extract_blocks(path: Path) -> dict[str, str]:
    """Read all SCAFFOLD blocks from one Python file."""
    blocks: dict[str, str] = {}
    current_id: str | None = None
    current: list[str] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.rstrip("\r")
        begin = BEGIN.match(line)
        if begin:
            if current_id is not None:
                raise ScaffoldError("nested_block", f"nested block {begin.group(1)!r} inside {current_id!r} in {path}", block=begin.group(1), outer=current_id, path=str(path))
            current_id = begin.group(1)
            current = []
            continue
        end = END.match(line)
        if end:
            if current_id != end.group(1):
                raise ScaffoldError("mismatched_block", f"mismatched block end {end.group(1)!r} (expected {current_id!r}) in {path}", block=end.group(1), expected=current_id, path=str(path))
            if current_id in blocks:
                raise ScaffoldError("duplicate_block", f"duplicate block {current_id!r} in {path}", block=current_id, path=str(path))
            blocks[current_id] = "\n".join(current).strip("\n")
            current_id = None
            current = []
            continue
        if current_id is not None:
            current.append(line)
    if current_id is not None:
        raise ScaffoldError("unterminated_block", f"unterminated block {current_id!r} in {path}", block=current_id, path=str(path))
    return blocks


def source_candidate(base: Path, item: str) -> Path:
    """Resolve a recipe source entry; entries without extension use .pyfrag."""
    exact = (base / item).resolve()
    if exact.exists() or item.endswith(BLOCK_SUFFIX):
        return exact
    return (base / f"{item}{BLOCK_SUFFIX}").resolve()


def resolve_recipe_source(base: Path, item: str) -> Path:
    path = source_candidate(base, item)
    if not path.exists():
        raise ScaffoldError("source_not_found", f"source not found: {item} (base: {base})", item=item, base=str(base))
    return path


def load_sources(paths: list[Path]) -> tuple[dict[str, str], dict[str, Path]]:
    blocks: dict[str, str] = {}
    origins: dict[str, Path] = {}
    entries = [(path, block_id, content) for path in paths for block_id, content in extract_blocks(path).items()]
    for path, block_id, content in entries:
        if block_id in blocks:
            raise ScaffoldError("duplicate_block", f"duplicate block {block_id!r} in {path} and {origins[block_id]}", block=block_id, path=str(path), previous=str(origins[block_id]))
        blocks[block_id] = content
        origins[block_id] = path
    return blocks, origins


def load_manifest(path: Path | None) -> dict[str, dict]:
    if path is None or not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return dict(data.get("blocks", {}))


def _alias_text(alias: ast.alias) -> str:
    return alias.name + (f" as {alias.asname}" if alias.asname else "")


def _import_parts(nodes: list[ast.stmt]) -> tuple[set[str], dict[str, set[str]]]:
    plain = {_alias_text(alias) for node in nodes if isinstance(node, ast.Import) for alias in node.names}
    froms: dict[str, set[str]] = {}
    for node in (node for node in nodes if isinstance(node, ast.ImportFrom)):
        module = "." * node.level + (node.module or "")
        froms.setdefault(module, set()).update(_alias_text(alias) for alias in node.names)
    return plain, froms


def _split_imports(content: str) -> tuple[list[str], list[str]]:
    """Return top-level import statements (normalized) and the remaining block lines."""
    tree = ast.parse(content)
    lines = content.splitlines()
    nodes = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom)) and not (isinstance(node, ast.ImportFrom) and node.module == "__future__")]
    removed = {line for node in nodes for line in range(node.lineno - 1, node.end_lineno)}
    plain, froms = _import_parts(nodes)
    imports = [f"import {item}" for item in sorted(plain)]
    imports += [f"from {module} import {', '.join(sorted(names))}" for module, names in sorted(froms.items())]
    remaining = [line for index, line in enumerate(lines) if index not in removed]
    return imports, remaining


def _merge_imports(imports: list[str]) -> list[str]:
    """Deduplicate already-normalized imports from all blocks."""
    plain, froms = _import_parts([ast.parse(statement).body[0] for statement in imports])
    merged = [f"import {item}" for item in sorted(plain)]
    standard = [f"from {module} import {', '.join(sorted(names))}" for module, names in sorted(froms.items()) if not module.startswith("_")]
    local = [f"from {module} import {', '.join(sorted(names))}" for module, names in sorted(froms.items()) if module.startswith("_")]
    merged += standard
    if standard and local:
        merged.append("")
    merged += local
    return merged


def _function_local_names(node: ast.FunctionDef | ast.AsyncFunctionDef) -> frozenset[str]:
    arguments = [arg.arg for arg in node.args.args + node.args.posonlyargs + node.args.kwonlyargs]
    arguments += [argument.arg for argument in (node.args.vararg, node.args.kwarg) if argument]
    local = set(arguments)
    local.update(target.id for target in ast.walk(node) if isinstance(target, ast.Name) and isinstance(target.ctx, ast.Store))
    return frozenset(local)


def _used_names(node: ast.AST, shadowed: frozenset[str] = frozenset()) -> set[str]:
    """Collect loaded names, respecting parameters and local assignments in functions."""
    used: set[str] = set()
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            used.update(_used_names(child, shadowed | _function_local_names(child)))
        elif isinstance(child, ast.Name) and isinstance(child.ctx, ast.Load) and child.id not in shadowed:
            used.add(child.id)
        else:
            used.update(_used_names(child, shadowed))
    return used


def _kept_alias(alias: ast.alias, statement: ast.Import | ast.ImportFrom, used: set[str]) -> str | None:
    local = alias.asname or (alias.name if isinstance(statement, ast.ImportFrom) else alias.name.split(".")[0])
    return _alias_text(alias) if alias.name == "*" or local in used else None


def _prune_imports(content: str) -> str:
    """Remove imported names that are not referenced by the remaining module."""
    tree = ast.parse(content)
    used = _used_names(tree)
    statements = [statement for statement in tree.body if isinstance(statement, (ast.Import, ast.ImportFrom)) and not (isinstance(statement, ast.ImportFrom) and statement.module == "__future__")]

    def render_statement(statement: ast.Import | ast.ImportFrom, kept: list[str]) -> str:
        if isinstance(statement, ast.Import):
            return f"import {', '.join(kept)}" if kept else ""
        module = "." * statement.level + (statement.module or "")
        return f"from {module} import {', '.join(kept)}" if kept else ""

    replacements: dict[int, tuple[int, list[str]]] = {}
    for statement in statements:
        kept = [text for alias in statement.names if (text := _kept_alias(alias, statement, used)) is not None]
        line = render_statement(statement, kept)
        replacements[statement.lineno - 1] = (statement.end_lineno, [line] if line else [])
    if not replacements:
        return content
    lines = content.splitlines()
    output: list[str] = []
    index = 0
    while index < len(lines):
        replacement = replacements.get(index)
        if replacement is None:
            output.append(lines[index])
            index += 1
        else:
            end, new_lines = replacement
            output.extend(new_lines)
            index = end
    return re.sub(r"\n{3,}", "\n\n\n", "\n".join(output)).rstrip("\n") + "\n"


def _prune_unused(content: str) -> str:
    """Drop top-level functions/classes that the module's own roots cannot reach."""
    tree = ast.parse(content)
    definitions = {statement.name: (statement, statement.lineno) for statement in tree.body if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    roots = {
        node.id
        for statement in tree.body
        if not isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        for node in ast.walk(statement)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
    }
    needed = set(roots)
    frontier = {name for name in roots if name in definitions}
    while frontier:
        discovered = {
            node.id
            for name in frontier
            for node in ast.walk(definitions[name][0])
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in definitions and node.id not in needed
        }
        needed.update(discovered)
        frontier = discovered
    remove = {
        line
        for name, (node, _line) in definitions.items()
        if name not in needed
        for line in range(min([node.lineno] + [decorator.lineno for decorator in getattr(node, "decorator_list", [])]) - 1, node.end_lineno)
    }
    if not remove:
        return content
    lines = content.splitlines()
    kept = [line for index, line in enumerate(lines) if index not in remove]
    return re.sub(r"\n{3,}", "\n\n\n", "\n".join(kept)).rstrip("\n") + "\n"


def _py_string_literal(text: str) -> str:
    """Render a Python string literal using the same quote preference as ruff format."""
    escaped = json.dumps(text, ensure_ascii=False)
    if '"' in text and "'" not in text:
        return "'" + escaped[1:-1].replace('\\"', '"') + "'"
    return escaped


def _render_embedded_data(base: Path, items: list[str]) -> str:
    """Render recipe embed_data JSON objects as a module-level _EMBEDDED_DATA constant."""
    if not items:
        return ""
    embedded: dict[str, dict] = {}
    for item in items:
        path = (base / item).resolve()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ScaffoldError("embed_data_invalid", f"cannot embed JSON data {item}: {exc}", item=item) from exc
        if not isinstance(data, dict):
            raise ScaffoldError("embed_data_not_object", f"embedded JSON data must be an object: {item}", item=item)
        embedded[path.name] = data
    payload = json.dumps(embedded, ensure_ascii=False, indent=2)
    lines = [f"    {_py_string_literal(line + chr(10))}" for line in payload.splitlines()]
    return "_EMBEDDED_DATA = json.loads(\n" + "\n".join(lines) + "\n)"


def assemble(
    block_ids: list[str],
    sources: list[Path],
    *,
    manifest: dict[str, dict],
    requires: dict[str, list[str]] | None = None,
    header: str = "",
    prune: bool = True,
    generic_sources: Iterable[Path] | None = None,
    embedded_data: str = "",
) -> str:
    blocks, origins = load_sources(sources)
    generic_paths = {path.resolve() for path in generic_sources} if generic_sources is not None else None
    extra = requires or {}

    def needs(block_id: str) -> list[str]:
        info = manifest.get(block_id) or {}
        return list(extra.get(block_id, info.get("requires", [])))

    def branch(block_id: str) -> str:
        info = manifest.get(block_id) or {}
        return str(extra.get(f"{block_id}.branch") or info.get("branch") or "machine")

    missing = [block_id for block_id in block_ids if block_id not in blocks]
    if missing:
        raise ScaffoldError("unknown_blocks", f"unknown blocks: {', '.join(missing)}", blocks=missing)
    selected = set(block_ids)
    absent = {block_id: [dep for dep in needs(block_id) if dep not in selected] for block_id in block_ids}
    first_absent = next(((block_id, deps) for block_id, deps in absent.items() if deps), None)
    if first_absent is not None:
        block_id, deps = first_absent
        raise ScaffoldError("missing_requires", f"block {block_id!r} requires missing blocks: {', '.join(deps)}", block=block_id, requires=deps)
    violation = next(((block_id, dep) for block_id in block_ids for dep in needs(block_id) if block_ids.index(dep) > block_ids.index(block_id)), None)
    if violation is not None:
        block_id, dep = violation
        raise ScaffoldError("dependency_order", f"block {block_id!r} must come after dependency {dep!r}", block=block_id, requires=dep)

    machine = [block_id for block_id in block_ids if branch(block_id) == "machine"]
    human = [block_id for block_id in block_ids if branch(block_id) != "machine"]
    if not machine:
        raise ScaffoldError("no_machine_blocks", "recipe has no machine blocks")

    split = {block_id: _split_imports(blocks[block_id]) for block_id in block_ids}
    all_imports = [item for imports, _remaining in split.values() for item in imports]
    bodies = {block_id: "\n".join(remaining).strip("\n") for block_id, (_imports, remaining) in split.items()}

    lines: list[str] = []
    if header:
        lines.append(header.rstrip("\n"))
        lines.append("")
    lines.append("from __future__ import annotations")
    merged = _merge_imports(all_imports)
    if merged:
        lines.append("")
        lines.extend(merged)
    lines.append("")
    lines.append("")

    def is_generic(block_id: str) -> bool:
        if generic_paths is None:
            return block_id in manifest
        return origins[block_id].resolve() in generic_paths

    def render_blocks(block_ids: list[str]) -> list[str]:
        return [line for block_id in block_ids for line in (f"# --- {'generic' if is_generic(block_id) else 'script'}: {block_id} ---", bodies[block_id], "", "")]

    if embedded_data:
        lines.append(embedded_data)
        lines.append("")
        lines.append("")
    lines.append(MACHINE_MARKER)
    lines.extend(render_blocks(machine))
    lines.append(HUMAN_MARKER)
    lines.extend(render_blocks(human))
    content = "\n".join(lines).rstrip("\n") + "\n"
    return _prune_imports(_prune_unused(content)) if prune else content


def _resolve_manifest(item: str | None) -> Path | None:
    """Resolve the manifest relative to the skill root."""
    if not item:
        return None
    return (SKILL_ROOT / item).resolve()


def run_recipe(recipe_path: Path) -> list[Path]:
    base = recipe_path.parent
    recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
    # skill_sources are relative to the skill installation; project sources are relative to the recipe.
    skill_sources = [resolve_recipe_source(SKILL_ROOT, item) for item in recipe.get("skill_sources", [])]
    sources = skill_sources + [resolve_recipe_source(base, item) for item in recipe.get("sources", [])]
    manifest = load_manifest(_resolve_manifest(recipe.get("manifest")))
    content = assemble(
        list(recipe.get("blocks", [])),
        sources,
        manifest=manifest,
        requires=dict(recipe.get("requires", {})),
        header=str(recipe.get("header", "")),
        prune=bool(recipe.get("prune", True)),
        generic_sources=skill_sources,
        embedded_data=_render_embedded_data(base, list(recipe.get("embed_data", []))),
    )
    return [_write_output((base / item).resolve(), content) for item in recipe.get("outputs", [])]


def _write_output(target: Path, content: str) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")
    return target


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(description="Assemble SCAFFOLD blocks into a self-contained script.")
    parser.add_argument("--recipe", type=Path, help="JSON recipe with sources, blocks, and outputs.")
    parser.add_argument("--source", type=Path, action="append", default=[], help="Block source file (repeatable).")
    parser.add_argument("--block", action="append", default=[], help="Block id to include, in assembly order (repeatable).")
    parser.add_argument("--manifest", type=Path, help="Optional SCAFFOLD manifest for branch and dependency checks.")
    parser.add_argument("--header", default="", help="Optional header text placed before the future import.")
    parser.add_argument("--output", type=Path, help="Output path for single-file mode.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.recipe and (args.block or args.source or args.output):
        parser.error("--recipe cannot be combined with --source/--block/--output")
    if not args.recipe and not args.output:
        parser.error("--output is required without --recipe")
    try:
        if args.recipe:
            outputs = run_recipe(args.recipe.resolve())
        else:
            content = assemble(args.block, [path.resolve() for path in args.source], manifest=load_manifest(args.manifest), header=args.header)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(content, encoding="utf-8", newline="\n")
            outputs = [args.output]
    except ScaffoldError as exc:
        emit_error("error", exc.code, str(exc), **exc.details)
        return 1
    except (OSError, ValueError) as exc:
        emit_error("error", "io_error", str(exc))
        return 1
    emit({"ok": True, "outputs": [str(path) for path in outputs]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

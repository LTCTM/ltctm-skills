"""Shared parsing, discovery, link helpers, and target builders for the wiki build."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from itertools import chain
from pathlib import Path
from typing import Protocol

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_VAULT_DIR = "docs-vault"
ROOT_NOTE = "README"
CONTENT_DIR = "docs"
TYPES_DIR = "types"  # Tolaria note type definitions: _icon / _color feed the site title badge

WIKILINK_RE = re.compile(r"\[\[([^\]\n]+?)\]\]")
CODE_RE = re.compile(r"(```.*?```|~~~.*?~~~|`[^`\n]*`)", re.DOTALL)
ATTACHMENT_RE = re.compile(r"\]\(attachments/([^)]+)\)")
FRONTMATTER_RE = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*\n?", re.DOTALL)
H1_RE = re.compile(r"(?m)^#\s+(.+?)\s*$")
ORDER_PREFIX_RE = re.compile(r"^\d+-")  # 旧文件名数字前缀（01-xxx）的剥离规则；仅兼容存量，不再是排序约定

# 侧边栏排序策略：目录 index.md 的 sidebar_order 可覆盖全站默认（--sidebar-order）
SIDEBAR_ORDERS = ("links", "links-interleaved", "weight", "title", "date-desc", "date-asc", "filename")
DEFAULT_SIDEBAR_ORDER = "links"
SIDEBAR_GROUP_ORDERS = ("auto", "dirs-first", "pages-first")
DEFAULT_SIDEBAR_GROUP_ORDER = "auto"

# Static site generators own these keys. A Tolaria note must not carry them.
# 注意：weight 允许作者显式指定；sidebar_order 由转换器消费，不进入 SITE_ONLY_KEYS。
SITE_ONLY_KEYS = {
    "title",
    "description",
    "sidebar",
    "slug",
    "draft",
    "lastModified",
    "lastmod",
    "layout",
    "cascade",
    "menu",
    "seo",
    "search",
    "pagination",
    "hidden",
    "noindex",
    "authors",
    "changelog",
    "deprecated",
}


# --- Notes and parsing -------------------------------------------------------


@dataclass
class Note:
    """One parsed Markdown note, ready for link conversion and rendering."""

    key: str
    path: Path
    title: str
    body: str
    description: str = ""
    lead_quote: str = ""
    last_modified: str | None = None
    route: str = "/"
    note_type: str = ""
    type_icon: str = ""
    type_color: str = ""
    weight: int | None = None
    sidebar_order: str = ""
    sidebar_group_order: str = ""
    linked_keys: set[str] = field(default_factory=set)
    linked_order: list[str] = field(default_factory=list)


def parse_date(value: object) -> str | None:
    """Normalize a frontmatter date value into an ISO date string."""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        return value.strip() or None
    return None


def clean_inline(text: str) -> str:
    """Strip Markdown decoration from a short inline summary."""
    text = WIKILINK_RE.sub(lambda m: m.group(1).split("|", 1)[1] if "|" in m.group(1) else m.group(1).rsplit("/", 1)[-1], text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[*_`~]", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def take_description(body: str) -> tuple[str, str, str]:
    """Take the first blockquote as the description, keeping it in the body for display.

    Returns the full text (for renderers that use the lead quote as page intro),
    the meta-length version (240 chars, for meta tags), and the body.
    """
    lines = body.splitlines(keepends=True)
    first = next((index for index, line in enumerate(lines) if line.strip()), len(lines))
    if first == len(lines) or not lines[first].lstrip().startswith(">"):
        return "", "", body.lstrip("\n")

    end = next((index for index in range(first, len(lines)) if not lines[index].lstrip().startswith(">")), len(lines))
    block = "".join(lines[first:end])
    full = clean_inline("\n".join(line.lstrip("> ").rstrip() for line in block.splitlines()))
    short = full if len(full) <= 240 else full[:239].rstrip() + "…"
    return full, short, body.lstrip("\n")


def strip_leading_blockquote(body: str) -> str:
    """Drop the leading blockquote that a renderer shows as the page lead instead of body text."""
    stripped = re.sub(r"\A(?:[ \t]*>[^\n]*\n?|[ \t]*\n)+", "", body, count=1)
    return stripped or body


def split_frontmatter(text: str, key: str, warnings: list[str]) -> tuple[dict[str, object], str]:
    """Split YAML frontmatter from a note body and report site-only keys."""
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}, text

    meta: dict[str, object] = {}
    try:
        parsed = yaml.safe_load(match.group(1)) or {}
        if isinstance(parsed, dict):
            meta = parsed
        else:
            warnings.append(f"{key}: frontmatter is not a mapping, ignored")
    except yaml.YAMLError as exc:
        warnings.append(f"{key}: invalid YAML frontmatter: {exc}")

    warnings.extend(f"{key}: drop site-only frontmatter key '{name}'" for name in sorted(SITE_ONLY_KEYS.intersection(meta)))
    return meta, text[match.end() :]


def first_heading_outside_code(text: str) -> re.Match[str] | None:
    """Return the first H1 that is not inside a code span or fenced block."""
    spans = [(match.start(), match.end()) for match in CODE_RE.finditer(text)]
    return next((heading for heading in H1_RE.finditer(text) if not any(start <= heading.start() < end for start, end in spans)), None)


def extract_title(body: str, key: str, warnings: list[str]) -> tuple[str | None, str]:
    """Remove the first H1 outside code from a body and return it as the page title."""
    heading = first_heading_outside_code(body)
    if not heading:
        return None, body

    title = heading.group(1).strip()
    body = (body[: heading.start()] + body[heading.end() :]).lstrip("\n")
    if first_heading_outside_code(body):
        warnings.append(f"{key}: more than one H1 remains in body")
    return title, body


def dump_frontmatter(data: dict[str, object]) -> str:
    """Render a YAML frontmatter block from generator-specific fields."""
    body = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=1000).strip()
    return f"---\n{body}\n---\n\n"


def parse_note(path: Path, key: str, warnings: list[str]) -> Note:
    """Parse one source Markdown file into a Note without choosing a target route."""
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    meta, body = split_frontmatter(text, key, warnings)
    title, body = extract_title(body, key, warnings)
    if title is None:
        title = str(meta.get("title") or key.rsplit("/", 1)[-1])
        warnings.append(f"{key}: no H1, using '{title}' as title")

    lead_quote, description, body = take_description(body)
    note_type = str(meta.get("type") or "").strip()
    weight = _parse_weight(meta.get("weight"), key, warnings)
    sidebar_order = _parse_index_choice(meta.get("sidebar_order"), key, SIDEBAR_ORDERS, "sidebar_order", warnings)
    group_order = _parse_index_choice(meta.get("sidebar_group_order"), key, SIDEBAR_GROUP_ORDERS, "sidebar_group_order", warnings)
    return Note(
        key=key,
        path=path,
        title=title,
        body=body,
        description=description,
        lead_quote=lead_quote,
        last_modified=parse_date(meta.get("date")),
        note_type=note_type,
        weight=weight,
        sidebar_order=sidebar_order,
        sidebar_group_order=group_order,
    )


def _parse_weight(raw: object, key: str, warnings: list[str]) -> int | None:
    """Accept an explicit integer sidebar weight; reject bools and non-integers."""
    if raw is None:
        return None
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw
    warnings.append(f"{key}: invalid weight {raw!r}, expected an integer")
    return None


def _parse_index_choice(raw: object, key: str, allowed: tuple[str, ...], field_name: str, warnings: list[str]) -> str:
    """Validate a per-directory ordering override declared on README or index pages."""
    value = str(raw or "").strip()
    if not value:
        return ""
    if value not in allowed:
        warnings.append(f"{key}: unknown {field_name} '{value}' (expected one of {', '.join(allowed)})")
        return ""
    if key != ROOT_NOTE and not key.endswith("/index"):
        warnings.append(f"{key}: {field_name} only takes effect on README or index pages")
    return value


def _note_type_style(path: Path) -> tuple[str, tuple[str, str]] | None:
    meta, body = split_frontmatter(path.read_text(encoding="utf-8"), path.name, [])
    heading = first_heading_outside_code(body)
    icon = str(meta.get("_icon") or "").strip()
    color = str(meta.get("_color") or "").strip()
    if not (icon or color):
        return None
    name = heading.group(1).strip() if heading else path.stem.title()
    return name, (icon, color)


def load_note_types(root: Path) -> dict[str, tuple[str, str]]:
    """Read types/*.md into {type name: (icon, color)} so pages can show their type badge."""
    return dict(entry for path in (root / TYPES_DIR).glob("*.md") if (entry := _note_type_style(path)) is not None)


def resolve_vault_root(root: Path | None = None, repo_root: Path = REPO_ROOT) -> Path:
    """Resolve the vault root: explicit path, else <repo>/docs-vault when present, else repo root."""
    if root is not None:
        return root.expanduser().resolve()
    nested = repo_root / DEFAULT_VAULT_DIR
    return nested.resolve() if nested.is_dir() else repo_root.resolve()


def source_files(root: Path, warnings: list[str]) -> list[Path]:
    """Discover README and every Markdown file under top-level content blocks."""
    content_root = root / CONTENT_DIR
    blocks = sorted(path.parent for path in content_root.glob("*/index.md") if not path.parent.name.startswith("."))
    if not blocks:
        warnings.append(f"no content blocks found: add {CONTENT_DIR}/<block>/index.md")

    discovered = chain.from_iterable(sorted(block.rglob("*.md")) for block in blocks)
    nested = (path for path in discovered if not any(part.startswith(".") for part in path.relative_to(root).parts))
    return list(chain([root / f"{ROOT_NOTE}.md"], nested))


def _is_meta_note(path: Path) -> bool:
    """Return True for reserved type: Meta notes (internal project docs, never published)."""
    match = FRONTMATTER_RE.match(path.read_text(encoding="utf-8").replace("\r\n", "\n"))
    if not match:
        return False
    try:
        meta = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError:
        return False
    return isinstance(meta, dict) and str(meta.get("type") or "").strip() == "Meta"


def load_notes(root: Path, warnings: list[str]) -> dict[str, Note]:
    """Load every publishable source file, keyed by vault-relative path (type: Meta notes are skipped)."""
    types = load_note_types(root)
    paths = source_files(root, warnings)
    warnings.extend(f"missing source file: {path.relative_to(root)}" for path in paths if not path.exists())
    notes: dict[str, Note] = {}
    for path in (path for path in paths if path.exists()):
        if _is_meta_note(path):
            continue
        key = path.relative_to(root).with_suffix("").as_posix()
        note = parse_note(path, key, warnings)
        note.type_icon, note.type_color = types.get(note.note_type, (note.type_icon, note.type_color))
        notes[key] = note
    return notes


# --- Links -------------------------------------------------------------------


class NoteLike(Protocol):
    """The note surface the link layer needs to build a URL."""

    title: str
    route: str


def parent_of(key: str) -> str:
    """Return the parent directory key for a note key."""
    return key.rsplit("/", 1)[0] if "/" in key else ""


def resolve_target(target: str, current_key: str, notes: Mapping[str, NoteLike]) -> tuple[str | None, str]:
    """Resolve a wikilink target to a note key and optional anchor."""
    raw = target.strip()
    if not raw:
        return None, ""

    path_part, _, anchor = raw.partition("#")
    path_part = re.sub(r"^(?:\./)+", "", path_part.strip().replace("\\", "/")).lstrip("/")
    path_part = path_part.removesuffix(".md")

    if path_part in notes:
        return path_part, anchor
    index_key = f"{path_part}/index"
    if index_key in notes:
        return index_key, anchor

    basename = path_part.rsplit("/", 1)[-1]
    if "/" in path_part or not basename:
        return None, anchor

    matches = [key for key in notes if key.rsplit("/", 1)[-1] == basename]
    same_parent = [key for key in matches if parent_of(key) == parent_of(current_key)]
    title_matches = [key for key, note in notes.items() if note.title == path_part]
    matched = next((candidates[0] for candidates in (matches, same_parent, title_matches) if len(candidates) == 1), None)
    return (matched, anchor) if matched is not None else (None, anchor)


def rewrite_links(text: str, current_key: str, notes: Mapping[str, NoteLike], warnings: list[str]) -> tuple[str, set[str], list[str]]:
    """Convert wikilinks outside code spans and collect their link order."""
    linked: set[str] = set()
    order: list[str] = []

    def replace(segment: str) -> str:
        def one(match: re.Match[str]) -> str:
            raw = match.group(1)
            target, _, label = raw.partition("|")
            key, anchor = resolve_target(target, current_key, notes)
            if key is None:
                fallback = label.strip() or target.strip().rsplit("/", 1)[-1]
                warnings.append(f"{current_key}: unresolved wikilink [[{raw}]]")
                return fallback

            if key not in linked:
                order.append(key)
            linked.add(key)
            display = label.strip() or notes[key].title
            url = f"{notes[key].route}#{anchor}" if anchor else notes[key].route
            return f"[{display}]({url})"

        return ATTACHMENT_RE.sub(r"](/attachments/\1)", WIKILINK_RE.sub(one, segment))

    parts = CODE_RE.split(text)
    converted = [replace(part) if index % 2 == 0 else part for index, part in enumerate(parts)]
    return "".join(converted), linked, order


def required_children(index_key: str, notes: Mapping[str, NoteLike]) -> set[str]:
    """Return the child pages an index page must link directly."""
    base = parent_of(index_key)

    def in_scope(key: str) -> bool:
        if key == index_key:
            return False
        return key.startswith(base + "/") if base else key != ROOT_NOTE

    def needs_link(key: str) -> bool:
        if base:
            relative = key[len(base) + 1 :]
            child_dir_prefix = base
        else:
            relative = key.removeprefix(f"{CONTENT_DIR}/")
            # at the vault root the content root itself is transparent: group children by block
            child_dir_prefix = CONTENT_DIR if relative != key else ""
        if "/" not in relative:
            return True
        child = relative.split("/", 1)[0]
        child_dir = f"{child_dir_prefix}/{child}" if child_dir_prefix else child
        child_index = f"{child_dir}/index"
        return child_index not in notes or key == child_index

    return {key for key in notes if in_scope(key) and needs_link(key)}


# --- Sidebar ordering --------------------------------------------------------


def natural_key(text: str) -> tuple[object, ...]:
    """Split digit runs so numbered titles and filenames sort naturally (2 before 10)."""
    return tuple(int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", text))


def content_tree(notes: Mapping[str, Note]) -> dict[str, tuple[list[str], list[str]]]:
    """Map each content directory to its direct (section index keys, page keys).

    Sections are keyed by '<dir>/index' even when that index.md does not exist yet,
    so index-less subdirectories still take part in their parent's ordering.
    """
    children: dict[str, tuple[list[str], list[str]]] = {}

    def bucket(directory: str) -> tuple[list[str], list[str]]:
        return children.setdefault(directory, ([], []))

    bucket("")
    for key in (key for key in notes if key != ROOT_NOTE):
        relative = key.removeprefix(f"{CONTENT_DIR}/")
        parts = relative.split("/")
        for depth in range(1, len(parts)):
            parent = CONTENT_DIR if depth == 1 else f"{CONTENT_DIR}/{'/'.join(parts[: depth - 1])}"
            section = f"{CONTENT_DIR}/{'/'.join(parts[:depth])}/index"
            dirs, _ = bucket(parent)
            if section not in dirs:
                dirs.append(section)
            bucket(f"{CONTENT_DIR}/{'/'.join(parts[:depth])}")
        if not key.endswith("/index"):
            parent = key.rsplit("/", 1)[0] if "/" in key else ""
            bucket(parent)[1].append(key)
    return children


def _title_of(key: str, notes: Mapping[str, Note]) -> str:
    note = notes.get(key)
    return note.title if note is not None else key.removesuffix("/index").rsplit("/", 1)[-1]


def _date_ordinal(value: str | None) -> int:
    if not value:
        return 0
    try:
        return date.fromisoformat(value).toordinal()
    except ValueError:
        return 0


def _index_note(parent: str, notes: Mapping[str, Note]) -> Note | None:
    index_key = ROOT_NOTE if parent in ("", CONTENT_DIR) else f"{parent}/index"
    return notes.get(index_key)


def resolve_sidebar_order(parent: str, notes: Mapping[str, Note], default_order: str = DEFAULT_SIDEBAR_ORDER) -> str:
    """Return the effective sidebar strategy for one directory."""
    index_note = _index_note(parent, notes)
    return (index_note.sidebar_order if index_note else "") or default_order


def resolve_group_order(parent: str, notes: Mapping[str, Note], default_group_order: str = DEFAULT_SIDEBAR_GROUP_ORDER) -> str:
    """Return the effective directory-vs-page group order for one directory."""
    index_note = _index_note(parent, notes)
    return (index_note.sidebar_group_order if index_note else "") or default_group_order


def order_children(
    parent: str, dirs: list[str], pages: list[str], notes: Mapping[str, Note], default_order: str = DEFAULT_SIDEBAR_ORDER, default_group_order: str = DEFAULT_SIDEBAR_GROUP_ORDER
) -> list[str]:
    """Order one directory's direct children according to its index page's sidebar settings."""
    index_note = _index_note(parent, notes)
    strategy = resolve_sidebar_order(parent, notes, default_order)
    group_order = resolve_group_order(parent, notes, default_group_order)
    order = index_note.linked_order if index_note else []
    positions = {key: position for position, key in enumerate(order)}
    unlinked = len(positions)

    def pos(key: str) -> int:
        return positions.get(key, unlinked)

    def group_rank(key: str) -> int:
        """Tie-breaker between a section and a page when not strictly interleaved by distinct link positions."""
        if group_order == "pages-first":
            return 1 if key in dirs else 0
        return 0 if key in dirs else 1

    def weight_key(key: str) -> tuple[object, ...]:
        note = notes.get(key)
        weight = note.weight if note else None
        return (weight is None, weight if weight is not None else 0, group_rank(key), natural_key(key))

    def date_key(key: str) -> tuple[object, ...]:
        note = notes.get(key)
        modified = note.last_modified if note else None
        ordinal = _date_ordinal(modified)
        return (modified is None, -ordinal if strategy == "date-desc" else ordinal, natural_key(_title_of(key, notes)), group_rank(key), natural_key(key))

    if strategy == "links-interleaved":
        return sorted([*dirs, *pages], key=lambda k: (pos(k), group_rank(k), natural_key(k)))
    if strategy == "weight":
        return sorted([*dirs, *pages], key=weight_key)
    if strategy == "title":
        return sorted([*dirs, *pages], key=lambda k: (natural_key(_title_of(k, notes)), group_rank(k), natural_key(k)))
    if strategy in ("date-desc", "date-asc"):
        return sorted([*dirs, *pages], key=date_key)
    if strategy == "filename":
        return sorted([*dirs, *pages], key=lambda k: (natural_key(k.rsplit("/", 1)[-1]), group_rank(k), natural_key(k)))

    # 默认 links：目录与普通页面各自成组，组内按 index.md 链接顺序；
    # 组间 auto 按两组最靠前链接位置（平手目录组在前），也可固定 dirs-first / pages-first。
    dir_keys = sorted(dirs, key=lambda k: (pos(k), natural_key(k)))
    page_keys = sorted(pages, key=lambda k: (pos(k), natural_key(k)))
    non_empty = [(block, 0 if block is dir_keys else 1) for block in (dir_keys, page_keys) if block]
    if group_order == "dirs-first":
        blocks = [block for block, _ in sorted(non_empty, key=lambda item: item[1])]
    elif group_order == "pages-first":
        blocks = [block for block, _ in sorted(non_empty, key=lambda item: -item[1])]
    else:
        blocks = [block for block, _ in sorted(non_empty, key=lambda item: (min(pos(k) for k in item[0]), item[1]))]
    return [key for block in blocks for key in block]


# --- Builders ----------------------------------------------------------------


class Builder:
    """Base class for a static site renderer target.

    Subclasses declare NAME, DEFAULT_SITE_DIR, CONTENT_SUBDIR, ATTACHMENT_SUBDIR,
    CLEAN_SUBDIRS, INDEX_BASENAME, DATE_KEY and TRAILING_SLASH, then optionally override
    key_path, route_for, output_path, metadata, render, prepare or finish. Register a
    subclass with @register_builder to expose it through wiki_build.py --target.
    """

    NAME = ""
    DEFAULT_SITE_DIR: Path
    CONTENT_SUBDIR = "content"
    ATTACHMENT_SUBDIR = "static/attachments"
    # Generated site subdirectories (relative to site_dir) removed by the default clean build.
    CLEAN_SUBDIRS: tuple[str, ...] = ()

    INDEX_BASENAME = "index.md"
    DATE_KEY = "lastmod"
    TRAILING_SLASH = False

    def __init__(self, site_dir: Path | None = None, sidebar_order: str = DEFAULT_SIDEBAR_ORDER, sidebar_group_order: str = DEFAULT_SIDEBAR_GROUP_ORDER) -> None:
        if sidebar_order not in SIDEBAR_ORDERS:
            raise ValueError(f"unknown sidebar_order '{sidebar_order}'; expected one of {', '.join(SIDEBAR_ORDERS)}")
        if sidebar_group_order not in SIDEBAR_GROUP_ORDERS:
            raise ValueError(f"unknown sidebar_group_order '{sidebar_group_order}'; expected one of {', '.join(SIDEBAR_GROUP_ORDERS)}")
        self.site_dir = site_dir if site_dir is not None else self.DEFAULT_SITE_DIR
        self.sidebar_order = sidebar_order
        self.sidebar_group_order = sidebar_group_order

    def output_dir(self, repo_root: Path) -> Path:
        """Return the default content output directory under the repository root."""
        return repo_root / self.site_dir / self.CONTENT_SUBDIR

    def attachment_dir(self, repo_root: Path) -> Path:
        """Return the public attachments directory under the repository root."""
        return repo_root / self.site_dir / self.ATTACHMENT_SUBDIR

    def clean_paths(self, repo_root: Path, extra: tuple[Path, ...] = ()) -> tuple[Path, ...]:
        """Return generated build outputs removed before rebuilding (default clean build)."""
        site_root = repo_root / self.site_dir
        paths = [self.output_dir(repo_root), self.attachment_dir(repo_root), *(site_root / name for name in self.CLEAN_SUBDIRS), *extra]
        return tuple(dict.fromkeys(paths))

    def key_path(self, key: str) -> str:
        """Map a vault key to the path used in routes and output files."""
        prefix = f"{CONTENT_DIR}/"
        return key.removeprefix(prefix)

    def route_for(self, key: str) -> str:
        """Return the canonical URL for a note key."""
        key = self.key_path(key)
        if key == ROOT_NOTE:
            return "/"
        if key.endswith("/index"):
            parent = key.removesuffix("/index")
            route = f"/{parent}" if parent else "/"
        else:
            route = f"/{key}"
        if route != "/" and self.TRAILING_SLASH:
            route = f"{route}/"
        return route

    def output_path(self, key: str) -> Path:
        """Map a note key to its output file below the content directory."""
        key = self.key_path(key)
        if key == ROOT_NOTE:
            return Path(self.INDEX_BASENAME)
        if key.endswith("/index"):
            parent = key.removesuffix("/index")
            return Path(parent) / self.INDEX_BASENAME if parent else Path(self.INDEX_BASENAME)
        return Path(f"{key}.md")

    def metadata(self, note: Note) -> dict[str, object]:
        """Build generator-neutral frontmatter fields for one note."""
        data: dict[str, object] = {"title": note.title}
        if note.description:
            data["description"] = note.description
        if note.last_modified:
            try:
                data[self.DATE_KEY] = date.fromisoformat(note.last_modified)
            except ValueError:
                data[self.DATE_KEY] = note.last_modified
        return data

    def frontmatter(self, note: Note) -> str:
        """Render the frontmatter block for one note."""
        return dump_frontmatter(self.metadata(note))

    def render(self, note: Note) -> str:
        """Render one complete output page."""
        return self.frontmatter(note) + note.body.rstrip() + "\n"

    def prepare(self, notes: Mapping[str, Note]) -> None:
        """Prepare cross-page state before rendering."""

    def finish(self, notes: Mapping[str, Note], out: Path) -> None:
        """Write target-specific files after the pages."""

    def write(self, notes: Mapping[str, Note], out: Path) -> None:
        """Write every note, then run the target-specific finish hook."""
        self.prepare(notes)
        for note in notes.values():
            destination = out / self.output_path(note.key)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(self.render(note), encoding="utf-8", newline="\n")
        self.finish(notes, out)


# --- Renderer registry -------------------------------------------------------

BUILDERS: dict[str, type[Builder]] = {}


def register_builder(cls: type[Builder]) -> type[Builder]:
    """Register a Builder subclass by NAME so wiki_build.py --target can select it."""
    if not cls.NAME:
        raise ValueError("builder class must define a non-empty NAME")
    BUILDERS[cls.NAME] = cls
    return cls


@register_builder
class HugoBuilder(Builder):
    """Render the vault as a Hugo content tree for Hextra."""

    NAME = "hugo"
    DEFAULT_SITE_DIR = Path(".web")
    CLEAN_SUBDIRS = ("public", "resources")
    INDEX_BASENAME = "_index.md"
    TRAILING_SLASH = True

    def __init__(self, site_dir: Path | None = None, sidebar_order: str = DEFAULT_SIDEBAR_ORDER, sidebar_group_order: str = DEFAULT_SIDEBAR_GROUP_ORDER) -> None:
        super().__init__(site_dir, sidebar_order, sidebar_group_order)
        self.weights: dict[str, int] = {}

    def key_path(self, key: str) -> str:
        """Strip the content root and numeric prefixes so Hugo URLs stay stable when filenames carry numeric prefixes."""
        key = super().key_path(key)
        return "/".join(ORDER_PREFIX_RE.sub("", part, count=1) for part in key.split("/"))

    def page_weights(self, notes: dict[str, Note]) -> dict[str, int]:
        """Assign Hextra sidebar weights.

        In links / links-interleaved / weight modes an explicit frontmatter weight pins the page
        and auto ranks skip used values. In title / date-* / filename modes the chosen strategy
        owns the whole directory and assigns sequential ranks 1..N.
        """
        weights = {ROOT_NOTE: 1}
        for parent, (dirs, pages) in content_tree(notes).items():
            strategy = resolve_sidebar_order(parent, notes, self.sidebar_order)
            ordered = order_children(parent, dirs, pages, notes, self.sidebar_order, self.sidebar_group_order)
            if strategy in ("title", "date-desc", "date-asc", "filename"):
                weights.update({key: rank for rank, key in enumerate(ordered, start=1)})
                continue
            used = {notes[k].weight for k in ordered if k in notes and notes[k].weight is not None}
            next_rank = 1
            for key in ordered:
                explicit = notes[key].weight if key in notes else None
                if explicit is not None:
                    weights[key] = explicit
                    continue
                while next_rank in used:
                    next_rank += 1
                weights[key] = next_rank
                next_rank += 1
        return weights

    def prepare(self, notes: dict[str, Note]) -> None:
        """Compute weights once so every page can look up its own position."""
        self.weights = self.page_weights(notes)

    def metadata(self, note: Note) -> dict[str, object]:
        """Add Hextra docs layout fields; the home page keeps its own type."""
        data = super().metadata(note)
        data["weight"] = self.weights.get(note.key, note.weight if note.weight is not None else 1)
        if note.key == ROOT_NOTE:
            data["cascade"] = {"type": "docs"}
        else:
            data["type"] = "docs"
        params: dict[str, object] = {"noteType": note.note_type}
        if note.type_icon:
            params["noteIcon"] = note.type_icon
        if note.type_color:
            params["noteColor"] = note.type_color
        if note.note_type:
            data["params"] = params
        return data

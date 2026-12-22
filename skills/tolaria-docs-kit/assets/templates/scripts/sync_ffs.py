"""Build FreeFileSync 14-compatible XML configs and launchers from gitignore-style rules (local side; uses lxml)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from lxml import etree
from lxml.builder import E
from sync_bundle import IgnoreSource, gitignore_sources, read_resource

XML_FORMAT_SYNC_CFG = "23"
COMPARE_VARIANTS = {"content": "Content", "time-size": "TimeAndSize", "size": "Size"}
SYNC_VARIANTS = ("update", "mirror", "two-way")
DELETION_POLICIES = {"recycle-bin": "RecycleBin", "permanent": "Permanent", "versioning": "Versioning"}
DIRECTION_BY_DIFF = {
    "update": {"LeftOnly": "right", "LeftNewer": "right", "RightNewer": "none", "RightOnly": "none"},
    "mirror": {"LeftOnly": "right", "LeftNewer": "right", "RightNewer": "right", "RightOnly": "right"},
}
TWO_WAY_DIRECTIONS = {"Left": {"Create": "right", "Update": "right", "Delete": "right"}, "Right": {"Create": "left", "Update": "left", "Delete": "left"}}


@dataclass(frozen=True)
class FfsFilterSet:
    positive_excludes: tuple[str, ...]
    negated_includes: tuple[str, ...]
    hard_excludes: tuple[str, ...]
    warnings: tuple[str, ...]
    gitignore_sources: tuple[IgnoreSource, ...]


def strip_unescaped_trailing_spaces(line: str) -> str:
    stripped = line.rstrip(" ")
    if stripped == line:
        return line
    backslashes = len(stripped) - len(stripped.rstrip("\\"))
    return stripped if backslashes % 2 == 0 else line[: len(stripped) + 1]


def translate_gitignore_pattern(raw_line: str, prefix: str = "") -> str | None:
    """Translate one positive .gitignore line into a FreeFileSync filter phrase, or None if unsupported."""
    raw = strip_unescaped_trailing_spaces(raw_line.rstrip("\r\n"))
    if not raw or raw.startswith(("#", "!")) or "|" in raw or ";" in raw:
        return None
    dir_only = raw.endswith("/") and not raw.endswith("\\/")
    body = raw[:-1] if dir_only else raw
    if body.startswith("/"):
        anchored, body = True, body.lstrip("/")
    elif body.startswith("**/"):
        anchored, body = False, re.sub(r"^(?:\*\*/)+", "", body)
    else:
        anchored = "/" in body
    body = body.replace("\\", "/")
    if body.endswith("/**"):
        body, dir_only = body[:-3], True
    body = body.replace("/**/", "/*/").replace("**", "*").replace("/", "\\")
    body = re.sub(r"\\{2,}", r"\\", body).strip("\\")
    if not body:
        return None
    clean_prefix = prefix.strip("/").replace("/", "\\")
    if clean_prefix:
        body, anchored = f"{clean_prefix}\\{body}", True
    trailing = "\\" if dir_only else ""
    return f"\\{body}{trailing}" if anchored else f"*\\{body}{trailing}"


@dataclass(frozen=True)
class _RuleLine:
    raw: str
    stripped: str
    negated: bool
    unsupported: bool


def _parse_rule_lines(lines: Iterable[str]) -> list[_RuleLine]:
    return [_RuleLine(raw, stripped, stripped.startswith("!"), "|" in stripped or ";" in stripped) for raw in lines if (stripped := raw.strip()) and not stripped.startswith("#")]


def _rule_phrases(rules: list[_RuleLine], *, prefix: str, allow_negation: bool) -> tuple[list[str], list[str], list[str], bool]:
    translated = [(rule, translate_gitignore_pattern(rule.stripped[1:] if rule.negated else rule.raw, prefix)) for rule in rules]
    first_positive = next((index for index, (rule, phrase) in enumerate(translated) if phrase and not rule.negated), len(translated))
    negation_allowed = allow_negation or first_positive < len(translated)
    excludes = [phrase for rule, phrase in translated if phrase and not rule.negated and not rule.unsupported]
    includes = [phrase for index, (rule, phrase) in enumerate(translated) if phrase and rule.negated and not rule.unsupported and (allow_negation or index > first_positive)]
    warnings = [
        f"FreeFileSync filter cannot express separator in: {rule.stripped}"
        for index, (rule, phrase) in enumerate(translated)
        if rule.unsupported and (not rule.negated or (phrase and (allow_negation or index > first_positive)))
    ]
    return excludes, includes, warnings, negation_allowed


def collect_ffs_filters_from_lines(lines: Iterable[str]) -> tuple[list[str], list[str], list[str]]:
    excludes, includes, warnings, _ = _rule_phrases(_parse_rule_lines(lines), prefix="", allow_negation=False)
    return list(dict.fromkeys(excludes)), list(dict.fromkeys(includes)), list(dict.fromkeys(warnings))


def collect_ffs_filters(repo_root: Path, exclude_lines: Iterable[str], protect_lines: Iterable[str]) -> FfsFilterSet:
    sources = tuple(gitignore_sources(repo_root))
    excludes: list[str] = []
    includes: list[str] = []
    warnings: list[str] = []
    allow_negation = False
    for source in sources:
        source_excludes, source_includes, source_warnings, allow_negation = _rule_phrases(_parse_rule_lines(source.lines), prefix=source.base, allow_negation=allow_negation)
        excludes.extend(source_excludes)
        includes.extend(source_includes)
        warnings.extend(source_warnings)
    # .syncignore / 配置 exclude 规则同样支持 ! 反选（如白名单模式）：
    # 正规则进第一 Pair 的 Exclude，反选规则进第二条 Pair 的 Include。
    extra_excludes, extra_includes, extra_warnings, allow_negation = _rule_phrases(_parse_rule_lines(exclude_lines), prefix="", allow_negation=allow_negation)
    excludes.extend(extra_excludes)
    includes.extend(extra_includes)
    warnings.extend(extra_warnings)
    warnings.extend(
        f"FreeFileSync cannot express negated protect rule (!); use positive protect patterns only: {rule.stripped}"
        for rule in _parse_rule_lines(protect_lines)
        if rule.negated
    )
    hard_excludes = list(dict.fromkeys(phrase for line in protect_lines for phrase in collect_ffs_filters_from_lines([line])[0]))
    hard_excludes = ["sync.ffs_db", "sync.ffs_lock", *hard_excludes]
    return FfsFilterSet(
        positive_excludes=tuple(dict.fromkeys(excludes)),
        negated_includes=tuple(dict.fromkeys(includes)),
        hard_excludes=tuple(dict.fromkeys(hard_excludes)),
        warnings=tuple(dict.fromkeys(warnings)),
        gitignore_sources=sources,
    )


# ===== Declarative XML construction with lxml.builder.E =====


def _items_node(tag: str, items: Iterable[str]) -> etree._Element:
    return getattr(E, tag)(*(E.Item(item) for item in items))


def _filter_node(include_items: Iterable[str], exclude_items: Iterable[str]) -> etree._Element:
    return E.Filter(_items_node("Include", include_items), _items_node("Exclude", exclude_items), E.SizeMin("0", Unit="None"), E.SizeMax("0", Unit="None"), E.TimeSpan("0", Type="None"))


def _pair_node(left: str, right: str, local_filter: etree._Element | None = None) -> etree._Element:
    return E.Pair(E.Left(left), E.Right(right), *((local_filter,) if local_filter is not None else ()))


def _direction_node(sync_variant: str) -> etree._Element:
    changes = E.Changes(*(getattr(E, side)(**attrs) for side, attrs in TWO_WAY_DIRECTIONS.items()))
    differences = E.Differences(**DIRECTION_BY_DIFF.get(sync_variant, DIRECTION_BY_DIFF["update"]))
    return changes if sync_variant == "two-way" else differences


def _batch_node() -> etree._Element:
    return E.Batch(E.ProgressDialog(Minimized="true", AutoClose="true"), E.ErrorDialog("Cancel"), E.PostSyncAction("None"))


def build_ffs_xml(
    *,
    xml_type: str,
    project: str,
    sync_variant: str = "update",
    compare: str = "content",
    deletion_policy: str = "recycle-bin",
    versioning_folder: str = "",
    positive_excludes: Iterable[str],
    negated_includes: Iterable[str],
    hard_excludes: Iterable[str],
    left: str = "%SYNC_LEFT%",
    right: str = "%SYNC_RIGHT%",
    post_sync_command: str = "",
    post_sync_condition: str = "Completion",
) -> str:
    """Render a FreeFileSync 14-compatible .ffs_gui/.ffs_batch XML document using lxml."""
    hard = [item for item in hard_excludes if item]
    positive = [item for item in positive_excludes if item]
    negated = [item for item in negated_includes if item]
    global_excludes = hard if negated else [*hard, *positive]
    pairs = (_pair_node(left, right, _filter_node(["*"], positive)), _pair_node(left, right, _filter_node(negated, []))) if negated else (_pair_node(left, right),)
    root = E.FreeFileSync(
        E.Notes(f"Generated by tolaria-docs-kit sync_build.py for {project} ({sync_variant})"),
        E.Compare(E.Variant(COMPARE_VARIANTS.get(compare, compare)), E.Symlinks("Exclude"), E.IgnoreTimeShift()),
        E.Synchronize(
            _direction_node(sync_variant),
            E.DeletionPolicy(DELETION_POLICIES.get(deletion_policy, deletion_policy)),
            E.VersioningFolder(*((versioning_folder,) if versioning_folder else ()), Style="Replace"),
        ),
        _filter_node(["*"], global_excludes),
        E.FolderPairs(*pairs),
        E.Errors(Ignore="false", Retry="0", Delay="5"),
        E.PostSyncCommand(*((post_sync_command,) if post_sync_command else ()), Condition=post_sync_condition),
        E.LogFolder(),
        E.EmailNotification(Condition="Always"),
        E.GridViewType("Action"),
        *((_batch_node(),) if xml_type == "BATCH" else ()),
        XmlType=xml_type,
        XmlFormat=XML_FORMAT_SYNC_CFG,
    )
    etree.indent(root, space="    ")
    body = etree.tostring(root, encoding="unicode", pretty_print=True).rstrip("\n")
    return f'<?xml version="1.0" encoding="utf-8"?>\n{body}\n'


# ===== FreeFileSync config bundle (xml + launchers + README) =====


def _fill_template(template: str, values: dict[str, str]) -> str:
    out = template
    for key, value in values.items():
        out = out.replace("{{" + key + "}}", value)
    return out


def write_ffs_bundle(
    out_dir: Path,
    *,
    project: str,
    sync_variant: str,
    compare: str,
    deletion_policy: str,
    versioning_folder: str,
    positive_excludes: Iterable[str],
    negated_includes: Iterable[str],
    hard_excludes: Iterable[str],
    protected: Iterable[str],
    post_sync_command: str,
    left: str = "%SYNC_LEFT%",
    right: str = "%SYNC_RIGHT%",
    write_launchers: bool = True,
    archive_name: str = "",
) -> dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    gui_name = f"{project}.ffs_gui"
    batch_name = f"{project}.ffs_batch"
    common = {
        "project": project,
        "sync_variant": sync_variant,
        "compare": compare,
        "deletion_policy": deletion_policy,
        "versioning_folder": versioning_folder,
        "positive_excludes": positive_excludes,
        "negated_includes": negated_includes,
        "hard_excludes": hard_excludes,
        "left": left,
        "right": right,
        "post_sync_command": post_sync_command,
    }
    (out_dir / gui_name).write_text(build_ffs_xml(xml_type="GUI", **common), encoding="utf-8", newline="\n")
    (out_dir / batch_name).write_text(build_ffs_xml(xml_type="BATCH", **common), encoding="utf-8", newline="\n")

    protected_list = ", ".join(f"`{item}`" for item in protected) or "（无）"
    readme = _fill_template(
        read_resource("SYNC-README.md.template"),
        {
            "PROJECT_NAME": project,
            "FFS_GUI_FILE": gui_name,
            "FFS_BATCH_FILE": batch_name,
            "SYNC_VARIANT": sync_variant,
            "PROTECTED_LIST": protected_list,
            "POST_SYNC": post_sync_command or "（未配置）",
            "ARCHIVE_NAME": archive_name or f"{project}-sync.tar.gz",
        },
    )
    (out_dir / "SYNC-README.md").write_text(readme, encoding="utf-8", newline="\n")
    written: dict[str, str] = {"gui": gui_name, "batch": batch_name, "readme": "SYNC-README.md"}
    if write_launchers:
        values = {"FFS_GUI_FILE": gui_name, "FFS_BATCH_FILE": batch_name}
        (out_dir / "apply-sync.cmd").write_text(_fill_template(read_resource("apply-sync.cmd.template"), values), encoding="utf-8", newline="\r\n")
        (out_dir / "apply-sync.sh").write_text(_fill_template(read_resource("apply-sync.sh.template"), values), encoding="utf-8", newline="\n")
        written |= {"launcher_cmd": "apply-sync.cmd", "launcher_sh": "apply-sync.sh"}
    return written

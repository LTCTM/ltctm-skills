"""Portable sync bundle engine (also packaged as sync_build.pyz with pathspec embedded)."""

from __future__ import annotations

import argparse
import inspect
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from itertools import chain
from pathlib import Path

from pathspec import GitIgnoreSpec

SCHEMA_VERSION = 1
ASSET_DIR = "assets"
PYZ_NAME = "sync_build.pyz"
PAYLOAD_MANIFEST = ".sync-payload.json"
FILES_MANIFEST = ".sync-build-files"
PROTECT_MANIFEST = ".sync-build-protect"
PROTECT_FILENAME = ".syncprotect"
INTERNAL_NAMES = frozenset({FILES_MANIFEST, PROTECT_MANIFEST, PAYLOAD_MANIFEST, "sync.ffs_db", "sync.ffs_lock"})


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


class BundleError(ValueError):
    """Invalid payload, unsafe path, or file-system failure while applying a bundle."""


# ===== .gitignore syntax matching (pathspec GitIgnoreSpec) =====


@dataclass(frozen=True)
class IgnoreRuleSet:
    spec: GitIgnoreSpec

    @classmethod
    def from_lines(cls, lines: Iterable[str]) -> IgnoreRuleSet:
        return cls(GitIgnoreSpec.from_lines(lines))

    def match(self, rel_path: str, is_dir: bool = False) -> bool | None:
        target = f"{rel_path}/" if is_dir else rel_path
        return self.spec.check_file(target).include

    def matches(self, rel_path: str, is_dir: bool = False) -> bool:
        return bool(self.match(rel_path, is_dir=is_dir))

    @property
    def has_negations(self) -> bool:
        return any(not pattern.include for pattern in self.spec.patterns)


def parse_ignore_lines(text: str) -> IgnoreRuleSet:
    return IgnoreRuleSet.from_lines(text.splitlines())


def read_lines(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []


# ===== .gitignore tree (single traversal shared by source collection and filters) =====


@dataclass(frozen=True)
class IgnoreSource:
    base: str
    lines: tuple[str, ...]
    rules: IgnoreRuleSet


def _sorted_entries(directory: Path) -> list[os.DirEntry[str]]:
    try:
        return sorted(os.scandir(directory), key=lambda entry: entry.name)
    except OSError:
        return []


def _root_source(repo_root: Path) -> IgnoreSource:
    lines = (*read_lines(repo_root / ".git" / "info" / "exclude"), *read_lines(repo_root / ".gitignore"))
    return IgnoreSource("", lines, IgnoreRuleSet.from_lines(lines))


def _join_rel(prefix: str, name: str) -> str:
    return f"{prefix}/{name}" if prefix else name


def stack_matches(stack: Iterable[tuple[str, IgnoreRuleSet]], rel: str, is_dir: bool = False) -> bool:
    matched = [result for base, rules in stack if not base or rel == base or rel.startswith(f"{base}/") if (result := rules.match(rel[len(base) + 1 :] if base else rel, is_dir=is_dir)) is not None]
    return bool(matched and matched[-1])


def _ignore_source_for(path: Path, base: str) -> IgnoreSource | None:
    if not path.is_file():
        return None
    lines = tuple(read_lines(path))
    return IgnoreSource(base, lines, IgnoreRuleSet.from_lines(lines))


@dataclass(frozen=True)
class IgnoreTree:
    """Traverse a repository once, honoring root/nested .gitignore and .git/info/exclude."""

    repo_root: Path
    sources: tuple[IgnoreSource, ...] = field(init=False)
    _by_base: dict[str, IgnoreSource] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        root = _root_source(self.repo_root)
        collected = [root]
        self._scan_sources(self.repo_root, "", (root,), collected)
        object.__setattr__(self, "sources", tuple(collected))
        object.__setattr__(self, "_by_base", {source.base: source for source in collected})

    @staticmethod
    def _subdirs(directory: Path, prefix: str) -> list[tuple[os.DirEntry[str], str]]:
        return [(entry, _join_rel(prefix, entry.name)) for entry in _sorted_entries(directory) if (prefix or entry.name != ".git") and entry.is_dir(follow_symlinks=False)]

    def _scan_sources(self, directory: Path, prefix: str, active: tuple[IgnoreSource, ...], collected: list[IgnoreSource]) -> None:
        rule_stack = tuple((source.base, source.rules) for source in active)
        has_negations = any(source.rules.has_negations for source in active)
        for entry, rel in self._subdirs(directory, prefix):
            if not has_negations and stack_matches(rule_stack, rel, is_dir=True):
                continue
            path = Path(entry.path)
            source = _ignore_source_for(path / ".gitignore", rel)
            collected.extend((source,) if source is not None else ())
            self._scan_sources(path, rel, (*active, source) if source is not None else active, collected)

    def _child_stack(self, rel: str, stack: tuple[tuple[str, IgnoreRuleSet], ...]) -> tuple[tuple[str, IgnoreRuleSet], ...]:
        return (*stack, (rel, self._by_base[rel].rules)) if rel in self._by_base else stack

    def _skip_dir(self, rel: str, stack: tuple[tuple[str, IgnoreRuleSet], ...]) -> bool:
        local_stack = self._child_stack(rel, stack)
        return not any(rules.has_negations for _, rules in local_stack) and stack_matches(local_stack, rel, is_dir=True)

    def _walk_files(self, directory: Path, prefix: str, stack: tuple[tuple[str, IgnoreRuleSet], ...]) -> list[str]:
        entries = [entry for entry in _sorted_entries(directory) if prefix or entry.name != ".git"]
        file_hits = [rel for entry in entries if not entry.is_dir(follow_symlinks=False) if not stack_matches(stack, (rel := _join_rel(prefix, entry.name)))]
        subdir_hits = [
            self._walk_files(Path(entry.path), rel, self._child_stack(rel, stack))
            for entry in entries
            if entry.is_dir(follow_symlinks=False) and not self._skip_dir(rel := _join_rel(prefix, entry.name), stack)
        ]
        return [*file_hits, *chain.from_iterable(subdir_hits)]

    def files(self) -> list[str]:
        root_stack = ((self.sources[0].base, self.sources[0].rules),)
        return self._walk_files(self.repo_root, "", root_stack)


def gitignore_sources(repo_root: Path) -> list[IgnoreSource]:
    return list(IgnoreTree(repo_root).sources)


def load_ignore_stack(repo_root: Path) -> tuple[tuple[str, IgnoreRuleSet], ...]:
    return tuple((source.base, source.rules) for source in IgnoreTree(repo_root).sources)


# ===== candidate file collection =====


def validate_rel_path(rel: str) -> str:
    parts = rel.split("/")
    valid = bool(rel) and not any(ch in rel for ch in "\\\n\r\0") and not rel.startswith("/") and not Path(rel).drive and parts[0] != ".git" and all(part not in ("", ".", "..") for part in parts)
    if not valid:
        raise BundleError(f"unsafe relative path: {rel!r}")
    return rel


def git_candidates(repo_root: Path) -> list[str] | None:
    git = shutil.which("git")
    if git is None:
        return None
    probe = subprocess.run([git, "-C", str(repo_root), "rev-parse", "--is-inside-work-tree"], capture_output=True, check=False)
    if probe.returncode != 0 or probe.stdout.strip() != b"true":
        return None
    proc = subprocess.run([git, "-C", str(repo_root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, check=False)
    if proc.returncode != 0:
        return None
    return [item for item in proc.stdout.decode("utf-8", errors="surrogateescape").split("\0") if item]


def walk_candidates(repo_root: Path) -> list[str]:
    return IgnoreTree(repo_root).files()


def collect_candidates(repo_root: Path, use_git: bool = True) -> tuple[list[str], bool]:
    candidates = git_candidates(repo_root) if use_git else None
    using_git = candidates is not None
    raw = candidates if candidates is not None else walk_candidates(repo_root)
    validated = {validate_rel_path(rel) for rel in raw if rel not in INTERNAL_NAMES}
    return sorted(validated), using_git


# ===== assets embedded in .pyz or stored beside the script =====


def _archive_candidates() -> list[Path]:
    candidates = (Path(sys.argv[0]).resolve(), Path(__file__).resolve())
    return list(dict.fromkeys(path for path in candidates if path.is_file()))


def _read_zip_resource(archive: Path, name: str) -> str | None:
    if not zipfile.is_zipfile(archive):
        return None
    try:
        with zipfile.ZipFile(archive) as bundle:
            return bundle.read(f"{ASSET_DIR}/{name}").decode("utf-8")
    except (OSError, KeyError):
        return None


def read_resource(name: str) -> str:
    """Read a UTF-8 asset from the running .pyz archive or the script's assets/ directory."""
    text = next((found for archive in _archive_candidates() if (found := _read_zip_resource(archive, name)) is not None), None)
    if text is not None:
        return text
    local = Path(__file__).resolve().parent / ASSET_DIR / name
    if local.is_file():
        return local.read_text(encoding="utf-8")
    raise BundleError(f"missing sync asset: {name}")


def _zip_resource_names(archive: Path) -> list[str]:
    if not zipfile.is_zipfile(archive):
        return []
    try:
        with zipfile.ZipFile(archive) as bundle:
            return [item.filename.split("/", 1)[1] for item in bundle.infolist() if item.filename.startswith(f"{ASSET_DIR}/") and not item.is_dir()]
    except (OSError, KeyError):
        return []


def resource_names() -> list[str]:
    names = next((found for archive in _archive_candidates() if (found := _zip_resource_names(archive))), [])
    if names:
        return sorted(names)
    local_dir = Path(__file__).resolve().parent / ASSET_DIR
    if local_dir.is_dir():
        return sorted(path.name for path in local_dir.iterdir() if path.is_file())
    raise BundleError("missing sync assets directory")


def manifest_text(lines: Iterable[str]) -> str:
    return "".join(f"{line}\n" for line in lines)


# ===== payload application (shared by SSH remote and --mode apply) =====


def _as_strings(value: object) -> tuple[str, ...]:
    return tuple(str(item) for item in value if isinstance(item, str)) if isinstance(value, list) else ()


def _as_paths(value: object) -> tuple[str, ...]:
    return tuple(validate_rel_path(item) for item in value if isinstance(item, str)) if isinstance(value, list) else ()


@dataclass(frozen=True)
class BundlePayload:
    files: tuple[str, ...]
    protected: tuple[str, ...]
    delete: tuple[str, ...]
    project: str
    sync_variant: str
    compare: str
    deletion_policy: str
    build_command: str
    gitignore: tuple[tuple[str, tuple[str, ...]], ...]
    exclude_lines: tuple[str, ...]
    protect_lines: tuple[str, ...]

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> BundlePayload:
        rules = data.get("rules") if isinstance(data.get("rules"), dict) else {}
        gitignore_entries = rules.get("gitignore") if isinstance(rules.get("gitignore"), list) else []
        gitignore = tuple((str(entry.get("base", "")), _as_strings(entry.get("lines"))) for entry in gitignore_entries if isinstance(entry, dict))
        return cls(
            files=_as_paths(data.get("files")),
            protected=_as_paths(data.get("protected")),
            delete=_as_paths(data.get("delete")),
            project=str(data.get("project", "")),
            sync_variant=str(data.get("sync_variant", "update")),
            compare=str(data.get("compare", "content")),
            deletion_policy=str(data.get("deletion_policy", "recycle-bin")),
            build_command=str(data.get("build_command", "")),
            gitignore=gitignore,
            exclude_lines=_as_strings(rules.get("exclude")),
            protect_lines=_as_strings(rules.get("protect")),
        )

    @classmethod
    def load(cls, path: Path) -> BundlePayload:
        if not path.is_file():
            raise BundleError(f"missing {PAYLOAD_MANIFEST} in bundle: {path.parent}")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise BundleError(f"invalid {PAYLOAD_MANIFEST}: {exc}") from exc
        if not isinstance(data, dict):
            raise BundleError(f"invalid {PAYLOAD_MANIFEST}: expected JSON object")
        return cls.from_dict(data)


@dataclass(frozen=True)
class ApplyPlan:
    new_files: tuple[str, ...]
    to_copy: tuple[str, ...]
    stale: tuple[str, ...]
    skipped_protected: tuple[str, ...]
    protected_union: tuple[str, ...]


def _iter_walk_entries(root: Path) -> Iterator[str]:
    for dirpath, dirnames, filenames in os.walk(root):
        directory = Path(dirpath)
        rel_dir = directory.relative_to(root).as_posix()
        prefix = "" if rel_dir == "." else f"{rel_dir}/"
        if rel_dir == ".":
            dirnames[:] = [name for name in dirnames if name != ".git"]
        symlink_dirs = [name for name in dirnames if (directory / name).is_symlink()]
        dirnames[:] = [name for name in dirnames if name not in symlink_dirs]
        yield from (f"{prefix}{name}" for name in (*filenames, *symlink_dirs))


def walk_all_files(root: Path) -> list[str]:
    return sorted(_iter_walk_entries(root)) if root.is_dir() else []


@dataclass(frozen=True)
class _StaleFilter:
    keep: frozenset[str]
    protected: frozenset[str]
    ignore_stack: tuple[tuple[str, IgnoreRuleSet], ...]
    exclude_rules: IgnoreRuleSet
    protect_rules: IgnoreRuleSet

    def blocks(self, rel: str) -> bool:
        return any(
            (
                not rel,
                rel in self.keep,
                rel in self.protected,
                rel in INTERNAL_NAMES,
                rel == ".git",
                rel.startswith(".git/"),
                stack_matches(self.ignore_stack, rel),
                self.exclude_rules.matches(rel),
                self.protect_rules.matches(rel),
            )
        )


def compute_stale_files(
    root: Path,
    keep_files: Iterable[str],
    *,
    ignore_stack: tuple[tuple[str, IgnoreRuleSet], ...],
    exclude_rules: IgnoreRuleSet,
    protect_rules: IgnoreRuleSet,
    extra_protected: Iterable[str] = (),
    candidate_files: Iterable[str] | None = None,
) -> list[str]:
    """Compute target-only files that Mirror mode should delete (never touches ignored/protected paths)."""
    candidates = list(candidate_files) if candidate_files is not None else walk_all_files(root)
    stale_filter = _StaleFilter(frozenset(keep_files), frozenset(extra_protected), ignore_stack, exclude_rules, protect_rules)
    return sorted(rel for rel in candidates if not stale_filter.blocks(rel))


def _remove_path(target: Path) -> bool:
    if target.is_dir() and not target.is_symlink():
        shutil.rmtree(target)
        return True
    if target.exists() or target.is_symlink():
        target.unlink()
        return True
    return False


def _copy_entry(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    _remove_path(dst)
    if src.is_symlink():
        os.symlink(os.readlink(src), dst)
    else:
        shutil.copy2(src, dst)


def _prune_empty_parents(path: Path, stop: Path) -> None:
    directory = path.parent
    while directory != stop and directory != directory.parent and stop in directory.parents:
        try:
            directory.rmdir()
        except OSError:
            break
        directory = directory.parent


def _remove_stale_file(dest: Path, rel: str) -> None:
    target = dest / validate_rel_path(rel)
    try:
        if _remove_path(target):
            _prune_empty_parents(target, dest)
    except OSError as exc:
        raise BundleError(f"failed to delete stale file {rel}: {exc}") from exc


def _delete_stale(dest: Path, stale: Iterable[str]) -> None:
    for rel in stale:
        _remove_stale_file(dest, rel)


def _plan_apply(bundle_dir: Path, dest: Path, payload: BundlePayload, mirror: bool) -> ApplyPlan:
    ignore_stack = tuple((base, IgnoreRuleSet.from_lines(lines)) for base, lines in payload.gitignore)
    exclude_rules = IgnoreRuleSet.from_lines(payload.exclude_lines)
    protect_rules = IgnoreRuleSet.from_lines((*payload.protect_lines, *read_lines(dest / PROTECT_FILENAME)))
    files_dir = bundle_dir / "files"
    new_files = tuple(rel for rel in payload.files if (files_dir / rel).is_file() or (files_dir / rel).is_symlink())
    if not new_files:
        raise BundleError("bundle contains no source files to apply")

    old_manifest = tuple(line for line in read_lines(dest / FILES_MANIFEST) if line.strip())
    old_protected = tuple(line for line in read_lines(dest / PROTECT_MANIFEST) if line.strip())
    protected_union = tuple(sorted({*payload.protected, *old_protected}))
    protected_set = set(protected_union)

    def is_protected(rel: str) -> bool:
        return rel in protected_set or protect_rules.matches(rel)

    skipped_protected = tuple(sorted(rel for rel in new_files if is_protected(rel) and ((dest / rel).exists() or (dest / rel).is_symlink())))
    skipped_set = set(skipped_protected)
    new_set = set(new_files)
    manifest_stale = {rel for rel in (*old_manifest, *payload.delete) if rel not in new_set and not is_protected(rel)}
    mirror_stale = set(compute_stale_files(dest, new_files, ignore_stack=ignore_stack, exclude_rules=exclude_rules, protect_rules=protect_rules, extra_protected=protected_union)) if mirror else set()
    stale = tuple(sorted(rel for rel in manifest_stale | mirror_stale if rel not in skipped_set and not is_protected(rel)))
    return ApplyPlan(new_files=new_files, to_copy=tuple(rel for rel in new_files if rel not in skipped_set), stale=stale, skipped_protected=skipped_protected, protected_union=protected_union)


def apply_bundle(bundle_dir: Path, dest: Path, *, mirror: bool = False, dry_run: bool = False) -> dict[str, object]:
    """Apply an extracted sync bundle (files/ + .sync-payload.json) onto dest with protect + optional mirror semantics."""
    payload = BundlePayload.load(bundle_dir / PAYLOAD_MANIFEST)
    plan = _plan_apply(bundle_dir, dest, payload, mirror)
    summary: dict[str, object] = {"files": len(plan.new_files), "written": len(plan.to_copy), "deleted": list(plan.stale), "skipped_protected": list(plan.skipped_protected), "mirror": mirror}
    if dry_run:
        return summary
    dest.mkdir(parents=True, exist_ok=True)
    _delete_stale(dest, plan.stale)
    files_dir = bundle_dir / "files"
    for rel in plan.to_copy:
        _copy_entry(files_dir / rel, dest / rel)
    (dest / FILES_MANIFEST).write_text(manifest_text(plan.new_files), encoding="utf-8", newline="\n")
    (dest / PROTECT_MANIFEST).write_text(manifest_text(plan.protected_union), encoding="utf-8", newline="\n")
    return summary


# ===== archive extraction and CLI modes =====


# Python 3.12+ supports the safe tarfile extraction filter; on 3.11 archives are self-generated/trusted.
_UNPACK_OPTIONS: dict[str, str] = {"filter": "data"} if "filter" in inspect.signature(shutil.unpack_archive).parameters else {}


def _unpack_format(archive: Path) -> str | None:
    name = archive.name.lower()
    if zipfile.is_zipfile(archive) and not name.endswith(".zip"):
        return "zip"
    if tarfile.is_tarfile(archive) and name.endswith(".zip"):
        return "gztar"
    return None


def extract_archive(archive: Path, out_dir: Path) -> None:
    try:
        shutil.unpack_archive(str(archive), str(out_dir), format=_unpack_format(archive), **_UNPACK_OPTIONS)
    except (shutil.ReadError, OSError, tarfile.TarError, zipfile.BadZipFile, ValueError) as exc:
        raise BundleError(f"unsupported or invalid archive: {archive}: {exc}") from exc


def run_apply(args: argparse.Namespace) -> int:
    if args.archive is None or args.dest is None:
        emit_error("error", "config_invalid", "--mode apply requires --archive PATH and --dest PATH")
        return 1
    archive = args.archive.expanduser().resolve()
    if not archive.is_file():
        emit_error("error", "config_invalid", f"archive does not exist: {archive}")
        return 1
    dest = args.dest.expanduser().resolve()
    try:
        with tempfile.TemporaryDirectory(prefix="sync-apply-") as tmp:
            bundle_dir = Path(tmp)
            extract_archive(archive, bundle_dir)
            payload_path = bundle_dir / PAYLOAD_MANIFEST
            raw = json.loads(payload_path.read_text(encoding="utf-8")) if payload_path.is_file() else {}
            mirror = bool(args.mirror or (isinstance(raw, dict) and raw.get("sync_variant") == "mirror"))
            summary = apply_bundle(bundle_dir, dest, mirror=mirror, dry_run=args.dry_run)
    except (BundleError, OSError, tarfile.TarError, zipfile.BadZipFile, ValueError) as exc:
        emit_error("error", "apply_failed", str(exc))
        return 1

    build_result: str | None = None
    if args.cmd and not args.dry_run:
        proc = subprocess.run(args.cmd, shell=True, cwd=dest, check=False)
        if proc.returncode != 0:
            emit_error("error", "build_failed", f"command exited with code {proc.returncode}", exit_code=proc.returncode)
            return 1
        build_result = args.cmd
    emit({"ok": True, "mode": "apply", "dry_run": args.dry_run, "dest": str(dest), "build": build_result, **summary})
    return 0


def run_apply_bundle(args: argparse.Namespace) -> int:
    if args.bundle is None or args.dest is None:
        emit_error("error", "config_invalid", "--mode apply-bundle requires --bundle DIR and --dest PATH")
        return 1
    try:
        summary = apply_bundle(args.bundle.expanduser().resolve(), args.dest.expanduser().resolve(), mirror=args.mirror, dry_run=args.dry_run)
    except (BundleError, OSError, ValueError) as exc:
        emit_error("error", "apply_failed", str(exc))
        return 1
    emit({"ok": True, "mode": "apply-bundle", "dry_run": args.dry_run, "dest": str(args.dest.expanduser().resolve()), **summary})
    return 0


def _write_resource(out_dir: Path, name: str) -> None:
    (out_dir / name).write_text(read_resource(name), encoding="utf-8", newline="\n")


def run_extract_resources(args: argparse.Namespace) -> int:
    out_dir = (args.out or Path(".")).expanduser().resolve()
    try:
        names = resource_names()
        out_dir.mkdir(parents=True, exist_ok=True)
        for name in names:
            _write_resource(out_dir, name)
        written = [str(out_dir / name) for name in names]
    except (BundleError, OSError) as exc:
        emit_error("error", "extract_failed", str(exc))
        return 1
    emit({"ok": True, "mode": "extract-resources", "out": str(out_dir), "count": len(written), "files": written})
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(description=__doc__)
    parser.add_argument("--mode", choices=("apply", "apply-bundle", "extract-resources"), default="apply", help="operation mode (default: apply)")
    parser.add_argument("--archive", type=Path, default=None, help="archive file to apply (--mode apply)")
    parser.add_argument("--dest", type=Path, default=None, help="target directory (--mode apply / apply-bundle)")
    parser.add_argument("--bundle", type=Path, default=None, help="extracted bundle directory (--mode apply-bundle)")
    parser.add_argument("--out", type=Path, default=None, help="output directory (--mode extract-resources)")
    parser.add_argument("--mirror", action="store_true", help="delete target-only files not excluded/protected by bundle rules")
    parser.add_argument("--cmd", default=None, help="optional build command to run in --dest after applying (--mode apply)")
    parser.add_argument("--dry-run", action="store_true", help="print the apply plan JSON without touching files")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handlers = {"apply-bundle": run_apply_bundle, "extract-resources": run_extract_resources}
    return handlers.get(args.mode, run_apply)(args)


if __name__ == "__main__":
    sys.exit(main())

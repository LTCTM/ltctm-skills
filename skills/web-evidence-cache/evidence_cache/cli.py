"""Argument parser and entry point."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .commands import cmd_attempt, cmd_delete, cmd_export, cmd_fetch, cmd_import, cmd_init, cmd_query
from .store import PAGE_KINDS, SCHEMA_VERSION, SOURCE_KINDS, CacheError, SqliteError, default_db_path, report

_UNSET = object()
QUERY_VIEWS = ("page", "pages", "summary", "stats", "hosts")
FETCH_SOURCES = ("github", "npm", "pypi")


@dataclass(frozen=True)
class Flag:
    """One command-line flag; `name` without a leading dash is positional."""

    name: str
    type_: type | None = None
    action: str | None = None
    choices: tuple[str, ...] = ()
    default: object = _UNSET
    dest: str | None = None
    required: bool = False
    help: str = ""

    def apply(self, sub_parser: argparse.ArgumentParser) -> None:
        kwargs: dict[str, object] = {"help": self.help}
        if self.type_ is not None:
            kwargs["type"] = self.type_
        if self.action is not None:
            kwargs["action"] = self.action
        if self.choices:
            kwargs["choices"] = self.choices
        if self.dest is not None:
            kwargs["dest"] = self.dest
        if self.default is not _UNSET:
            kwargs["default"] = self.default
        if self.required:
            kwargs["required"] = True
        sub_parser.add_argument(self.name, **kwargs)


@dataclass(frozen=True)
class Command:
    """One subcommand; every group in `needs` requires at least one flag."""

    name: str
    help: str
    handler: Callable[[argparse.Namespace], int]
    flags: tuple[Flag, ...] = ()
    needs: tuple[tuple[str, ...], ...] = ()


COMMANDS: tuple[Command, ...] = (
    Command("init", "create tables and indexes (idempotent)", cmd_init),
    Command(
        "import",
        "import one .md file, a directory, or stdin ('-')",
        cmd_import,
        flags=(
            Flag("path", help=".md file, directory, or - for stdin"),
            Flag("--archive", action="store_true", help="move imported files to <db dir>/imported"),
            Flag("--archive-dir", type_=Path, help="override the archive directory"),
        ),
    ),
    Command(
        "export",
        "export records as the same Markdown shape",
        cmd_export,
        flags=(
            Flag("--url", help="full URL; export one record to stdout as Markdown"),
            Flag("--subject", help="only this subject (substring match)"),
            Flag("--output", type_=Path, dest="output", help="target directory for multi-record export"),
        ),
    ),
    Command(
        "query",
        "read records, summaries, stats, or host health",
        cmd_query,
        flags=(
            Flag("--view", choices=QUERY_VIEWS, required=True, help="page | pages | summary | stats | hosts"),
            Flag("--url", help="full URL (page view or exact pages filter)"),
            Flag("--id", type_=int, help="record id (page view or exact pages filter)"),
            Flag("--subject", help="subject filter (substring match)"),
            Flag("--host", help="exact host"),
            Flag("--source-kind", choices=SOURCE_KINDS, help="filter by source kind"),
            Flag("--page-kind", choices=PAGE_KINDS, help="filter by page kind"),
            Flag("--search", help="substring over title/summary/content/fact key/value"),
            Flag("--stale-days", type_=int, help="pages view: only records older than N days"),
            Flag("--limit", type_=int, default=50, help="max records or hosts returned (default: 50)"),
            Flag("--failing", action="store_true", help="hosts view: only hosts with a failure streak"),
            Flag("--blocked", action="store_true", help="hosts view: only hosts past the retry threshold"),
            Flag("--threshold", type_=int, default=3, help="hosts view: consecutive failures that count as blocked (default: 3)"),
            Flag("--days", type_=int, default=7, help="hosts view: blocked window in days (default: 7)"),
        ),
    ),
    Command(
        "delete",
        "delete records (needs --yes)",
        cmd_delete,
        flags=(
            Flag("--url", help="full URL"),
            Flag("--subject", help="exact subject name"),
            Flag("--yes", action="store_true", help="confirm deletion"),
        ),
        needs=(("url", "subject"),),
    ),
    Command(
        "attempt",
        "record a fetch attempt for a host; optionally store policy and selectors",
        cmd_attempt,
        flags=(
            Flag("--url", help="URL you tried"),
            Flag("--host", help="host alone, if there was no URL"),
            Flag("--fail", action="store_true", help="mark the attempt as failed"),
            Flag("--error", help="short error: timeout, 403, dns, login-wall"),
            Flag("--policy", help="how to fetch this host next time"),
            Flag("--selector", action="append", help="extraction rule TAG=TYPE: EXPR, repeatable (json:, css:, xpath:, regex:)"),
            Flag("--no-count", action="store_true", help="only set --policy/--selector, do not count an attempt"),
            Flag("--threshold", type_=int, default=3, help="consecutive failures that count as blocked (default: 3)"),
            Flag("--days", type_=int, default=7, help="blocked window in days (default: 7)"),
        ),
        needs=(("url", "host"),),
    ),
    Command(
        "fetch",
        "fetch fresh facts from github, npm, or pypi",
        cmd_fetch,
        flags=(
            Flag("--source", choices=FETCH_SOURCES, required=True, help="github | npm | pypi"),
            Flag("--target", required=True, help="owner/name for github; package name for npm or pypi"),
            Flag("--subject", help="subject name to store under (default: repo or package name)"),
            Flag("--store", action="store_true", help="also write/update a pages record"),
            Flag("--install-browser", action="store_true", help="github only: approve Chromium fallback"),
        ),
    ),
)

COMMAND_INDEX = {command.name: command for command in COMMANDS}


class Parser(argparse.ArgumentParser):
    """ArgumentParser that writes usage errors as machine-readable JSON."""

    def error(self, message):
        record = {"schema_version": SCHEMA_VERSION, "ok": False, "error": {"kind": "usage", "code": "bad_args", "message": message}}
        sys.stderr.write(json.dumps(record, ensure_ascii=True) + "\n")
        raise SystemExit(2)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(
        prog="evidence_cache",
        description="Shared web-evidence cache for agents and sessions: Markdown in, SQLite stored.",
        epilog="Command reference, record format and freshness rules: references/ (in this skill)",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=default_db_path(),
        help="cache file path (default: <project>/.cache/evidence/evidence.sqlite; PROJECT_INTERNAL_DIR changes the project-internal dir and EVIDENCE_CACHE_DB overrides the file)",
    )

    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    for command in COMMANDS:
        sub_parser = sub.add_parser(command.name, help=command.help)
        # --db may appear before or after the subcommand; omit it to keep the top-level value.
        sub_parser.add_argument("--db", type=Path, default=argparse.SUPPRESS, help="override cache file path")
        for flag in command.flags:
            flag.apply(sub_parser)
        sub_parser.set_defaults(func=command.handler)
    return parser


def validate(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Check the command table's `needs` groups: at least one flag in each group."""
    for group in COMMAND_INDEX[args.command].needs:
        if not any(getattr(args, name, None) for name in group):
            expected = " or ".join(f"--{name}" for name in group)
            parser.error(f"{args.command} needs {expected}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    validate(parser, args)
    try:
        return int(args.func(args))
    except CacheError as error:
        return report(error)
    except sqlite3.Error as error:
        return report(SqliteError(f"sqlite: {error}"))


if __name__ == "__main__":
    raise SystemExit(main())

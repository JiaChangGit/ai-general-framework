"""The CLI only dispatches helpers; it does not call or select AI models. The names of the commands are in commands.py."""

from __future__ import annotations

import argparse
import difflib
from pathlib import Path
import sys

from . import __version__, commands, show
from .common import AgfError, PolicyError, json_text


SCHEMA_VERSION = 1
# Exit codes only gain meanings: 0 done, 1 a check found problems, 2 an
# operation error, 3 an optional capability is missing, 5 a policy blocked it.
STATUS = {0: "OK", 1: "FAIL", 2: "ERROR", 3: "UNAVAILABLE", 5: "POLICY_BLOCKED"}

def envelope(result: dict, code: int, command: str) -> dict:
    """The fields every result carries. A command's own fields keep their old
    meaning when the names overlap (for example run's exit_code is the child's)."""
    value = {"schema_version": SCHEMA_VERSION, "command": command, "status": STATUS.get(code, "FAIL"), "exit_code": code,
             "summary": "", "findings": [], "changes": [], "paths": {}, "next_steps": []}
    value.update(result)
    return value


def parser():
    """Every option of every command, under the names from before 2026-12-25; commands.py gives them their names of today."""
    result = argparse.ArgumentParser(prog="agf", description="Portable engineering and learning helpers. No installation or model calls on startup.",
                                     epilog="At a terminal the result is short text; add --json (first or last) for the full JSON. A pipe always gets JSON.")
    result.add_argument("--version", action="version", version=__version__)
    children = result.add_subparsers(dest="command", required=True)
    from . import alerts, ask, audit, backup, carry, context, diagrams, drafts, evidence, execution, film, fresh, gate, health, install, lessons, limits, integrations, manage, modules, natural, overview, pages, profiles, review, sources, steps, traces
    for module in (install, manage, modules, gate, health, overview, limits, fresh, ask, review, profiles, integrations, context, execution, evidence, steps, carry, backup, lessons, diagrams, pages, sources, drafts, natural, film, traces, audit, alerts):
        module.register(children)
    return result


def _wants_json(argv: list[str]) -> tuple[list[str], bool]:
    """--json as the first or the last word asks for JSON at a terminal; words after -- belong to another program."""
    if argv[:1] == ["--json"]:
        return argv[1:], True
    if argv[-1:] == ["--json"] and "--" not in argv:
        return argv[:-1], True
    return argv, False


def _choose(argv: list[str], tongue: str) -> tuple[tuple, list[str], bool]:
    """The command that was meant, or help on the screen and the end."""
    helps = {"-h", "--help", "help"}
    if not argv or argv[0] in helps:
        sys.stdout.write(commands.overview(tongue))
        raise SystemExit(0)
    if argv[0] == "--version":
        sys.stdout.write(__version__ + "\n")
        raise SystemExit(0)
    if tuple(argv[:2]) in commands.SHARED and (len(argv) == 2 or argv[2] in helps):
        sys.stdout.write(commands.group_help(" ".join(argv[:2]), tongue))
        raise SystemExit(0)
    if told := commands.gone(argv, tongue):
        sys.stderr.write(told)
        raise SystemExit(2)
    row, rest, old = commands.resolve(argv)
    group = argv[0] if argv[0] in commands.GROUPS else None
    alone = group and (row is None or row[0] == group)
    if alone and (rest[:1] and rest[0] in helps or row is None and not rest):
        sys.stdout.write(commands.group_help(group, tongue))
        if row:
            sys.stdout.write("\n" + commands.leaf(parser(), row, tongue).format_help())
        raise SystemExit(0)
    if row is None and not group and argv[1:2] and argv[1] in helps and any(name.split()[0] == argv[0] for _, name, _, _ in commands.TABLE):
        sys.stdout.write(commands.unknown(argv[:1], tongue))  # the old name of a family: where its commands are now
        raise SystemExit(0)
    # A word where only options or a folder can stand is a mistyped action.
    if row is None or alone and rest and not rest[0].startswith("-") and not (group in ("install", "start") and _a_place(rest[0], group)):
        sys.stderr.write(commands.unknown(argv, tongue))
        raise SystemExit(2)
    return row, rest, old and " ".join(row[1].split()) != row[0]


def _a_place(word: str, group: str) -> bool:
    actions = {row[0].split()[1] for row in commands.TABLE if row[0].startswith(group + " ")}
    return Path(word).expanduser().exists() or not difflib.get_close_matches(word, actions, n=1, cutoff=0.7)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    argv, as_json = _wants_json(sys.argv[1:] if argv is None else list(argv))
    tongue = commands.language()
    row, rest, old = _choose(argv, tongue)
    root = parser()
    leaf = commands.leaf(root, row, tongue)
    root.error = leaf.error  # an option that does not exist is explained with this command's usage
    args = root.parse_args([*row[1].split(), *rest])
    args.as_json = as_json
    command = row[0]

    def write(result: dict, code: int) -> None:
        value = {**envelope(result, code, command), "command": command}
        if old:
            value["renamed"] = f"agf {row[1]} -> agf {row[0]}"
        person = not as_json and getattr(sys.stdout, "isatty", lambda: False)()
        sys.stdout.write(show.text(value, commands.GROUPS, command, getattr(args, "terminal_view", None)) if person else json_text(value))

    try:
        result = args.func(args)
        if result is None:
            result = {"status": "DONE"}
        if not isinstance(result, dict):
            result = {"result": result}
        code = result.pop("_exit_code", 0)
        write(result, code)
        return code
    except PolicyError as exc:
        report = {key: value for key, value in exc.result.items() if key != "_exit_code"}
        report.update({"status": "POLICY_BLOCKED", "error": str(exc), "summary": str(exc)})
        write(report, 5)
        return 5
    except (AgfError, OSError, UnicodeError, ValueError) as exc:
        message = str(exc)
        write({"status": "ERROR", "error": message, "summary": message, "findings": [{"kind": "error", "message": message}]}, 2)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""The CLI only dispatches helpers; it does not call or select AI models."""

from __future__ import annotations

import argparse
import sys

from . import __version__, show
from .common import AgfError, PolicyError, json_text


SCHEMA_VERSION = 1
# Exit codes only gain meanings: 0 done, 1 a check found problems, 2 an
# operation error, 3 an optional capability is missing, 5 a policy blocked it.
STATUS = {0: "OK", 1: "FAIL", 2: "ERROR", 3: "UNAVAILABLE", 5: "POLICY_BLOCKED"}
ACTIONS = ("operation", "profile_action", "module_action", "gate_action", "context_action", "task_action", "git_action",
           "source_operation", "draft_operation", "natural_operation", "film_operation", "binary_operation", "diagram_operation", "page_operation", "integration_action")


def _command(args) -> str:
    action = next((getattr(args, name) for name in ACTIONS if isinstance(getattr(args, name, None), str)), None)
    return f"{args.command} {action}" if action else args.command


def envelope(result: dict, code: int, command: str) -> dict:
    """The fields every result carries. A command's own fields keep their old
    meaning when the names overlap (for example run's exit_code is the child's)."""
    value = {"schema_version": SCHEMA_VERSION, "command": command, "status": STATUS.get(code, "FAIL"), "exit_code": code,
             "summary": "", "findings": [], "changes": [], "paths": {}, "next_steps": []}
    value.update(result)
    return value


def parser():
    result = argparse.ArgumentParser(prog="agf", description="Portable engineering and learning helpers. No installation or model calls on startup.",
                                     epilog="At a terminal the result is short text; add --json (first or last) for the full JSON. A pipe always gets JSON.")
    result.add_argument("--version", action="version", version=__version__)
    children = result.add_subparsers(dest="command", required=True)
    from . import ask, audit, backup, binary, context, diagrams, drafts, evidence, execution, film, fresh, gate, health, lessons, limits, integrations, manage, modules, natural, network, overview, pages, profiles, review, sources, traces
    for module in (manage, modules, gate, health, overview, limits, network, fresh, ask, review, profiles, integrations, context, execution, evidence, backup, lessons, diagrams, pages, sources, drafts, natural, film, binary, traces, audit):
        module.register(children)
    return result


def _wants_json(argv: list[str]) -> tuple[list[str], bool]:
    """--json as the first or the last word asks for JSON at a terminal; words after -- belong to another program."""
    if argv[:1] == ["--json"]:
        return argv[1:], True
    if argv[-1:] == ["--json"] and "--" not in argv:
        return argv[:-1], True
    return argv, False


def _subcommands(options) -> list[str]:
    return [name for action in options._actions if isinstance(action, argparse._SubParsersAction) for name in action.choices]


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    argv, as_json = _wants_json(sys.argv[1:] if argv is None else list(argv))
    options = parser()
    args = options.parse_args(argv)
    command = _command(args)

    def write(result: dict, code: int) -> None:
        value = envelope(result, code, command)
        person = not as_json and getattr(sys.stdout, "isatty", lambda: False)()
        sys.stdout.write(show.text(value, _subcommands(options), command, getattr(args, "terminal_view", None)) if person else json_text(value))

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

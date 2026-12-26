"""The same result for a person at a terminal: short text instead of JSON.

Programs and models read a pipe and get the full JSON. Someone who types a command by hand gets this view; `--json`
as the first or the last word gives the JSON there too. The view drops hashes and shortens long lists, and says so.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import shlex
import shutil
import sys

from .commands import say

ITEMS = 12          # entries shown of a list
LINE = 200          # characters of an entry that is squeezed into one line
WHOLE = {"findings", "blocked", "drift", "conflicts", "warnings"}  # problems: the end of a sentence can be what matters
HIDDEN = {"schema_version", "command", "status", "exit_code", "summary", "findings", "changes", "paths", "next_steps", "error"}
NOISE = re.compile(r"sha256|fingerprint|digest")


def _empty(value) -> bool:
    return value is None or value == "" or value == [] or value == {}


def _plain(value) -> str:
    return "yes" if value is True else "no" if value is False else str(value)


def _short(value, whole: bool = False) -> str:
    """One entry on one line. A sentence stays whole: a notice about privacy must not lose its end."""
    if isinstance(value, str) and "\n" not in value.strip():
        return value.strip()
    if isinstance(value, dict) and value.get("action") and value.get("path"):
        return f"{value['action']}  {value['path']}"
    if isinstance(value, dict):
        text = "  ".join(_plain(item) if key in ("action", "path", "kind", "name", "id", "message", "what", "status") else f"{key}: {_short(item)}"
                         for key, item in value.items() if not _empty(item) and not NOISE.search(key))
    elif isinstance(value, list):
        text = ", ".join(_short(item) for item in value)
    else:
        text = _plain(value)
    text = " ".join(text.split())
    return text if whole or len(text) <= LINE else text[:LINE - 3] + "..."


def _lines(key: str, value, depth: int, cut: list) -> list[str]:
    pad = "  " * depth
    if isinstance(value, str) and "\n" in value.strip("\n"):  # a file or an excerpt: this is what was asked for
        return [f"{pad}{key}:", *(f"{pad}  {line}" for line in value.rstrip("\n").split("\n"))]
    if isinstance(value, dict):
        rows = [f"{pad}{key}:"]
        for name, item in value.items():
            if _empty(item) or NOISE.search(name):
                continue
            rows += _lines(name, item, depth + 1, cut) if depth < 2 else [f"{pad}  {name}: {_short(item)}"]
        return rows if len(rows) > 1 else []
    if isinstance(value, list):
        line = f"{pad}{key}: {', '.join(map(_plain, value))}"
        if len(value) <= ITEMS and not any(isinstance(item, (dict, list)) for item in value) and len(line) <= LINE:
            return [line]
        rows = [f"{pad}{key}:", *(f"{pad}  - {_short(item, whole=key in WHOLE)}" for item in value[:ITEMS])]
        if len(value) > ITEMS:
            cut.append(key)
            rows.append(f"{pad}  ... and {len(value) - ITEMS} more")
        return rows
    return [f"{pad}{key}: {_plain(value)}"]


def launcher() -> str:
    """How this machine starts agf; a new user has no `agf` command."""
    if shutil.which("agf"):
        return "agf"
    name = "python" if os.name == "nt" else "python3"
    found = shutil.which(name)
    python = name if found and Path(found).resolve() == Path(sys.executable).resolve() else sys.executable
    script = str(Path(__file__).resolve().parent.parent / "scripts" / "agf.py")
    return _windows(python, script) if os.name == "nt" else shlex.join([python, script])


def _windows(python: str, script: str) -> str:
    """For PowerShell, the usual terminal there: a quoted path at the start is only a text unless & comes before it."""
    quoted = [f'"{part}"' if " " in part else part for part in (python, script)]
    return ("& " if quoted[0] != python else "") + " ".join(quoted)


def text(value: dict, commands, name: str | None = None, view=None) -> str:
    """The view of one result. `commands` are the subcommands, so that `agf ...` in a next step can be pasted.
    `view` is what the command itself chose for a person: the keys to show, or a function that returns the lines (None: the usual view)."""
    cut: list[str] = []
    head = value["summary"] or value.get("error") or ""
    rows = [f"agf {name or value['command']}: {value['status']}"]
    if head:
        rows.append(head)
    for key in ("findings", "changes"):
        if value[key]:
            rows += ["", *_lines(key, value[key], 0, cut)]
    # A plan lists the same files twice: every operation, and the ones that change something.
    skip = HIDDEN | ({"operations"} if "operations" in value else set())
    body = view(value) if callable(view) else None
    if body is None:
        body = []
        for key in view if isinstance(view, tuple) else value:
            if key not in skip and not _empty(value.get(key)) and not NOISE.search(key):
                body += _lines(key, value[key], 0, cut)
    if body:
        rows += [*([] if body[0] == "" else [""]), *body]
    if value["next_steps"]:
        start = launcher()
        spelled = re.compile(r"(?<![\w/.-])agf (?=(?:" + "|".join(map(re.escape, sorted(commands))) + r")\b)")
        rows += ["", say("接著：", "Next:"), *(f"  {number}. {spelled.sub(lambda _: start + ' ', str(step))}" for number, step in enumerate(value["next_steps"], 1))]
    if cut:
        rows += ["", say("太長的清單只列出前面幾個；加 --json 看全部。", "Long lists are shortened; add --json for everything.")]
    return "\n".join(rows) + "\n"

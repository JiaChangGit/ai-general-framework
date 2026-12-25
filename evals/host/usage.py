#!/usr/bin/env python3
"""Count how often the framework's skills and agf commands were actually used, from local Claude Code transcripts.

    python evals/host/usage.py [--projects DIR] [--since YYYY-MM-DD] [--framework DIR] [--tokens]

DIR defaults to ~/.claude/projects, where Claude Code keeps one JSONL file per
session. It only reads, and prints totals only: Skill tool calls and SKILL.md
reads for each skill in this framework (other skills are summed as "other"),
which copy a SKILL.md was read from, and agf subcommands that Bash commands
ran. No message text, project name, path or session id is printed.

With --tokens it also adds up the token usage that each assistant message records, by
model and by day (input, output, cache read, cache write). Numbers only, as above.

A resumed session repeats earlier entries in a new file, so each tool call is
counted once by its id. Heredoc bodies, `--help` requests and mentions that are
not a path to agf.py (for example in backquotes) are not counted. A count shows
that a call happened, not that it helped.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

AGF = re.compile(r"(?:^|[\s/'\"])agf\.(?:py|sh|ps1)['\"]?((?:[ \t]+[a-z][a-z-]*){1,3}+)(?![\w./-])(?![ \t]+(?:-h|--help)\b)", re.MULTILINE)
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n\2[ \t]*(?=\n|$)", re.DOTALL)
FRAMEWORK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(FRAMEWORK))
from agf import commands as names  # noqa: E402


def _when(entry: dict) -> datetime | None:
    value = entry.get("timestamp")
    try:
        when = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def _day(value: str) -> datetime:
    try:
        return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD, got {value!r}") from error


def agf_commands(command: str) -> list[str]:
    """agf commands a shell command runs, by their names of today; heredoc bodies are text, not commands."""
    found = [names.resolve(words.split())[0] for words in AGF.findall(HEREDOC.sub("", command))]
    return [row[0] for row in found if row]


USAGE_FIELDS = {"input_tokens": "input", "output_tokens": "output", "cache_read_input_tokens": "cache_read",
                "cache_creation_input_tokens": "cache_write"}


def count(projects: Path, skills: set[str], since: datetime | None = None, tokens: bool = False) -> dict:
    calls, reads, copies, commands = Counter(), Counter(), Counter(), Counter()
    replies = {}  # message id -> (model, day, largest value of each usage field)
    seen = set()
    sessions = 0
    for transcript in sorted(projects.rglob("*.jsonl")):
        sessions += 1
        try:
            lines = transcript.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if entry.get("type") != "assistant":
                continue
            when = _when(entry)
            if since and (when is None or when < since):  # an entry without a date cannot be placed after --since
                continue
            message = entry.get("message") or {}
            usage = message.get("usage") if tokens else None
            if isinstance(usage, dict):
                # One API reply is written as several entries (one per content block), and streamed
                # entries can carry partial counts: keep the largest value per reply (S18 review).
                key = message.get("id") or ("no-id", len(replies))
                model, day, fields = replies.setdefault(key, (str(message.get("model") or "unknown"),
                                                              when.date().isoformat() if when else "undated", Counter()))
                for field, label in USAGE_FIELDS.items():
                    value = usage.get(field)
                    if isinstance(value, int) and value > fields[label]:
                        fields[label] = value
            content = message.get("content")
            for part in content if isinstance(content, list) else []:
                if not isinstance(part, dict) or part.get("type") != "tool_use":
                    continue
                if part.get("id") in seen:
                    continue
                seen.add(part.get("id"))
                name, given = part.get("name"), part.get("input") or {}
                if name == "Skill":
                    skill = str(given.get("skill") or given.get("name") or "").split(":")[-1]
                    calls[skill if skill in skills else "other"] += 1
                elif name == "Read" and str(given.get("file_path", "")).endswith("SKILL.md"):
                    file = Path(str(given["file_path"]))
                    reads[file.parent.name if file.parent.name in skills else "other"] += 1
                    holder = file.parent.parent.parent.name if file.parent.parent.name == "skills" else ""
                    copies[f"{holder}/skills" if holder in (".claude", ".agents") else "other"] += 1  # never a project name
                elif name == "Bash":
                    for command in agf_commands(str(given.get("command", ""))):
                        commands[command] += 1
    result = {"sessions_scanned": sessions, "since": since.date().isoformat() if since else None,
            "skill_tool_calls": dict(sorted(calls.items())), "skill_file_reads": dict(sorted(reads.items())),
            "skill_file_copies": dict(sorted(copies.items())), "agf_commands": dict(sorted(commands.items())),
            "meaning": "Counts of calls found in local transcripts; not evidence that a call helped."}
    if tokens:
        by_model, by_day = {}, {}
        for model, day, fields in replies.values():
            by_model.setdefault(model, Counter()).update(fields)
            by_day.setdefault(day, Counter()).update(fields)
        result["tokens_by_model"] = {model: dict(values) for model, values in sorted(by_model.items())}
        result["tokens_by_day"] = {day: dict(values) for day, values in sorted(by_day.items())}
        result["tokens_meaning"] = ("Approximate: usage fields the host wrote into local transcripts, the largest value per "
                                   "API reply, summed. Not a bill.")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--projects", type=Path, default=Path.home() / ".claude" / "projects")
    parser.add_argument("--since", type=_day, help="only count dated entries on or after this date (YYYY-MM-DD)")
    parser.add_argument("--framework", type=Path, default=FRAMEWORK, help="checkout whose skills are counted by name")
    parser.add_argument("--tokens", action="store_true", help="also add up recorded token usage by model and by day")
    args = parser.parse_args()
    skills = {path.parent.name for path in (args.framework / "skills").glob("*/SKILL.md")}
    print(json.dumps(count(args.projects, skills, args.since, args.tokens), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

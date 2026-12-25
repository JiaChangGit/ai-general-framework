"""agf check framework: one run of the framework checks that cost nothing.

It strings together what can be checked statically: agf check package, hook settings
(timeouts, duplicate triggers, hooks that call Claude), CI permissions and
pinned actions, the hand-off format against the reference list, duplicate
memory entries, stale research entries, and when the last skill trigger
measurement ran. The pinned scanners run only with --scan. Trigger
measurements cost money and stay manual.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
from pathlib import Path
import re

from . import audit, ecosystem, evidence, gate
from .common import AgfError

SOURCE = Path(__file__).resolve().parents[1]
# What the user's reference asks a hand-off to carry, and the agf task field that holds it.
HANDOFF = {"task_id": "task_id", "goal": "goal", "status": "task_status", "done": "done", "decisions": "decisions", "changed_files": "changed_files",
           "verification": "verification", "open_problems": "unknowns", "risks": "risks", "next_steps": "next_steps",
           "branch_commit_worktree": "repository"}
STALE_DAYS = 120
START_KB = 24  # about 8,000 tokens of Chinese, read again in every conversation


def finding(check: str, level: str, rule: str, message: str, path: str | None = None, **extra) -> dict:
    return {"check": check, "level": level, "rule": rule, "message": message, "path": path, **extra}


def check_hooks(root: Path) -> list[dict]:
    found = []
    for path in sorted((root / "templates").glob("claude-*-settings.example.json")):
        relative = path.relative_to(root).as_posix()
        try:
            hooks = json.loads(path.read_text(encoding="utf-8")).get("hooks", {})
        except ValueError as exc:
            found.append(finding("hooks", "BLOCK", "invalid-json", str(exc), relative))
            continue
        for event, groups in hooks.items():
            seen = set()
            for group in groups:
                for hook in group.get("hooks", []):
                    key = (group.get("matcher"), hook.get("command"))
                    if key in seen:
                        found.append(finding("hooks", "WARNING", "duplicate-hook", f"{event} runs the same command twice", relative))
                    seen.add(key)
                    if hook.get("type") == "command" and "timeout" not in hook:
                        found.append(finding("hooks", "WARNING", "no-timeout", f"{event} hook has no timeout; a hung hook stalls the session", relative))
    for path in sorted((root / "templates").glob("*hook*.py")) + sorted((root / "templates").glob("*plugin*.js")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if re.search(r"""["'\[]\s*claude["',\s]""", text) and re.search(r"subprocess|spawn|exec", text):
            found.append(finding("hooks", "WARNING", "calls-claude", "the hook starts Claude itself, which can trigger the same hook again", path.relative_to(root).as_posix()))
    return found


def check_ci(root: Path) -> list[dict]:
    found = []
    for path in sorted((root / ".github/workflows").glob("*.y*ml")):
        relative = path.relative_to(root).as_posix()
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        live = [(number, line) for number, line in enumerate(lines, 1) if not line.lstrip().startswith("#")]
        if not any(re.match(r"permissions:", line) for _, line in live):
            found.append(finding("ci", "WARNING", "no-permissions", "no top-level permissions; the token gets the repository default", relative))
        for number, line in live:
            match = re.search(r"uses:\s*([^\s#]+)", line)
            if match and not match.group(1).startswith("./") and not re.search(r"@[0-9a-f]{40}$", match.group(1)):
                found.append(finding("ci", "WARNING", "unpinned-action", f"{match.group(1)} is not pinned to a full commit SHA", relative, line=number))
            if match and match.group(1).startswith("actions/checkout") and not _step_sets(lines, number - 1, "persist-credentials: false"):
                found.append(finding("ci", "WARNING", "persist-credentials",
                                     "actions/checkout keeps the token in .git/config; set persist-credentials: false", relative, line=number))
    return found


def _step_sets(lines: list[str], index: int, setting: str) -> bool:
    """Whether the workflow step holding line `index` has `setting` (each checkout step is read on its own)."""
    indent = lambda text: len(text) - len(text.lstrip())
    start = index
    while start > 0 and not lines[start].lstrip().startswith("- "):
        start -= 1
    step = indent(lines[start])
    end = start + 1
    while end < len(lines) and (not lines[end].strip() or indent(lines[end]) > step):
        end += 1
    return any(line.strip() == setting for line in lines[start:end] if not line.lstrip().startswith("#"))


def check_handoff() -> list[dict]:
    return [finding("handoff", "INFO", "missing-field", f"agf task records have no field for {name}; the reference hand-off list asks for it", field=name)
            for name, field in HANDOFF.items() if field is None]


def check_memory(root: Path) -> list[dict]:
    found = []
    owner = root / "profiles/owner.json"
    if owner.is_file():
        def lists(value):
            if isinstance(value, dict):
                for item in value.values():
                    yield from lists(item)
            elif isinstance(value, list):
                yield value
        for items in lists(json.loads(owner.read_text(encoding="utf-8"))):
            texts = [item for item in items if isinstance(item, str)]
            if len(texts) != len(set(texts)):
                found.append(finding("memory", "WARNING", "duplicate-entry", "the owner profile repeats an entry", "profiles/owner.json"))
    handoffs = [name for name in ("HANDOFF.md", ".ai/HANDOFF.md", "docs/HANDOFF.md") if (root / name).is_file()]
    for name in handoffs:
        text = (root / name).read_text(encoding="utf-8", errors="replace")
        notes = len(evidence._notes(text))
        if notes > evidence.MANY:
            found.append(finding("memory", "WARNING", "long-handoff", f"{name} holds {notes} checkpoints ({len(text.encode('utf-8')) // 1024} KB) and every "
                                 f"session that takes over reads them; agf start tidy {name} --apply moves the old ones to an archive", name))
    if message := long_start(root):
        found.append(finding("memory", "WARNING", "long-start", message))
    if len(handoffs) > 1:
        found.append(finding("memory", "WARNING", "several-handoffs", f"more than one hand-off file: {', '.join(handoffs)}; the next session may read the stale one"))
    return found


def start_text(root: Path) -> list[tuple[str, int]]:
    """The files a model reads before its first word in this folder, with their size: the rule files and whatever they pull in with @."""
    found: dict[Path, int] = {}

    def read(path: Path, depth: int) -> None:
        path = path.resolve()
        if path in found or depth > 5 or not path.is_file():
            return
        text = path.read_text(encoding="utf-8", errors="replace")
        found[path] = len(text.encode("utf-8"))
        for name in re.findall(r"(?:^|\s)@([\w~./-]+\.md)\b", re.sub(r"```.*?```|`[^`\n]*`", "", text, flags=re.S)):
            read(path.parent / os.path.expanduser(name), depth + 1)
    for name in ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md", "AGENTS.md"):
        read(root / name, 0)
    return [(path.relative_to(root.resolve()).as_posix() if path.is_relative_to(root.resolve()) else str(path), size) for path, size in found.items()]


def long_start(root: Path) -> str | None:
    """A sentence when that is a lot: every conversation pays for it, also the ones about something else."""
    files = start_text(root)
    total = sum(size for _, size in files) // 1024
    if total <= START_KB:
        return None
    name, size = max(files, key=lambda row: row[1])
    return f"every conversation here starts by reading {total} KB of rules and notes, most of it {name} ({size // 1024} KB); keep what is still needed and move the rest to a file that is only opened when somebody looks for it"


def check_research(root: Path) -> list[dict]:
    path = root / "docs/ecosystem/entries.json"
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    entries = data["entries"] if isinstance(data, dict) else data
    today = datetime.date.today()
    stale = []
    for entry in entries:
        match = re.match(r"(\d{4}-\d{2}-\d{2})", str(entry.get("checked", "")))
        if match and (today - datetime.date.fromisoformat(match.group(1))).days > STALE_DAYS:
            stale.append(entry.get("id"))
    found = [finding("research", "INFO", "stale-entries", f"{len(stale)} entries were last checked more than {STALE_DAYS} days ago", examples=stale[:5])] if stale else []
    again = ecosystem.due(root) if isinstance(data, dict) and data.get("topics") else {"total": 0}
    if again["total"]:
        found.append(finding("research", "INFO", "study-due", f"{again['total']} studied projects are due for another look: python -m agf.ecosystem due --news",
                             examples=[row["id"] for row in again["results"][:5]]))
    return found


def check_triggers(root: Path) -> tuple[list[dict], str | None]:
    dates = sorted(match.group(1) for path in (root / "evals/host").glob("results-*.md")
                   if (match := re.search(r"(\d{4}-\d{2}-\d{2})", path.name)))
    last = dates[-1] if dates else None
    message = f"the last host trigger measurement was on {last}; it costs money and is run by hand" if last else "no host trigger measurement recorded"
    return [finding("triggers", "INFO", "last-measurement", message)], last


def health(root: str | Path = SOURCE, scan: bool = False) -> dict:
    root = Path(root).resolve()
    if not root.is_dir():
        raise AgfError(f"Not a directory: {root}")
    if not any((root / part).is_dir() for part in ("skills", "modules", "templates")):
        return {"command": "health", "root": str(root), "verdict": "NOT_THE_FRAMEWORK", "status": "NOT_THE_FRAMEWORK", "checks": [], "findings": [], "_exit_code": 2,
                "summary": "This folder has no skills/, modules/ or templates/: agf check framework checks the framework itself, not a project that uses it.",
                "next_steps": [f"agf install status --target {root}"]}
    checks, findings = [], []

    def add(name: str, items: list[dict], status: str = "ran", **extra) -> None:
        checks.append({"name": name, "status": status, "findings": len(items), **extra})
        findings.extend(items)

    def run(name: str, check) -> None:
        # A broken input is a finding, not the end of the run (Phase 4 review, M9).
        try:
            items = check()
        except (OSError, ValueError, KeyError, TypeError, AttributeError, AgfError) as exc:
            add(name, [finding(name, "BLOCK", "check-failed", f"could not run: {type(exc).__name__}: {str(exc)[:200]}")], status="failed")
            return
        add(name, items)

    def run_audit() -> list[dict]:
        result = audit.audit(root)
        return ([finding("audit", "BLOCK", "audit-error", message) for message in result["errors"]]
                + [finding("audit", "WARNING", "audit-warning", message) for message in result["warnings"]])

    run("audit", run_audit)
    run("hooks", lambda: check_hooks(root))
    run("ci", lambda: check_ci(root))
    run("handoff", check_handoff)
    run("memory", lambda: check_memory(root))
    run("research", lambda: check_research(root))
    if scan:
        scanned = gate.scan(root, tools=["gitleaks", "zizmor"] if (root / ".github/workflows").is_dir() else ["gitleaks"])
        add("scan", [dict(item, check="scan") for item in scanned["findings"]], tools=[t["tool"] for t in scanned["tools"]])
    else:
        add("scan", [], status="skipped", note="pass --scan to run Gitleaks and Zizmor in Docker")
    items, last = check_triggers(root)
    add("triggers", items, last=last)
    verdict = gate.worst(item["level"] for item in findings)
    verdict = "PASS" if verdict == "INFO" else verdict
    counts = {level: sum(1 for item in findings if item["level"] == level) for level in ("BLOCK", "WARNING", "INFO")}
    return {"command": "health", "root": str(root), "verdict": verdict, "status": verdict, "checks": checks, "findings": findings,
            "summary": f"{verdict}: {counts['BLOCK']} BLOCK, {counts['WARNING']} WARNING, {counts['INFO']} INFO across {len(checks)} checks.",
            "meaning": "Static checks only. Skill triggering, hand-off quality and memory accuracy need host measurements, which cost money and run by hand.",
            "_exit_code": 1 if verdict == "BLOCK" else 0}


def register(subparsers) -> None:
    parser = subparsers.add_parser("health", help="Run the framework checks that cost nothing, in one go")
    parser.add_argument("--root", default=str(SOURCE))
    parser.add_argument("--scan", action="store_true", help="Also run Gitleaks and Zizmor through agf safe scan (Docker)")
    parser.set_defaults(func=lambda args: health(args.root, args.scan))

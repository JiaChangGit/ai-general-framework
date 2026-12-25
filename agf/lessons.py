"""Lesson records: how the framework learns from each project (Phase 6; plan section E, design borrowed from ce-compound).

When to record (any model): the same thing got stuck twice or more, a tool's result misled a judgment, two rules
conflicted, the user corrected the way of working, or the cost was clearly above what was expected; and at the
end of each phase, one summary. Record only what is not readily recoverable from the code, tests and docs, where
losing it would plausibly cause a repeat or a long rediscovery (ce-compound's bar). One lesson per record; when a
lesson comes back, raise the old record's recurrence instead of adding a duplicate, and prefer the cheapest form
that stops the repeat: a check, then a rule or skill change, then a doc, then a note.

Detailed records stay on this machine: `<project>/.agf/lessons/<id>.json` (.agf is never committed) and the
collection in STORE with INDEX.md. Only `publish` output, without reproduction commands and evidence locations,
may go into the public framework repository. Every write is scanned for private content first.
"""

from __future__ import annotations

import argparse
from datetime import datetime
from difflib import SequenceMatcher
import json
import os
from pathlib import Path
import re
import secrets

from .ask import SECRET_LINE
from .common import AgfError
from .profiles import PRIVATE

STORE = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "agf" / "lessons"
STATUSES = ("open", "adopted", "rejected")
FORMS = ("check", "rule", "skill", "doc", "note")
REQUIRED = {"context": ("project", "task", "environment", "reproduce"),
            "evidence": ("observed", "cause", "evidence", "confidence"),
            "suggestion": ("target", "form", "change", "expected_effect", "verify")}
CONVERSATION = re.compile(r"(?im)^\s*(?:user|human|assistant|claude|使用者|助理)\s*[:：]")
MAX_EXCERPT_LINES = 20
MAX_BYTES = 20_000


def _texts(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _texts(item)
    elif isinstance(value, list):
        for item in value:
            yield from _texts(item)


def _private(record: dict) -> list[str]:
    problems = []
    for text in _texts(record):
        problems += [label for label, pattern in PRIVATE if pattern.search(text)]
        if SECRET_LINE.search(text):
            problems.append("a line that sets a key, token or password")
        if CONVERSATION.search(text):
            problems.append("conversation text")
    return sorted(set(problems))


def validate(record: dict) -> None:
    for part, keys in REQUIRED.items():
        section = record.get(part)
        if not isinstance(section, dict):
            raise AgfError(f"A lesson needs the {part} part.")
        missing = [key for key in keys if section.get(key) in (None, "", [], {})]
        if missing:
            raise AgfError(f"{part} is missing {', '.join(missing)}; each record must stand on its own.")
    if not isinstance(record.get("topics"), list) or not record["topics"]:
        raise AgfError("topics needs at least one entry, for example debug, review, handoff, cost or security.")
    if record["suggestion"]["form"] not in FORMS:
        raise AgfError(f"suggestion.form must be one of {', '.join(FORMS)} (cheapest form that stops the repeat first).")
    for item in record["evidence"]["evidence"] if isinstance(record["evidence"]["evidence"], list) else []:
        if isinstance(item, dict) and len(str(item.get("excerpt", "")).splitlines()) > MAX_EXCERPT_LINES:
            raise AgfError(f"An evidence excerpt has more than {MAX_EXCERPT_LINES} lines; link the file instead.")
    problems = _private(record)
    if problems:
        raise AgfError(f"The lesson contains {', '.join(problems)}; write it without them (detail stays in the project).")
    if len(json.dumps(record, ensure_ascii=False).encode("utf-8")) > MAX_BYTES:
        raise AgfError("The lesson is larger than 20 KB; keep one lesson per record and link the evidence.")


def _folder(root) -> Path:
    return Path(root).resolve() / ".agf" / "lessons"


def _sound(record) -> bool:
    return (isinstance(record, dict) and isinstance(record.get("id"), str) and isinstance(record.get("recurrence", 1), int)
            and all(isinstance(record.get(part), dict) and isinstance(record[part].get(key), str)
                    for part, key in (("context", "project"), ("evidence", "observed"), ("suggestion", "target"), ("suggestion", "change"))))


def _read(path: Path) -> dict | None:
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return record if _sound(record) else None


def _load(folder: Path, damaged: list[str] | None = None) -> list[dict]:
    """The records of a folder. One that somebody broke by hand is left out and named, not a reason to stop."""
    found = []
    for path in sorted(folder.glob("L-*.json")):
        record = _read(path)
        if record is not None:
            found.append(record)
        elif damaged is not None:
            damaged.append(str(path))
    return found


def _save(folder: Path, record: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{record['id']}.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


SIMILAR = 0.6  # how alike two observations must read, besides the same target, to count as the same lesson


def add(input_path, root=".", same_as: str | None = None, distinct: bool = False) -> dict:
    try:
        record = json.loads(Path(input_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise AgfError(f"Cannot read the lesson: {error}") from error
    if not isinstance(record, dict):
        raise AgfError("A lesson is a JSON object.")
    validate(record)
    folder = _folder(root)
    existing = _load(folder)
    if same_as:
        old = next((item for item in existing if item.get("id") == same_as), None)
        if old is None:
            raise AgfError(f"No lesson {same_as} in {folder}.")
        old["recurrence"] = int(old.get("recurrence", 1)) + 1
        old.setdefault("recurrences", []).append({"recorded_on": datetime.now().date().isoformat(), "evidence": record["evidence"]})
        _save(folder, old)
        return {"status": "RECURRED", "id": same_as, "recurrence": old["recurrence"],
                "meaning": "The lesson came back: a note did not stop it, so prefer a stronger form (a check before a rule)."}
    target = record["suggestion"]["target"]
    observed = record["evidence"]["observed"]
    similar = [] if distinct else [
        item["id"] for item in existing if item.get("status") == "open" and item.get("suggestion", {}).get("target") == target
        and SequenceMatcher(None, item.get("evidence", {}).get("observed", ""), observed).ratio() >= SIMILAR]
    if similar:
        return {"status": "SIMILAR_EXISTS", "similar": similar, "_exit_code": 1,
                "meaning": "An open lesson with the same target reads alike. Use --same-as ID if it is the same lesson, --distinct if it is not."}
    now = datetime.now()
    record.update({"schema": 1, "id": f"L-{now:%Y%m%d-%H%M}-{secrets.token_hex(2)}", "recorded_on": now.date().isoformat(),
                   "status": "open", "recurrence": 1})
    _save(folder, record)
    return {"status": "RECORDED", "id": record["id"], "path": str(folder / f"{record['id']}.json")}


def _index() -> None:
    records = [record for folder in sorted(STORE.iterdir()) if folder.is_dir() for record in _load(folder)] if STORE.is_dir() else []
    lines = ["# Lessons (local only)", "", "Collected with `agf start lesson collect`. Status: open, adopted or rejected (with the reason).", ""]
    topics = sorted({topic for record in records for topic in record.get("topics", [])})
    for topic in topics:
        lines += [f"## {topic}", "", "| id | project | status | seen | suggestion |", "|---|---|---|---|---|"]
        for record in sorted((r for r in records if topic in r.get("topics", [])), key=lambda r: (r.get("status") != "open", r["id"])):
            status = record.get("status", "open") + (f" ({record['status_reason']})" if record.get("status_reason") else "")
            suggestion = f"{record['suggestion']['target']}: {record['suggestion']['change']}".replace("|", "/").replace("\n", " ")
            lines.append(f"| {record['id']} | {record['context']['project']} | {status} | {record.get('recurrence', 1)} | {suggestion} |")
        lines.append("")
    STORE.mkdir(parents=True, exist_ok=True)
    (STORE / "INDEX.md").write_text("\n".join(lines), encoding="utf-8")


def collect(targets, apply: bool = False) -> dict:
    found, damaged = [], []
    for target in targets:
        for record in _load(_folder(target), damaged):
            validate(record)
            found.append(record)
    if apply:
        for record in found:
            folder = STORE / (re.sub(r"[^A-Za-z0-9_-]", "-", record["context"]["project"]).strip("-") or "unnamed")
            previous = folder / f"{record['id']}.json"
            old = _read(previous)
            if old:  # keep the decision made on the collected copy (second review)
                for key in ("status", "status_reason"):
                    if key in old:
                        record[key] = old[key]
            _save(folder, record)
        _index()
    return {"status": "COLLECTED" if apply else "PREVIEW", "collected": len(found), "damaged": damaged, "store": str(STORE),
            "ids": [record["id"] for record in found]}


def _find(lesson_id: str) -> tuple[Path, dict]:
    for folder in sorted(STORE.iterdir()) if STORE.is_dir() else []:
        path = folder / f"{lesson_id}.json"
        if path.is_file():
            record = _read(path)
            if record is None:
                raise AgfError(f"{path} is damaged; repair it or collect the lesson again")
            return folder, record
    raise AgfError(f"No collected lesson {lesson_id}; run agf start lesson collect first.")


def set_status(lesson_id: str, status: str, reason: str) -> dict:
    if status not in STATUSES or not reason.strip():
        raise AgfError(f"status must be one of {', '.join(STATUSES)}, with a reason.")
    folder, record = _find(lesson_id)
    record["status"], record["status_reason"] = status, reason.strip()
    _save(folder, record)
    _index()
    return {"status": "UPDATED", "id": lesson_id, "lesson_status": status}


def listing(targets, status: str = "open") -> dict:
    """The collected lessons and those of the given projects, once each. The decision on the collected copy counts: `status`
    changes only that one, so a project's own copy says open for ever."""
    damaged: list[str] = []
    collected = {record["id"]: record for folder in sorted(STORE.iterdir()) if folder.is_dir() for record in _load(folder, damaged)} if STORE.is_dir() else {}
    records = {record["id"]: record for target in targets for record in _load(_folder(target), damaged)}
    rows = []
    for key, record in (records | collected).items():
        state, suggestion, evidence = record.get("status", "open"), record["suggestion"], record["evidence"]
        if status in ("all", state):
            rows.append({"id": key, "status": state, "seen": max(item.get("recurrence", 1) for item in (record, records.get(key, {}))),
                         "collected": key in collected, "project": record["context"].get("project"), "observed": evidence.get("observed"),
                         "target": suggestion.get("target"), "change": suggestion.get("change"),
                         **({"reason": record["status_reason"]} if record.get("status_reason") else {})})
    rows.sort(key=lambda row: (-row["seen"], row["id"]))
    waiting = sum(not row["collected"] for row in rows)
    return {"status": "LISTED", "shown": len(rows), "lessons": rows, "damaged": damaged, "store": str(STORE),
            "next_steps": ["agf start lesson collect --target PROJECT --apply, before a decision can be recorded with agf start lesson status"] if waiting else []}


def publish(lesson_id: str) -> dict:
    """A summary for the public repository: no reproduction commands, evidence locations or excerpts."""
    _, record = _find(lesson_id)
    suggestion, evidence = record["suggestion"], record["evidence"]
    markdown = "\n".join([
        f"- **{lesson_id}**（{', '.join(record.get('topics', []))}；狀態 {record.get('status', 'open')}；出現 {record.get('recurrence', 1)} 次）",
        f"  - 觀察：{evidence['observed']}",
        f"  - 原因：{evidence['cause']}（信心 {evidence['confidence']}）",
        f"  - 建議：{suggestion['target']}，{suggestion['form']}：{suggestion['change']}",
        f"  - 怎麼驗證：{suggestion['verify']}",
        *( [f"  - 決定：{record['status_reason']}"] if record.get("status_reason") else [] )])
    problems = [label for label, pattern in PRIVATE if pattern.search(markdown)] + (["conversation text"] if CONVERSATION.search(markdown) else [])
    if problems:
        raise AgfError(f"The summary still contains {', '.join(problems)}; edit the lesson first.")
    return {"status": "SUMMARY", "id": lesson_id, "markdown": markdown,
            "meaning": "De-identified summary for the public repository; the full record stays local."}


def register(subparsers) -> None:
    group = subparsers.add_parser("lessons", help="Record what a project taught, collect the records locally, publish summaries")
    children = group.add_subparsers(dest="lessons_action", required=True)
    item = children.add_parser("add")
    item.add_argument("--input", required=True, help="JSON with topics, context, evidence and suggestion")
    item.add_argument("--root", default=".")
    item.add_argument("--same-as", help="The lesson came back: raise this record's recurrence instead of adding one")
    item.add_argument("--distinct", action="store_true", help="It only looks like an open lesson; record it on its own")
    item.set_defaults(func=lambda args: add(args.input, args.root, args.same_as, args.distinct))
    item = children.add_parser("collect")
    item.add_argument("--target", action="append", required=True)
    item.add_argument("--apply", action="store_true")
    item.set_defaults(func=lambda args: collect(args.target, args.apply))
    item = children.add_parser("list", help="Lessons without a decision yet, those that came back first")
    item.add_argument("--target", action="append", help="Also read this project's own records (repeatable; default: this folder)")
    item.add_argument("--status", choices=[*STATUSES, "all"], default="open")
    item.set_defaults(func=lambda args: listing(args.target or ["."], args.status))
    item = children.add_parser("status")
    item.add_argument("id")
    item.add_argument("state", choices=STATUSES)
    item.add_argument("--reason", required=True)
    item.set_defaults(func=lambda args: set_status(args.id, args.state, args.reason))
    item = children.add_parser("publish")
    item.add_argument("id")
    item.set_defaults(func=lambda args: publish(args.id))

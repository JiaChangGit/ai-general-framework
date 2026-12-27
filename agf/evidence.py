"""Old progress notes in a hand-off file. Until 2026-12-26 `agf start handoff` added one at every milestone and `agf start record` kept a
contract of each task; `agf start step` does both now, and only moving the old notes out of the way is left."""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import tempfile

from .common import AgfError


NOTE = re.compile(r"## 檢查點 \d{4}-\d{2}-\d{2} \d{2}:\d{2} [+-]\d{4}\s*")
MANY = 10  # notes in a hand-off file before the tools say that it is time to put some away


def _notes(text: str) -> list[tuple[int, int]]:
    """Where the checkpoint notes stand in a hand-off: each from its heading to the next heading of that level or above."""
    found, start, at, fence = [], None, 0, False
    for line in text.splitlines(keepends=True):
        if re.match(r"\s*(```|~~~)", line):
            fence = not fence
        elif not fence and re.match(r"##? ", line):
            if start is not None:
                found.append((start, at))
            start = at if NOTE.fullmatch(line) else None
        at += len(line)
    return found + ([(start, at)] if start is not None else [])


def tidy(path, keep: int = 5, apply: bool = False) -> dict:
    """Move all but the newest checkpoint notes of a hand-off to <name>-archive.md beside it. Whoever takes over reads the
    whole file first, and notes were only ever added. Everything else in the file stays as it is."""
    target = Path(path).resolve()
    if keep < 1:
        raise AgfError("--keep must be at least 1: the newest note says where the work stands.")
    try:
        with target.open(encoding="utf-8", newline="") as stream:
            text = stream.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise AgfError(f"Cannot read {target}: {exc}") from exc
    notes = _notes(text)
    old = notes[:-keep]
    archive = target.with_name(f"{target.stem}-archive{target.suffix}")
    moved = [text[start:end].rstrip("\r\n") + ("\r\n\r\n" if "\r\n" in text else "\n\n") for start, end in old]
    rest, last = [], 0
    for start, end in old:
        rest.append(text[last:start])
        last = end
    left = "".join(rest) + text[last:]
    result = {"file": str(target), "archive": str(archive), "notes": len(notes), "moved": len(old),
              "bytes_before": len(text.encode("utf-8")), "bytes_after": len(left.encode("utf-8"))}
    if not old:
        return {"status": "NOTHING_TO_MOVE", **result}
    if not apply:
        return {"status": "PREVIEW", **result, "next_steps": ["the same command with --apply"]}
    try:
        there = ""
        if archive.exists():
            with archive.open(encoding="utf-8", newline="") as stream:
                there = stream.read()
        with archive.open("a", encoding="utf-8", newline="") as stream:  # first the copy, then the shorter file
            stream.write("" if there else f"# Older checkpoints of {target.name}\n\n")
            stream.write("".join(note for note in moved if note not in there))  # a run that stopped in between left them there
        descriptor, temporary = tempfile.mkstemp(dir=target.parent, prefix=target.name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as stream:
                stream.write(left)
            shutil.copymode(target, temporary)
            os.replace(temporary, target)
        finally:
            Path(temporary).unlink(missing_ok=True)
    except (OSError, UnicodeDecodeError) as exc:
        raise AgfError(f"Cannot move the notes of {target}: {exc}") from exc
    return {"status": "MOVED", **result}


def register(subparsers):
    group = subparsers.add_parser("task", help="Old progress notes of a hand-off file")
    item = group.add_subparsers(dest="task_action", required=True).add_parser("tidy", help="Move old checkpoint notes out of a hand-off file, into an archive beside it")
    item.add_argument("path")
    item.add_argument("--keep", type=int, default=5, help="How many of the newest notes stay (default 5)")
    item.add_argument("--apply", action="store_true")
    item.set_defaults(func=lambda a: tidy(a.path, a.keep, a.apply))

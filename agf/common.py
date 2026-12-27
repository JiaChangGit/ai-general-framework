"""Small shared primitives. No subprocesses or writes at import time."""

from __future__ import annotations

import errno
import hashlib
import json
import os
from pathlib import Path
from typing import Any


class AgfError(Exception):
    """An actionable user-facing error."""


class PolicyError(AgfError):
    """A project policy blocked the operation; the CLI exits 5 and prints the report."""

    def __init__(self, message: str, result: dict | None = None):
        super().__init__(message)
        self.result = result or {}


def read_json(path: str | Path) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise AgfError(f"Cannot read JSON {path}: {exc}") from exc


def json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def user_folder(variable: str, *default: str) -> Path:
    """A folder of this user, such as XDG_DATA_HOME. A relative or empty value is ignored, as the XDG rules say: it would mean
    another folder in every place where a command runs, and what AGF deletes there could be somebody's (review 2026-12-27)."""
    given = Path(os.environ.get(variable) or "")
    return given if given.is_absolute() else Path.home().joinpath(*default)


def digest(path: str | Path) -> str:
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(256 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def within(root: str | Path, candidate: str | Path) -> Path:
    """Resolve containment, including existing symlinks; never infer permission."""
    base = Path(root).resolve()
    target = Path(candidate).resolve()
    if not target.is_relative_to(base):
        raise AgfError(f"Path is outside root {base}: {target}")
    return target


def write_text(path: str | Path, text: str, *, overwrite: bool = False) -> Path:
    """Create UTF-8/LF output; refuse existing output unless explicitly allowed."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with target.open("w" if overwrite else "x", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
    except OSError as exc:
        raise AgfError(f"Cannot write {target}: {exc}") from exc
    return target


class FileLock:
    """One process at a time between reading and writing (fcntl on POSIX, msvcrt on Windows); the system frees it when a process ends."""

    def __init__(self, path: Path):
        self.path = path

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+b")
        try:
            import fcntl
            fcntl.flock(self.handle, fcntl.LOCK_EX)
        except ImportError:
            import msvcrt
            while True:
                self.handle.seek(0)
                try:
                    msvcrt.locking(self.handle.fileno(), msvcrt.LK_LOCK, 1)
                    break
                except OSError as error:  # Windows gives up after ten seconds; POSIX waits, and so does this
                    if error.errno != errno.EDEADLK:
                        raise
        return self

    def __exit__(self, *args):
        try:
            import fcntl
            fcntl.flock(self.handle, fcntl.LOCK_UN)
        except ImportError:
            import msvcrt
            self.handle.seek(0)
            msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
        self.handle.close()

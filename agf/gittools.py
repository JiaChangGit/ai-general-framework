"""Git state for evidence and check fingerprints, read through Git itself. The `agf git` command was archived in Phase 6."""

from __future__ import annotations

import hashlib
from pathlib import Path

from .common import AgfError
from .execution import run_command


def git(repo, *arguments, accepted=(0,), max_chars=16000):
    result = run_command(["git", "-C", str(Path(repo).resolve()), *arguments], timeout=30, max_chars=max_chars)
    if result["exit_code"] not in accepted:
        raise AgfError(f"git {' '.join(arguments[:2])}: {result['stderr'].strip()}")
    return result


def snapshot(repo, exclude_paths=()):
    for path in exclude_paths:
        if not isinstance(path, str) or path.startswith("/") or ":" in path or ".." in path.split("/"):
            raise AgfError("Snapshot exclusions must be repository-relative paths.")
    pathspec = ["--", ".", *[f":(exclude,literal){path}" for path in exclude_paths]] if exclude_paths else []
    head = git(repo, "rev-parse", "--verify", "HEAD", accepted=(0, 128))
    status = git(repo, "status", "--porcelain=v1", "-z", *pathspec, max_chars=1000000)
    unstaged = git(repo, "diff", "--binary", "--no-ext-diff", "--no-textconv", *pathspec, max_chars=4000000)
    staged = git(repo, "diff", "--cached", "--binary", "--no-ext-diff", "--no-textconv", *pathspec, max_chars=4000000)
    if any(item["stdout_truncated"] for item in (status, unstaged, staged)):
        raise AgfError("Git state exceeds capture limit; use explicit evidence files and a smaller task scope.")
    if any(item["stdout_decode_errors"] for item in (head, status, unstaged, staged)):
        raise AgfError("Cannot reliably decode complete Git state as UTF-8; no repository identity was recorded.")
    return {"repo": str(Path(repo).resolve()), "head": head["stdout"].strip() if head["exit_code"] == 0 else None,
            "tracked_diff_sha256": hashlib.sha256((unstaged["stdout"] + "\x00" + staged["stdout"]).encode()).hexdigest(),
            "status_sha256": hashlib.sha256(status["stdout"].encode()).hexdigest(),
            "excluded_paths": list(exclude_paths),
            "limitation": "Untracked contents need explicit evidence entries; this records their status names only."}


def changed_paths(repo):
    names = set()
    for arguments in (("diff", "--name-only", "--no-renames", "--no-ext-diff", "--no-textconv", "-z"),
                      ("diff", "--cached", "--name-only", "--no-renames", "--no-ext-diff", "--no-textconv", "-z"),
                      ("ls-files", "--others", "--exclude-standard", "-z")):
        result = git(repo, *arguments, max_chars=1000000)
        if result["stdout_truncated"] or result["stdout_decode_errors"]:
            raise AgfError("Cannot reliably decode the complete Git path list.")
        names.update(name for name in result["stdout"].split("\x00") if name)
    return sorted(names)

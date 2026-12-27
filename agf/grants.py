"""Temporary grants that only the user can open (Phase 6; the six kinds since 2026-12-06 are in
studies/research-2026-11/Z8-grant-kinds.md, how to use them in docs/details/delivery.md).

The user runs `sudo agf-grant add <path> <kind> <duration> [USD]` in their own terminal. The grant is a JSON file
in GRANT_DIR, owned by root and writable by nobody else, so a model that runs as the user cannot forge one; the
sudo password never passes through a chat. This module only reads grants. The guard hook and the agf commands
that back up first (safe-git, safe-remote, safe-delete) ask it before acting, and every use is logged.

A model that tries sudo is counted per session; after SUDO_LIMIT attempts that session never gets a grant again.
These counters live in the user's state directory: the Claude Code guard protects them, other tools may not.
"""

from __future__ import annotations

import fnmatch
import json
import os
from pathlib import Path
import re
import stat
import time

from .common import user_folder

GRANT_DIR = Path("/etc/agf/grants")
ACTIONS = ("git", "push", "delete", "settings", "install", "spend")
MAX_SECONDS = 48 * 3600
MAX_SPEND_USD = 500.0
SUDO_LIMIT = 3
STATE = user_folder("XDG_STATE_HOME", ".local", "state") / "agf"


def _trusted(path: Path, owner_uid: int) -> bool:
    info = path.lstat()
    return info.st_uid == owner_uid and not stat.S_ISLNK(info.st_mode) and not info.st_mode & 0o022


def _trusted_file(path: Path, owner_uid: int) -> bool:
    info = path.lstat()
    return _trusted(path, owner_uid) and stat.S_ISREG(info.st_mode) and info.st_nlink == 1


def _trusted_parents(directory: Path, owner_uid: int) -> bool:
    """Every folder above the grants must be owned by root (or the expected owner) and not writable by others,
    except sticky folders such as /tmp; otherwise the whole grants folder could be swapped (review 2026-12-05)."""
    for parent in directory.resolve().parents:
        info = parent.lstat()
        if info.st_uid not in (0, owner_uid) or (info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX):
            return False
    return True


def active(project, action: str, *, session: str | None = None, now: float | None = None,
           directory: Path = GRANT_DIR, owner_uid: int = 0) -> dict | None:
    """The newest grant that lets `action` happen in `project` (or a folder inside it) right now, or None."""
    found = matching(project, action, session=session, now=now, directory=directory, owner_uid=owner_uid)
    return found[0] if found else None


def matching(project, action: str, *, session: str | None = None, now: float | None = None,
             directory: Path = GRANT_DIR, owner_uid: int = 0) -> list[dict]:
    """Every grant that lets `action` happen in `project` right now, newest first (agf-grant names files by time).

    A caller that needs more than the kind (safe-remote needs the recorded push address) picks from all of them:
    an older grant still running must not hide a newer one (2026-12-15)."""
    if action not in ACTIONS or os.name != "posix" or locked(session) or (not session and any_locked()):
        return []
    directory = Path(directory)
    try:
        if not directory.is_dir() or not _trusted(directory, owner_uid) or not _trusted_parents(directory, owner_uid):
            return []
        files = sorted(directory.glob("*.json"), reverse=True)
    except OSError:
        return []
    found = []
    target = Path(project).resolve()
    now = time.time() if now is None else now
    for path in files:
        try:
            if not _trusted_file(path, owner_uid):
                continue
            grant = json.loads(path.read_text(encoding="utf-8"))
            start, end, root = float(grant["created_at"]), float(grant["expires_at"]), Path(grant["project"])
            if grant.get("action") != action or not root.is_absolute() or not start <= now < end or end - start > MAX_SECONDS:
                continue
            if action == "spend" and not 0 < float(grant["amount_usd"]) <= MAX_SPEND_USD:
                continue
        except Exception:  # anything odd in a grant file means: not this grant (OverflowError, RecursionError, ...)
            continue
        if target == root or root in target.parents:
            found.append({**grant, "file": str(path)})
    return found


def spend_cap(project, *, session: str | None = None) -> float | None:
    """The US dollar limit of the user's active spend grant for `project`, or None."""
    grant = active(project, "spend", session=session)
    return float(grant["amount_usd"]) if grant else None


def _append(name: str, record: dict) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / name).open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, ensure_ascii=False) + "\n")


def record_use(grant: dict, tool: str, command: str, session: str | None = None) -> None:
    _append("grant-use.jsonl", {"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "grant": grant.get("id"), "action": grant.get("action"),
                                "project": grant.get("project"), "tool": tool, "session": session, "command": command[:300]})


def _attempts() -> dict:
    try:
        data = json.loads((STATE / "sudo-attempts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def why_off() -> str | None:
    """Why no grant counts at the moment although the user may have opened some, and how the user turns them on again."""
    if not any_locked():
        return None
    return (f"Every temporary grant is off, also the ones already open: a model tried sudo {SUDO_LIMIT} times or more in one session. "
            f"Only the user can lift this, after looking at what happened: delete {STATE / 'sudo-attempts.json'} in their own terminal.")


def meaning(text: str) -> str:
    """The sentence of a NO_GRANT answer; opening a grant does not help while the sudo count has switched them all off."""
    return " ".join(part for part in (why_off(), text) if part)


def note_sudo(session: str | None) -> int:
    """Count one sudo attempt by a model in this session; returns the new count."""
    data = _attempts()
    key = session or "unknown"
    data[key] = int(data.get(key, 0)) + 1
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / "sudo-attempts.json").write_text(json.dumps(data), encoding="utf-8")
    return data[key]


def locked(session: str | None) -> bool:
    return int(_attempts().get(session or "unknown", 0)) >= SUDO_LIMIT


def any_locked() -> bool:
    """A call that carries no session (an agf command run by a model) is refused once any session is locked."""
    return any(int(count) >= SUDO_LIMIT for count in _attempts().values() if str(count).isdigit())


# Claude Code's own permission rules are applied after the PreToolUse hooks, and a hook's "allow" does not lift a deny
# rule: on 2026-12-06 the guard let a granted push through and logged it, then `Bash(git push:*)` in the settings refused
# it. A grant can therefore never reach a command that a deny rule matches.
PUSH_SAMPLES = ("git push", "git push origin main", "rtk git push origin main")
MANAGED_SETTINGS = Path("/etc/claude-code/managed-settings.json")


def claude_settings(launch_dir=None, home: Path | None = None) -> list[Path]:
    """The settings files a Claude Code session started in `launch_dir` loads: the project's two files (only those of
    the start directory, not of folders above or below it; headless probes 2026-11-16), the user's and the managed one."""
    home = Path(home) if home is not None else Path.home()
    files = []
    if launch_dir:
        files += [Path(launch_dir) / ".claude" / "settings.json", Path(launch_dir) / ".claude" / "settings.local.json"]
    files += [home / ".claude" / "settings.json", MANAGED_SETTINGS]
    unique = []
    for path in files:
        if path not in unique:
            unique.append(path)
    return unique


def _settings(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _bash_rule_matches(rule: str, command: str) -> bool:
    """Whether a Claude Code permission rule such as Bash(git push:*), Bash(git push *) or Bash matches the command."""
    if rule.strip() in ("Bash", "Bash()"):
        return True
    found = re.fullmatch(r"\s*Bash\((.*)\)\s*", rule, re.S)
    if not found:
        return False
    inner = found.group(1).strip()
    if inner.endswith(":*"):
        prefix = inner[:-2].rstrip()
        return not prefix or command == prefix or command.startswith(prefix + " ")
    if "*" in inner:
        return fnmatch.fnmatchcase(command, inner)
    return command == inner


def claude_push_rules(launch_dir=None, home: Path | None = None) -> list[dict]:
    """Deny rules in the settings a session started in `launch_dir` loads that refuse `git push` whatever the guard and
    a grant say: [{"file": ..., "rule": ...}]."""
    blocking = []
    for path in claude_settings(launch_dir, home):
        deny = (_settings(path).get("permissions") or {}).get("deny") or []
        for rule in deny if isinstance(deny, list) else []:
            if isinstance(rule, str) and any(_bash_rule_matches(rule, sample) for sample in PUSH_SAMPLES):
                blocking.append({"file": str(path), "rule": rule})
    return blocking


def claude_has_guard(launch_dir=None, home: Path | None = None, name: str = "claude-guard-hook") -> bool:
    """Whether a session started in `launch_dir` runs the agf guard, or another one by its name, as a PreToolUse hook or as a plugin."""
    for path in claude_settings(launch_dir, home):
        settings = _settings(path)
        plugins = settings.get("enabledPlugins")
        if isinstance(plugins, dict) and any(on is True and plugin.split("@")[0] == {"claude-guard-hook": "agf-guard"}.get(name, name) for plugin, on in plugins.items()):
            return True
        entries = (settings.get("hooks") or {}).get("PreToolUse") or []
        for entry in entries if isinstance(entries, list) else []:
            hooks = entry.get("hooks") if isinstance(entry, dict) else None
            for hook in hooks if isinstance(hooks, list) else []:
                if isinstance(hook, dict) and name in str(hook.get("command", "")):
                    return True
    return False

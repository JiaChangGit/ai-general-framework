"""Read-only capability discovery and hash-checked project configuration.

Nothing installs dependencies or authenticates providers. Project writes are opt-in.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import stat
import sys
import time
import unicodedata
import uuid

from . import commands, grants, modules as catalog, profiles, standards, thirdparty, traces
from .commands import say
from .common import AgfError, PolicyError, digest, json_text, read_json, within
from .modules import BASIC, HOSTS, host_name


SOURCE = Path(__file__).resolve().parent.parent
MANIFEST = ".agf/manifest.json"
# Schema 2 (0.3.0) adds the module list and the lock; 0.3.0 still reads schema 1
# manifests and snapshots, so an older install migrates on its next update and
# rolls back to the bytes it had.
SCHEMA = 2
READABLE = (1, 2)
# Module names and content hashes only, so it is the same on every machine.
LOCK = ".agf/agf.lock"
# Written by the user, read before install and update; never written by agf.
POLICY = ".agf/policy.json"
# Append-only record of what agf did; history is not part of rollback.
EVENTS = ".agf/history/events.jsonl"
HANDOFF_SENTENCE = ("Before continuing earlier work, open each of these three paths directly (listings may hide folders; most projects have only one, "
                    "so a missing one is normal, and no `&&` between them): `.ai/HANDOFF.md`, `HANDOFF.md`, `docs/HANDOFF.md`. "
                    "None of them there: nothing to continue, so start on the request at once. "
                    "Otherwise read the newest one and run the checks it lists first; in a new conversation the first reply is then three lines (where the work stands, "
                    "what comes next, whether something waits for the user), and you wait for the user's go-ahead, even when the first message already says what to do. "
                    "A plain question is answered directly.")
DATA_MODES = ("personal", "commercial")  # agf ask may send project data in personal mode only; "off" sends nothing
RULES = ".agf/managed/project-rules.md"
# How to run agf, read on demand; the resident rules only point at it.
CLI_NOTE = ".agf/managed/agf-cli.md"
# The line of templates/project-rules.md that is only written when skills are installed.
SKILL_RULE = "- **skill。**"
# Claude Code loads these files and follows their @-imports.
# Codex, OpenCode and Antigravity (host "gemini") read AGENTS.md, which can only point to the rules. Antigravity also
# reads GEMINI.md but does not follow its @ lines (agy 1.5.25, 2026-12-06); Gemini CLI no longer signs in individuals.
IMPORT_ENTRIES = {"claude": ("CLAUDE.md", ".claude/CLAUDE.md")}
# A project's own AGENTS.md or CLAUDE.md is never rewritten. Each host also reads a second file of its own, which stays out
# of Git, so the rules arrive all the same. Tried on 2026-12-25 with Claude Code 2.1.347, Codex 0.177.4 (it reads the override
# in place of AGENTS.md, so the override names both), agy 1.5.29 and OpenCode 1.19.6 (a .opencode/ folder would make it download packages).
START = ".agf/managed/start.md"
_BOTH = f"Read `AGENTS.md` and `{RULES}` before you start; together they hold the rules for this project.\n{HANDOFF_SENTENCE}\n"
DOORS = {"claude": (".claude/rules/agf.md", f"@../../{RULES}\n"), "codex": ("AGENTS.override.md", _BOTH), "gemini": (".agents/rules/agf.md", _BOTH),
         "opencode": ("opencode.json", json.dumps({"$schema": "https://opencode.ai/config.json", "instructions": [START, RULES]}, indent=2) + "\n")}
# The last section of the rules: which guides are here, and what to do when the work needs one that is not.
PACKS_HEAD = "## 依工作讀的指引"
# Each host's own settings file with the hook that hands over between conversations (agf/steps.py). A file that is there
# already belongs to the person: it is left alone, and the notice says what to add.
STEP_HOOKS = {"claude": ".claude/settings.json", "codex": ".codex/hooks.json", "gemini": ".agents/hooks.json", "opencode": "opencode.json"}
CODEX_CONFIG = ".codex/config.toml"  # only in a strict project: the one switch for a search that no hook sees
EDITS = {"claude": "Edit|Write|MultiEdit|NotebookEdit|Bash|PowerShell", "codex": "apply_patch|Edit|Write|Bash", "gemini": "write_file|edit_file|write_to_file|replace_file_content|multi_replace_file_content|run_command"}  # their tools that can change a file
STEP_COMMAND = re.compile(r'"command": "(.*)",\n')  # the hook's command in the file that step_hook() makes
STEP_HOOK_NAMES = {"claude": "claude", "codex": "codex", "gemini": "antigravity"}
LIKES = ".agf/managed/guides/likes.md"
RUNTIME_SCRIPT = ".agf/managed/runtime/scripts/agf.py"
HOST_COMMANDS = {"claude": "claude", "codex": "codex", "gemini": "agy", "opencode": "opencode"}
HOST_NAMES = {"claude": "Claude Code", "gemini": "Antigravity", "codex": "Codex", "opencode": "OpenCode"}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _path(root: Path, name: str) -> Path:
    """Managed names are portable relative names; links never become write targets."""
    if not isinstance(name, str) or "\\" in name or ":" in name:
        raise AgfError(f"Invalid managed path: {name!r}")
    rel = PurePosixPath(name)
    if rel.is_absolute() or not rel.parts or any(p in ("..", ".") for p in rel.parts):
        raise AgfError(f"Invalid managed path: {name!r}")
    current = root
    for part in rel.parts:
        current = current / part
        if current.is_symlink():
            raise AgfError(f"Managed paths must not use symlinks: {current}")
    return within(root, current)


def _managed_name(name: str) -> bool:
    return isinstance(name, str) and (name in ("AGENTS.md", "CLAUDE.md", "GEMINI.md", LOCK, *(door for door, _ in DOORS.values()), *STEP_HOOKS.values(), CODEX_CONFIG) or name.startswith(
        (".agents/skills/", ".claude/skills/", ".agf/managed/")
    ))


def _manifest(root: Path) -> dict | None:
    path = _path(root, MANIFEST)
    if not path.exists():
        return None
    value = read_json(path)
    if not isinstance(value, dict) or value.get("version") not in READABLE:
        raise AgfError("Unsupported project manifest; inspect .agf/manifest.json before proceeding. "
                       f"This agf reads manifest schema {' and '.join(map(str, READABLE))}; a newer one needs a newer agf.")
    files = value.get("files")
    if not isinstance(files, dict) or not isinstance(value.get("hosts"), list):
        raise AgfError("Invalid project manifest structure.")
    if not isinstance(value.get("source"), str) or not value["source"]:
        raise AgfError("Invalid project source in manifest.")
    if "skills" in value and (not isinstance(value["skills"], list) or not all(isinstance(name, str) and name for name in value["skills"])):
        raise AgfError("Invalid skill selection in manifest.")
    if value.get("tools_mode", "copy") not in ("shared", "copy"):
        raise AgfError("Invalid tools_mode in project manifest.")
    if value["version"] >= 2 and (not isinstance(value.get("modules"), list) or not all(isinstance(name, str) and name for name in value["modules"])):
        raise AgfError("Invalid module list in project manifest.")
    third_party = value.get("third_party", {})
    if not isinstance(third_party, dict) or not all(isinstance(item, dict) and isinstance(item.get("commit"), str) for item in third_party.values()):
        raise AgfError("Invalid third_party record in project manifest.")
    for name, entry in files.items():
        if not _managed_name(name) or not isinstance(entry, dict):
            raise AgfError(f"Invalid manifest entry: {name}")
        _path(root, name)
        sha = entry.get("sha256")
        if not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
            raise AgfError(f"Invalid manifest digest: {name}")
    if any(host not in HOSTS for host in value["hosts"]):
        raise AgfError("Invalid host in project manifest.")
    transaction = value.get("transaction", "")
    if not isinstance(transaction, str) or len(transaction) != 32 or any(c not in "0123456789abcdef" for c in transaction):
        raise AgfError("Invalid manifest transaction ID.")
    return value


def _is_home(root: Path) -> bool:
    try:
        return root == Path.home().resolve()
    except (RuntimeError, OSError):  # no home directory to compare with
        return False


def _no_install(root: Path) -> str:
    if _is_home(root):
        return (f"No managed installation found at {root}. This is your home directory; do not install there: its rules "
                "would reach every project below it. Run the command again with --target set to the project's absolute path.")
    return (f"No managed installation found at {root}. If another project was meant, pass its absolute path with --target; "
            "if this one, look at agf install plan first, then use agf install exact.")


def _handed_over(root: Path, manifest: dict | None) -> dict | None:
    """The manifest without the settings files that changed since: Claude Code itself writes permissions into the one it finds, and
    that must not stop every later update. From then on such a file belongs to the person."""
    changed = [name for name in STEP_HOOKS.values() if name in (manifest or {}).get("files", {}) and _path(root, name).is_file()
               and digest(_path(root, name)) != manifest["files"][name]["sha256"]]
    return {**manifest, "files": {name: entry for name, entry in manifest["files"].items() if name not in changed}} if changed else manifest


def _drift(root: Path, manifest: dict | None) -> list[dict]:
    found = []
    for name, entry in (manifest or {}).get("files", {}).items():
        path = _path(root, name)
        actual = digest(path) if path.is_file() else None
        if actual != entry["sha256"]:
            found.append({"path": name, "expected": entry["sha256"], "actual": actual})
    return found


def _imports(file: Path) -> list[Path]:
    """@-imports outside code spans and fences, resolved relative to the importing file."""
    try:
        if file.stat().st_size > 1_000_000:
            return []
        text = file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    found, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        for token in re.findall(r"(?:^|\s)@(\S+)", re.sub(r"`[^`]*`", " ", line)):
            if "\x00" in token:
                continue
            target = Path(token.rstrip(".,;:)")).expanduser()
            found.append(target if target.is_absolute() else file.parent / target)
    return found


def _rules_state(root: Path, entry: str, follow: bool) -> str:
    """Whether one entry file imports the rules, only mentions them, or neither."""
    start = root / entry
    if not start.is_file():
        return "missing_file"
    if follow:
        rules, seen, frontier = (root / RULES).resolve(), set(), [start]
        for _ in range(5):  # Claude Code follows imports up to five hops from the entry
            following = []
            for file in frontier:
                key = file.resolve()
                if key in seen or not file.is_file():
                    continue
                seen.add(key)
                for target in _imports(file):
                    try:
                        reached = target.resolve() == rules
                    except (OSError, ValueError):
                        continue
                    if reached:
                        return "imported"
                    following.append(target)
            frontier = following
    try:
        mentioned = RULES in start.read_text(encoding="utf-8", errors="replace")
    except OSError:
        mentioned = False
    return "mentioned" if mentioned else "not_found"


def _import_state(root: Path, host: str) -> tuple[str, str]:
    states = [(name, _rules_state(root, name, follow=True)) for name in IMPORT_ENTRIES[host]]
    return next((item for item in states if item[1] == "imported"), states[0])


def _door(root: Path, host: str) -> str | None:
    """The host's second file, when it leads to the rules."""
    name = DOORS[host][0]
    try:
        return name if PurePosixPath(RULES).name in (root / name).read_text(encoding="utf-8", errors="replace") else None
    except OSError:
        return None


def _handoff_notices(root: Path, hosts: list[str]) -> list[str]:
    """OpenCode, Codex and Antigravity start from AGENTS.md; without a pointer they never see the last session's hand-off (Phase 5)."""
    readers = [host for host in hosts if host not in IMPORT_ENTRIES and not _door(root, host)]
    if not readers:
        return []
    try:
        text = _path(root, "AGENTS.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""
    if re.search(r"(?:^|[\s`(/])HANDOFF\.md", text, re.I):  # a file it can open, not the word
        return []
    names = " and ".join(HOST_NAMES[host] for host in readers)
    return [f"AGENTS.md does not point to a hand-off file, so {names} start without the last session's state. Add a sentence such as: {HANDOFF_SENTENCE}"]


def _rule_entries(root: Path, hosts: list[str]) -> tuple[list[dict], list[str]]:
    """Report whether each host's own entry file reaches the rules; never changes the exit code."""
    entries, warnings = [], []
    readers = [host for host in hosts if host not in IMPORT_ENTRIES]
    if readers:
        state = _rules_state(root, "AGENTS.md", follow=False)
        doors = {host: door for host in readers if state != "mentioned" and (door := _door(root, host))}
        entries += [{"path": door, "hosts": [host], "rules": "own_file"} for host, door in doors.items()]
        readers = [host for host in readers if host not in doors]
    if readers:
        entries.append({"path": "AGENTS.md", "hosts": readers, "rules": state})
        if state != "mentioned":
            names = " and ".join(HOST_NAMES[host] for host in readers)
            warnings.append(f"AGENTS.md does not mention {RULES}; {names} will not find the framework rules. Add a sentence that points to it, for example: Read `{RULES}` for this framework's working guidance.")
    for host in hosts:
        if host in IMPORT_ENTRIES:
            path, state = _import_state(root, host)
            if state != "imported" and (door := _door(root, host)):
                path, state = door, "imported"
            entries.append({"path": path, "hosts": [host], "rules": state})
            if state != "imported":
                warnings.append(f"{path} does not import {RULES}; {HOST_NAMES[host]} will not load the framework rules on its own. Add the line `@{RULES}` to {path} if every session should load them.")
    return sorted(entries, key=lambda entry: entry["path"]), warnings


CLAUDE_PROJECT_FILES = (".claude/settings.json", ".claude/settings.local.json", ".claude/skills", "CLAUDE.md")


def _launch_notices(root: Path, hosts: list[str]) -> tuple[list[dict], list[str]]:
    """Directories above the project that have their own Claude Code project files.

    Someone who starts Claude Code there gets that directory's settings, not this
    project's: the project's .claude/settings.json (permissions, hooks) is not
    loaded. Headless sessions of Claude Code 2.1.325 (2026-11-18) did not list the
    project's skills either. The home directory is skipped: ~/.claude is user-level."""
    if "claude" not in hosts:
        return [], []
    home = Path.home().resolve()
    found = []
    for parent in root.parents:
        if parent == home or parent == Path(parent.anchor):
            continue
        files = [name for name in CLAUDE_PROJECT_FILES if (parent / name).exists()]
        if files:
            found.append({"path": str(parent), "files": files})
    notices = [f"{item['path']} has its own Claude Code project files ({', '.join(item['files'])}). A session started there does not load "
               f"this project's .claude/settings.json (permissions, hooks), and headless sessions of Claude Code 2.1.325 did not list this "
               f"project's skills either. Start Claude Code from {root} to work on this project." for item in found]
    return found, notices + _push_rule_notices(root, found)


def _push_rule_notices(root: Path, parents: list[dict]) -> list[str]:
    """Start directories (this project and parents with Claude Code files) whose sessions stop git push only with a
    deny rule and run no guard hook. Such a rule matches the start of the command, so `git -C . push` passes it. With
    the guard the rules do no harm: a granted push runs inside `agf safe push`, which no Bash rule matches (2026-12-06)."""
    notices = []
    for start in [root, *(Path(item["path"]) for item in parents)]:
        # each start directory lists every rule it loads, user-level ones included (review 2026-12-06)
        rules = grants.claude_push_rules(start)
        if not rules or grants.claude_has_guard(start):
            continue
        listed = "; ".join(f"{rule['rule']} in {rule['file']}" for rule in rules)
        notices.append(f"Sessions started in {start} stop git push only with {listed}, and no guard hook runs there. Such a rule "
                       "matches the start of the command, so `git -C . push` passes it. Add the guard hook "
                       "(templates/claude-guard-settings.example.json); see docs/details/delivery.md.")
    return notices


def _preserved_notice(root: Path, name: str) -> str:
    kept = f"Preserved existing {name}; existing instructions are not rewritten."
    if name == "AGENTS.md":
        if _rules_state(root, name, follow=False) == "mentioned":
            return f"{kept} It already mentions {RULES}."
        return f"{kept} It does not mention {RULES}; Codex, OpenCode and Antigravity read AGENTS.md, so add a sentence that points to it if they should find the framework rules."
    host = next((host for host, names in IMPORT_ENTRIES.items() if names[0] == name), None)
    if host is None:  # GEMINI.md: Antigravity reads it as text and finds the rules through AGENTS.md
        return f"{kept} Antigravity does not follow its @ lines; it finds the framework rules through AGENTS.md."
    if _import_state(root, host)[1] == "imported":
        return f"{kept} It already imports {RULES}."
    return f"{kept} It does not import {RULES}, so {HOST_NAMES[host]} will not load the framework rules on its own. To load them in every session, add the line `@{RULES}`; agf install status warns until it is present."


# Installers that put the CLI outside PATH (Phase 0 found both on one machine).
# Relative to the home directory, or to a Windows user profile.
USER_INSTALLS = {"opencode": (".opencode/bin/opencode",), "claude": (".local/bin/claude", ".claude/local/claude")}
WINDOWS_INSTALLS = {"opencode": (".opencode/bin/opencode.exe",), "codex": ("AppData/Local/OpenAI/Codex/bin/*/codex.exe",)}
WINDOWS_DRIVE = Path("/mnt/c")
SHARED_PROFILES = {"Public", "Default", "Default User", "All Users"}


def _is_wsl() -> bool:
    try:
        return "microsoft" in Path("/proc/sys/kernel/osrelease").read_text(encoding="utf-8").lower()
    except OSError:
        return False


def _installs(host: str, on_path: str | None) -> list[dict]:
    """Where the host's CLI is, without running it: PATH, then known per-user locations."""
    found, seen = [], set()

    def add(path: Path | str, how: str) -> None:
        try:
            key = str(Path(path).resolve())
        except OSError:
            key = str(path)
        if key not in seen:
            seen.add(key)
            found.append({"path": str(path), "found_by": how})

    if on_path:
        add(on_path, "path")
    home = Path.home()
    if os.name != "nt":
        for relative in USER_INSTALLS.get(host, ()):
            candidate = home / relative
            if candidate.is_file() and os.access(candidate, os.X_OK):
                add(candidate, "user_install")
    profiles, how = [], "user_install"
    if os.name == "nt":
        profiles = [home]
    elif _is_wsl() and WINDOWS_INSTALLS.get(host):
        how = "windows_from_wsl"
        try:
            profiles = sorted(entry for entry in (WINDOWS_DRIVE / "Users").iterdir() if entry.name not in SHARED_PROFILES and entry.is_dir())
        except OSError:
            profiles = []
    for profile in profiles:
        for pattern in WINDOWS_INSTALLS.get(host, ()):
            try:
                matches = [match for match in profile.glob(pattern) if match.is_file()]
                matches.sort(key=lambda match: match.stat().st_mtime, reverse=True)
            except OSError:
                continue
            for match in matches[:3]:
                add(match, how)
    return found


def executable(host: str) -> str | None:
    """The host's program on PATH. The host "gemini" is Antigravity, whose program is agy; Gemini CLI had its own name."""
    return shutil.which(HOST_COMMANDS[host]) or shutil.which(host)


def _doctor_view(value: dict) -> list[str]:
    python = value["python"]
    rows = [f"Python {python['version']}: " + ("fine" if python["supported"] else "too old, 3.11 or later is needed")]
    for name, host in value["hosts"].items():
        rows.append(f"{name}: " + (host["executable"] or host["installs"][0]["path"] if host["found"] else "not found"))
    tools = value["optional_tools"]
    rows.append("Optional tools found: " + (", ".join(name for name, path in tools.items() if path) or "none"))
    if absent := [name for name, path in tools.items() if not path]:
        rows.append(f"Not found, needed only by some tasks: {', '.join(absent)}")
    return rows


def doctor(args: argparse.Namespace) -> dict:
    selected = HOSTS if args.host == "all" else (args.host,)
    hosts = {}
    for host in selected:
        program = executable(host)
        installs = _installs(host, program)
        hosts[host] = {
            "executable": program,
            "available_on_path": program is not None,
            "found": bool(installs),
            "installs": installs,
            "version": "not_checked",
            "authentication": "not_checked",
            "native_integration": "not_executed",
        }
        if any(item["found_by"] == "windows_from_wsl" for item in installs):
            hosts[host]["note"] = "A Windows program found from WSL: it runs through WSL interop, and paths passed to it need wslpath -w."
    project_info = None
    if getattr(args, "root", None):
        root = Path(args.root).resolve()
        if not root.is_dir():
            raise AgfError(f"Project directory is missing: {root}")
        markers = []
        for kind, marker in (("git", ".git"), ("svn", ".svn"), ("mercurial", ".hg")):
            for directory in (root, *root.parents):
                if (directory / marker).exists():
                    markers.append({"tool": kind, "metadata_root": str(directory)})
                    break
        project_info = {"root": str(root), "markers": markers, "hosting_platform": "not_determined",
                        "meaning": "Local markers only; use native tools to verify the working copy. No remote configuration or credentials were read."}
    count = sum(1 for host in hosts.values() if host["found"])
    missing = []
    if hosts.get("claude", {}).get("found"):
        start = project_info["root"] if project_info else None
        guards = {"agf": grants.claude_has_guard(start), "cc_safety_net": grants.claude_has_guard(start, name="cc-safety-net")}
        hosts["claude"]["guards"] = guards
        if not guards["cc_safety_net"]:
            missing.append("claude: CC Safety Net is not in its settings. The agf guard leaves to it: erasing a disk, reading keys and password files, and part of "
                           "deleting outside the project and of running scripts from the internet (docs/details/delivery.md).")
        if not guards["agf"]:
            missing.append("claude: the agf guard is not in its settings, so nothing stops a push, a pull request or a change to main (docs/details/delivery.md).")
    return {
        "command": "doctor", "platform": sys.platform, "status": "OK",
        "summary": f"{count} of {len(hosts)} hosts found on PATH or in known per-user install locations; none was run.",
        "python": {"executable": sys.executable, "version": sys.version.split()[0], "supported": sys.version_info >= (3, 11)},
        "hosts": hosts,
        "optional_tools": {name: shutil.which(name) for name in ("git", "svn", "gh", "glab", "rg", "fd", "fzf", "jq", "yq", "node", "docker", "kubectl",
                                                           "gdb", "gdb-multiarch", "strace", "perf", "qemu-system-aarch64", "ctags", "cscope", "cflow", "clangd",
                                                           "xxd", "pdftotext", "ocrmypdf", "tesseract", "diff-pdf", "pandoc", "mmdc", "drawio", "dot",
                                                           "shellcheck", "hyperfine")},
        "project": project_info,
        "scope": "Executable discovery, the guards named in Claude Code's settings and optional local project markers only; no CLI execution, sign-in check, installation, or network requests.",
        "next_steps": [f"{name}: not found; install it or put it on PATH if this project needs it." for name, host in hosts.items() if not host["found"]] + missing,
    }


def _user_rules() -> tuple[list[str], Path | None, list[int]]:
    """The user's own working rules from their private profile (2026-12-15: the owner's habits left the public rules), where
    they are, and the numbers of those left out because they look like a password or a key."""
    path = profiles.user_path()
    if not path.is_file():
        return [], None, []
    rules = profiles.load(path).get("rules", [])
    # One plain line each: no control characters and nothing splitlines() treats as a break (\r, \u2028 ...),
    # so a rule cannot add a heading or otherwise reshape the rules file (Codex review 2026-12-15).
    def one_line(item) -> bool:
        return (isinstance(item, str) and bool(item.strip()) and len(item) <= 400 and len(item.splitlines()) == 1
                and not any(unicodedata.category(char) in ("Cc", "Zl", "Zp") for char in item))
    if not isinstance(rules, list) or len(rules) > 30 or not all(one_line(item) for item in rules):
        raise AgfError(f"{path}: rules must be a list of at most 30 one-line texts of at most 400 characters, "
                       "without control characters; no files were changed.")
    secret = [number for number, item in enumerate(rules, 1) if profiles.secret_lines(item)]
    return [item.strip() for number, item in enumerate(rules, 1) if number not in secret], path, secret


def _likes(path: Path, ai_traces: str) -> tuple[bytes | None, str]:
    """The user's likes.md when it may go into a project, or why not. The content is never repeated."""
    if not path.is_file():
        return None, ""
    if ai_traces != "exclude":
        return None, "The user's own likes.md was not copied: this project keeps AI files in Git, and that list is private."
    data = path.read_bytes()
    try:
        text = data.decode("utf-8-sig")
        if "\0" in text:
            raise ValueError
    except ValueError:  # what cannot be read cannot be looked through: UTF-16 from a Windows shell, for one
        return None, f"{path} was not copied: it is not UTF-8 text. Save it as UTF-8 and run agf install update."
    if secret := profiles.secret_lines(text):
        return None, f"{path} was not copied: line {', '.join(map(str, secret))} looks like a password or a key. Take it out there and run agf install update."
    return data, ""


def _desired(source: Path, root: Path, hosts: list[str], old: dict | None, selected: list[str], tools_mode: str, ai_traces: str,
             registry: dict, third: dict | None = None, data_mode: str = "off", packs=(), standard: dict | None = None) -> tuple[dict, list[str]]:
    third = third or {}
    skills = source / "skills"
    if not skills.is_dir() or not (source / "scripts/agf.py").is_file():
        raise AgfError(f"Framework source is incomplete: {source}; skills/ and scripts/agf.py are required.")
    basic = registry[BASIC]
    owners = catalog.skill_owners(registry)
    files: dict[str, dict] = {}
    notices = []

    def add(name: str, data: bytes, origin: str, module: str = BASIC) -> None:
        _path(root, name)
        if not _managed_name(name):
            raise AgfError(f"Unsupported managed destination: {name}")
        files[name] = {"data": data, "source": origin, "sha256": _sha(data), "module": module}

    for name in selected:
        if not isinstance(name, str) or "/" in name or "\\" in name or name in ("", ".", "..") or name not in owners or not (skills / name / "SKILL.md").is_file():
            raise AgfError(f"Unknown or invalid skill in source: {name}. Available: {', '.join(sorted(owners)) or 'none'}.")
    for file in sorted(skills.rglob("*")):
        if not file.is_file() or any(part.startswith(".") or part == "__pycache__" for part in file.relative_to(skills).parts) or file.suffix == ".pyc":
            continue
        if file.relative_to(skills).parts[0] not in selected:
            continue
        within(source, file)
        if file.is_symlink():
            raise AgfError(f"Framework sources must not be symlinks: {file}")
        relative = file.relative_to(skills).as_posix()
        origin = file.relative_to(source).as_posix()
        add(f".agents/skills/{relative}", file.read_bytes(), origin)
        if "claude" in hosts:
            add(f".claude/skills/{relative}", file.read_bytes(), origin)
    # Third-party skills come from the reviewed checkout, and only the bytes whose hash matches the review.
    for name, item in sorted(third.items()):
        checkout = Path(item["path"])
        paths = thirdparty.paths_of(item["module"])
        for skill in item["module"]["skills"]:
            if skill in owners:
                raise AgfError(f"Third-party module {name} brings skill {skill}, which the framework already has; no files were changed.")
            if any(f".agents/skills/{skill}/" in path for path in files):
                raise AgfError(f"Two modules bring the skill {skill}; no files were changed.")
            for relative, expected in sorted(item["files"].items()):
                target = thirdparty.install_name(relative, {skill: paths[skill]})
                if not target:
                    continue  # the same rule agf install module vet uses to decide what it has to run
                current = checkout
                for part in PurePosixPath(relative).parts:
                    current = current / part
                    if current.is_symlink():
                        raise AgfError(f"Third-party module {name}: {relative} is a symlink; no files were changed.")
                data = current.read_bytes()
                if _sha(data) != expected:
                    raise AgfError(f"Third-party module {name} changed after its review ({relative}); vet it again. No files were changed.")
                origin = f"third-party:{name}@{item['commit'][:12]}:{relative}"
                add(f".agents/skills/{target}", data, origin)
                if "claude" in hosts:
                    add(f".claude/skills/{target}", data, origin)

    rules = source / basic["rules"]
    if not rules.is_file():
        raise AgfError(f"Missing framework project rules: {rules}")
    script = str(source / "scripts/agf.py") if tools_mode == "shared" else RUNTIME_SCRIPT
    mode_note = "原始框架目錄要保持可用" if tools_mode == "shared" else "離線快照，不需要原始框架目錄"
    # An update that names some skills keeps the others (see _plan), so look at what will stay installed.
    kept = {name.split("/")[2] for name in (old or {}).get("files", {}) if name.startswith(".agents/skills/")}
    has_skills = bool(selected) or bool(third) or any(name in owners and (skills / name / "SKILL.md").is_file() for name in kept)
    lines = rules.read_text(encoding="utf-8").rstrip().split("\n")
    instructions = "\n".join(line for line in lines if has_skills or not line.startswith(SKILL_RULE)) + "\n\n"
    own, own_path, secret_rules = _user_rules()
    if secret_rules:
        notices.append(f"{own_path}: rule {', '.join(map(str, secret_rules))} was left out: it looks like a password or a key, and rules are copied into the project. Take it out there.")
    if own:
        instructions += "使用者自己的設定（來自使用者的個人設定檔，不在框架裡）：\n" + "".join(f"- {item}\n" for item in own) + "\n"
        notices.append(f"Added {len(own)} rules from the user's own profile {own_path}.")
    where = "" if tools_mode == "shared" else "在專案根目錄"
    cli_note = (f"# 執行 agf\n\n工具模式：`{tools_mode}`（{mode_note}）。執行 `agf`：{where}用 Python 跑 `\"{script}\"`（`{_interpreter(source)} -B`；沒有這個命令時用 `python` 或 `py -3`）；"
                "skill 與指引裡的 `scripts/agf.py` 換成這個路徑，其餘參數不變。\n\n"
                "指引說的「框架根目錄」是這個路徑中 `scripts/` 的上一層。\n\n" + commands.note(data_mode in DATA_MODES) + "\n"
                "## 經驗紀錄\n\n同一件事卡住兩次以上、工具的結果誤導了判斷、規則互相衝突、使用者糾正了做法、花費明顯超出預期，當下記一筆；一個階段結束再記一筆總結。"
                "寫成 JSON（topics；context：project、task、environment、reproduce；evidence：observed、cause、evidence、confidence；"
                "suggestion：target、form、change、expected_effect、verify），執行 `agf start lesson add --input 檔案 --root 專案`。"
                "同一件事再發生時加 `--same-as 舊的 id`。紀錄只留在本機的 `.agf/lessons/`，不寫路徑、帳號、金鑰或對話原文。\n")
    if data_mode in DATA_MODES and catalog.by_option(registry, "--data-mode"):
        # Not in the resident rules since 2026-12-04 (Z6 P6): that sentence cost every session about 3.9k tokens
        # and no small chore was handed over.
        level = ("公開資料與專案資料（還沒 push 的改動、交接檔、筆記）可以送 `adapters/models.json` 裡量過的模型" if data_mode == "personal"
                 else "外部模型只收公開資料（已 push 到公開 repo 的檔、公開網頁）；專案資料只給 Claude")
        cli_note += ("\n## agf ask\n\n這台電腦沒有架模型閘道就略過這一段。快查公開的 repo、長文件的摘要、大量連結與格式核對，可以用 `agf ask --task 類別` 交給量過的免費模型；"
                     "改動的初審用 `agf ask --task review --deadline 900 --file 存成檔的diff --prompt \"列出真正的缺陷，每項附行號與後果\"`，意見逐條驗證，不能取代正式審查。"
                     f"這個專案的資料模式是「{'個人' if data_mode == 'personal' else '商用'}」：{level}；"
                     "私人資料（金鑰、`.env`、個人資料、對話紀錄、記憶檔）一律不送。\n")
    add(CLI_NOTE, cli_note.encode("utf-8"), "generated:agf-cli")
    if data_mode == "commercial" and not standards.strict(standard):  # the user, 2026-12-15: in a commercial product every licence is pointed out
        instructions += f"這是商用產品：{standards.LICENCES}\n"
    instructions += f"執行 `agf` 前先讀 `{CLI_NOTE}`。\n"
    instructions += "其他指引在 `.agf/managed/guides/`（writing、workflow、tools、delivery、practices），需要時才讀。\n"
    if ai_traces == "exclude":
        excluded = ("AI 工具檔已由 `.git/info/exclude` 排除，不要加進版本庫" if traces.is_toplevel(root) else
                    "AI 工具檔不要加進版本庫（成為 Git 專案後執行 `agf check traces exclude --apply` 與 `agf check traces hook --apply`）")
        instructions += ("這個專案不留 AI 痕跡：commit 訊息不加 AI 共同作者或「Generated with」一類的字樣；公開文件不提 AI 工具名稱，"
                         f"README 的 AI 使用說明照專案既有的那一段；{excluded}。commit 前用 `agf check traces` 檢查。\n")
    likes = profiles.user_path().with_name("likes.md")
    likes_data, why_not = _likes(likes, ai_traces)
    if why_not:
        notices.append(why_not)
    if likes_data is not None:
        add(LIKES, likes_data, "user:likes.md")
        instructions += "做給使用者看的成品（畫面、網頁、文章、教學、影片、程式的操作方式）動手前，先讀 `.agf/managed/guides/likes.md`：他喜歡什麼、不喜歡什麼、為什麼。\n"
    for name in (LIKES, RULES):  # installed before the check was there
        if name in (old or {}).get("files", {}) and (path := _path(root, name)).is_file() and profiles.secret_lines(path.read_text(encoding="utf-8", errors="replace")):
            notices.append(f"{name} in this project holds something like a password or a key. Updating takes it out, but .agf/history keeps the earlier copy for a rollback: change that password or key.")
    if ai_traces != "exclude":
        notices.append("This project keeps AI files in Git, so its own habits in .agf/profile.json go wherever the project goes: write nothing private there.")
    if standards.strict(standard):  # a section of its own, so that a change of the standard changes nothing else (_packs_only)
        instructions = instructions.rstrip("\n") + "\n\n" + standards.rules(standard)
    if section := _pack_section(registry, packs, f'{_interpreter(source)} -B "{script}"'):
        instructions = instructions.rstrip("\n") + "\n\n" + section
    add(RULES, instructions.encode("utf-8"), basic["rules"])
    for module in (BASIC, *sorted(packs)):
        for guide in registry[module]["guides"]:
            file = source / guide
            if not file.is_file():
                raise AgfError(f"Missing framework guide: {file}")
            within(source, file)
            if file.is_symlink():
                raise AgfError(f"Framework guides must not be symlinks: {file}")
            name = f".agf/managed/guides/{PurePosixPath(guide).name}"
            if name in files:
                if files[name]["source"] == guide and files[name]["module"] != module:
                    continue  # two packs may need the same guide; one copy serves both
                raise AgfError(f"Two guides of modules {files[name]['module']} and {module} share the file name {PurePosixPath(guide).name}.")
            add(name, file.read_bytes(), guide, module)

    # Copy mode is an explicit, hash-managed tools snapshot. Shared mode keeps
    # one source entry instead of copying the runtime to every project.
    # Only these source directories are copied; never recurse into target .agf.
    for directory in (basic["runtime"] if tools_mode == "copy" else ()):
        for file in sorted((source / directory).rglob("*")):
            relative = file.relative_to(source)
            if not file.is_file() or any(part.startswith(".") or part == "__pycache__" for part in relative.parts) or file.suffix == ".pyc":
                continue
            within(source, file)
            if file.is_symlink():
                raise AgfError(f"Framework runtime sources must not be symlinks: {file}")
            add(f".agf/managed/runtime/{relative.as_posix()}", file.read_bytes(), relative.as_posix())

    entries = {"AGENTS.md": "Read `.agf/managed/project-rules.md` for this framework's working guidance.\nFollow the destination project's requirements and the current user's task scope.\n"
                            + HANDOFF_SENTENCE + "\n"}
    if "claude" in hosts:
        entries["CLAUDE.md"] = "@AGENTS.md\n@.agf/managed/project-rules.md\n"
    if "gemini" in hosts:
        entries["GEMINI.md"] = "@AGENTS.md\n@.agf/managed/project-rules.md\n"
    managed = (old or {}).get("files", {})
    kept = [name for name in entries if _path(root, name).exists() and name not in managed]
    for name, text in entries.items():
        if name not in kept:
            add(name, text.encode("utf-8"), "generated:rule-entry")
    doors = {}
    for host in hosts:
        entry = IMPORT_ENTRIES[host][0] if host in IMPORT_ENTRIES else "AGENTS.md"
        reached = _import_state(root, host)[1] == "imported" if host in IMPORT_ENTRIES else _rules_state(root, entry, follow=False) == "mentioned"
        door, text = DOORS[host]
        if any((root / part).is_symlink() for part in (door, *map(str, list(PurePosixPath(door).parents)[:-1]))):
            continue  # a linked .claude belongs to the person's own arrangement; the notice below says which line to add
        if entry in kept and not reached and (door in managed or not _path(root, door).exists()):
            doors.setdefault(entry, []).append(f"{HOST_NAMES[host]} ({door})")
            if host == "opencode":
                text = _opencode_settings(Path(script) if tools_mode == "shared" else root / RUNTIME_SCRIPT, json.loads(text))
            add(door, text.encode("utf-8"), "generated:rule-entry")
            if host == "opencode":
                add(START, entries["AGENTS.md"].encode("utf-8"), "generated:rule-entry")
    unsafe = []
    for host in hosts:
        if host not in STEP_HOOKS or STEP_HOOKS[host] in files:
            continue
        name, text = STEP_HOOKS[host], step_hook(host, _interpreter(source), Path(script) if tools_mode == "shared" else root / RUNTIME_SCRIPT)
        if text is None:
            unsafe.append(HOST_NAMES[host])
            continue
        if host == "claude" and (more := standards.claude_settings(standard)):
            text = json.dumps({**json.loads(text), **more}, indent=2, ensure_ascii=False) + "\n"
        if any((root / part).is_symlink() for part in (name, str(PurePosixPath(name).parent))):
            continue
        if name in managed or not _path(root, name).exists():
            add(name, text.encode("utf-8"), "generated:step-hook")
        elif (STEP_COMMAND.search(text)[1] if host != "opencode" else json.loads(text)["plugin"][0]) not in _path(root, name).read_text(encoding="utf-8", errors="replace"):
            notices.append(f"Preserved existing {name}, so {HOST_NAMES[host]} does not get the hand-off page by itself and is not asked to record a step. "
                           f"To connect it, add this to the file: {json.dumps(json.loads(text), ensure_ascii=False)}")
    if "codex" in hosts and (text := standards.codex_settings(standard)):
        if any((root / part).is_symlink() for part in (CODEX_CONFIG, str(PurePosixPath(CODEX_CONFIG).parent))) or CODEX_CONFIG not in managed and _path(root, CODEX_CONFIG).exists():
            notices.append(f"Preserved existing {CODEX_CONFIG}. Codex searches the web where the guard cannot see it, so add this line there: {text.splitlines()[1]}")
        else:
            add(CODEX_CONFIG, text.encode("utf-8"), "generated:standard")
    readers = {"AGENTS.md": [host for host in hosts if host not in IMPORT_ENTRIES], "CLAUDE.md": ["claude"]}
    for name in kept:
        if name in doors and len(doors[name]) == len(readers[name]):
            notices.append(f"Preserved existing {name}; existing instructions are not rewritten. The rules load through a file of their own: {', '.join(doors[name])}.")
        else:
            notices.append(_preserved_notice(root, name))
    if unsafe:
        notices.append(f"{' and '.join(unsafe)}: no hand-off page at the start of a conversation, because the folder of the framework has a character "
                       "($, %, a quote) that a hook command cannot hold safely.")
    return files, notices


def _interpreter(source: Path) -> str:
    """install.sh puts a Python of its own in .tools/ on a computer that has none new enough."""
    own = source / ".tools/python3"
    return f'"{own}"' if own.exists() else "python" if os.name == "nt" else "python3"


def _opencode_settings(script: Path, value: dict | None = None) -> str:
    plugin = (script.parents[1] / "templates" / "opencode-step-plugin.js").as_uri()  # every odd character is written as %.., so none can be misread
    return json.dumps({"$schema": "https://opencode.ai/config.json", **(value or {}), "plugin": [plugin]}, indent=2) + "\n"


def step_hook(host: str, interpreter: str, script: Path) -> str | None:
    """The settings file that connects templates/step-hook.py for one host; None where a shell could misread the folder's name."""
    if host == "opencode":
        return _opencode_settings(script)
    # A missing script must stay silent: Python ends with 2 for it, and 2 is how a hook refuses a tool or holds a turn.
    file = (script.parents[1] / "templates" / "step-hook.py").as_posix()
    if any(mark in file for mark in "'\"\\$`%\n"):
        return None
    command = (f"{interpreter} -B -c \"import os,runpy,sys; p='{file}'; sys.argv=[p,'{STEP_HOOK_NAMES[host]}']; "
               "os.path.isfile(p) and runpy.run_path(p,run_name='__main__')\"")
    handler = {"type": "command", "command": command, "timeout": 20}
    if host == "gemini":  # a list of handlers under each event, and a name for the whole
        return json.dumps({"agf-steps": {"SessionStart": [handler], "PreToolUse": [{"matcher": EDITS[host], "hooks": [handler]}], "Stop": [handler]}}, indent=2, ensure_ascii=False) + "\n"
    more = {"PreCompact": [{"hooks": [handler]}], "StopFailure": [{"hooks": [handler]}]} if host == "claude" else {}
    return json.dumps({"hooks": {"SessionStart": [{"hooks": [handler]}], "PreToolUse": [{"matcher": EDITS[host], "hooks": [handler]}], "Stop": [{"hooks": [handler]}], **more}},
                      indent=2, ensure_ascii=False) + "\n"


def _pack_section(registry: dict, packs, command: str) -> str:
    """One row for each pack that is not here, so that the model notices when the work turns into something else, and for each guide that is."""
    known = catalog.packs(registry)
    if not known:
        return ""
    rows = []
    for name, module in sorted(known.items(), key=lambda item: (item[0] not in packs, item[0])):
        files = [f"`{PurePosixPath(guide).name}`" for guide in module["guides"]]
        if name not in packs:
            rows.append(f"| {module['pack']['when']} | 還沒裝：加裝 `{name}` |")
        elif module["pack"]["read"]:
            rows += [f"| {module['pack']['read'][guide]} | {file} |" for guide, file in zip(module["guides"], files)]
        else:
            rows.append(f"| {module['pack']['when']} | {'、'.join(files)} |")
    rows = list(dict.fromkeys(rows))  # two packs can bring the same guide
    # One table with one action in each row. As two lists, "installed" and "not installed", Claude Sonnet 5.6 went straight to work
    # on a small web page in a firmware project, while Codex and agy added the pack. The command is spelled out because Opus 5.6 typed
    # a bare `agf`, which this computer does not have (2026-12-25).
    return (f"{PACKS_HEAD}\n\n每次動手改檔之前，先在這張表找這次的工作，對到幾列就做幾列；很小的工作也一樣，拿不準就裝。"
            f"加裝不用先問，在專案資料夾執行 `{command} install --add 名稱`，跟使用者說一行，再讀它列出的指引。\n\n| 這次要 | 先讀（在 `.agf/managed/guides/`）|\n|---|---|\n" + "\n".join(rows) + "\n")


def _packs_only(root: Path, old: dict, desired: dict, registry: dict, before, after, data_mode: str, source: Path, standard: dict | None = None) -> dict:
    """Adding or taking out a pack changes that pack alone: a newer framework is never let in by the side door."""
    def guides(names):
        return {f".agf/managed/guides/{PurePosixPath(guide).name}" for name in names for guide in registry[name]["guides"]}
    changed = guides(set(before) ^ set(after)) - guides(set(before) & set(after)) | (guides(after) - set(old["files"]))
    if data_mode != old.get("data_mode", "off"):
        changed.add(CLI_NOTE)  # it says what may be sent to other models
    if (standard or standards.LOOSE) != (old.get("standard") or standards.LOOSE):
        changed |= {STEP_HOOKS["claude"], CODEX_CONFIG}
    result = {name: entry for name, entry in desired.items() if name in changed}
    for name, entry in old["files"].items():
        if name in changed or name == LOCK:
            continue
        path = _path(root, name)
        if not path.is_file():
            continue  # reported as drift
        data = path.read_bytes()
        if name == RULES:
            head = data.decode("utf-8", "replace").split("\n" + PACKS_HEAD)[0].split("\n" + standards.HEAD)[0].rstrip("\n")
            text = desired[RULES]["data"].decode("utf-8")
            if ".agf/managed/runtime/agf/install.py" not in old["files"]:  # a copy from before agf install existed cannot run it
                text = text.replace('"' + RUNTIME_SCRIPT + '"', f'"{source / "scripts/agf.py"}"')
            data = f"{head}\n\n{text[text.index(standards.HEAD if standards.HEAD in text else PACKS_HEAD):]}".encode("utf-8")
        result[name] = {"data": data, "sha256": _sha(data) if name == RULES else entry["sha256"], "source": entry.get("source", "preserved"),
                        "module": desired.get(name, {}).get("module", BASIC)}
    return result


def _module_of(name: str, entry: dict, owners: dict) -> str:
    if name.startswith((".agents/skills/", ".claude/skills/")):
        return owners.get(name.split("/")[2], BASIC)
    return entry.get("module", BASIC)


def _source_version(source: Path) -> dict | None:
    """The commit and day of the framework checkout, so that a later comparison can say how old an installation is."""
    from .gittools import git
    try:
        result = git(source, "--no-optional-locks", "log", "-1", "--format=%H %cs", accepted=(0, 128))
    except (AgfError, OSError):
        return None
    commit, _, day = result["stdout"].strip().partition(" ")
    return {"commit": commit, "date": day} if result["exit_code"] == 0 and day else None


def _enabled(registry: dict, skills: list[str], ai_traces: str, data_mode: str = "off", packs=()) -> list[str]:
    owners = catalog.skill_owners(registry)
    names = {BASIC, *packs} | {owners[skill] for skill in skills if skill in owners}  # a retired skill stays until the next update
    no_traces = catalog.by_option(registry, "--exclude-ai-traces")
    if ai_traces == "exclude" and no_traces:
        names.add(no_traces)
    routing = catalog.by_option(registry, "--data-mode")
    if data_mode in DATA_MODES and routing:
        names.add(routing)
    return sorted(names)


def _lock(registry: dict, enabled: list[str], desired: dict, tools_mode: str, third: dict | None = None) -> bytes:
    """Path-independent: shared mode's agf-cli.md and the hosts' settings files name this machine's checkout, so they stay out."""
    third = third or {}
    owners = catalog.skill_owners(registry)
    groups: dict[str, dict] = {name: {} for name in enabled}
    for name, entry in sorted(desired.items()):
        if name == LOCK or name in STEP_HOOKS.values() or (tools_mode == "shared" and name == CLI_NOTE):
            continue
        # The rules name this machine's checkout too, in the command that adds a pack; the lock leaves the place out.
        sha = _sha(re.sub(rb'(?:"[^"\n]*"|python3?) -B "[^"\n]*scripts[\\/]agf\.py"', b"agf", entry["data"])) if name == RULES else entry["sha256"]
        groups[_module_of(name, entry, owners)][name] = sha
    value = {"lock_version": 1, "agf_version": registry[BASIC]["version"],
             "modules": {name: {"version": registry[name]["version"], "files": len(groups[name]),
                                "sha256": _sha(json_text(groups[name]).encode("utf-8")),
                                **({"source": "third-party", "commit": third[name]["commit"]} if name in third else {})} for name in enabled}}
    return json_text(value).encode("utf-8")


def _third_definitions(third: dict) -> dict:
    """Registry-shaped definitions for third-party modules, from what their review recorded."""
    found = {}
    for name, item in third.items():
        module = item["module"]
        found[name] = {"name": name, "version": module["version"], "summary": module.get("summary"), "default": False, "option": None,
                       "rules": None, "guides": [], "runtime": [], "skills": list(module["skills"]), "requires": list(module.get("requires", [])),
                       "conflicts": list(module.get("conflicts", [])), "hosts": list(module.get("hosts", HOSTS)),
                       "permissions": list(module.get("permissions", [])), "maturity": module.get("maturity", "Draft"), "evidence": [],
                       "license": module.get("license"), "path": f"third-party:{name}"}
    return found


def _policy(root: Path) -> dict | None:
    path = _path(root, POLICY)
    if not path.exists():
        return None
    return catalog.validate_policy(read_json(path), POLICY)


def _plan(root: Path, source: Path, hosts: list[str], old: dict | None, selected: list[str], tools_mode: str, ai_traces: str,
          registry: dict, third: dict | None = None, data_mode: str = "off", dropped=frozenset(), packs=(), packs_before=None, standard: dict | None = None) -> tuple[dict, dict]:
    """packs_before is given when only the packs may change; everything else then keeps the bytes it has."""
    third = third or {}
    desired, notices = _desired(source, root, hosts, old, selected, tools_mode, ai_traces, registry, third, data_mode=data_mode, packs=packs, standard=standard)
    if packs_before is not None:
        desired, notices = _packs_only(root, old, desired, registry, packs_before, packs, data_mode, source, standard), []
    builtin_owners = catalog.skill_owners(registry)
    registry = {**registry, **_third_definitions(third)}
    owners = catalog.skill_owners(registry)
    drift = _drift(root, old)
    conflicts = []
    operations = []
    previous = (old or {}).get("files", {})
    # A targeted update refreshes only the requested skills. Preserve every other
    # installed skill, including its exact installed bytes and source metadata.
    for name, entry in previous.items():
        if name.startswith((".agents/skills/", ".claude/skills/")):
            skill = name.split("/")[2]
            if (skill not in selected and skill not in dropped and skill in builtin_owners and (source / "skills" / skill / "SKILL.md").is_file()
                    and not (name.startswith(".claude/") and "claude" not in hosts)):
                path = _path(root, name)
                if path.is_file():
                    desired[name] = {"data": path.read_bytes(), "sha256": entry["sha256"], "source": entry.get("source", "preserved")}
    # Enabling Claude must also expose retained, unrefreshed skills. Copy their
    # installed bytes, not a newer source version outside this targeted update.
    if "claude" in hosts:
        for name, entry in list(desired.items()):
            if name.startswith(".agents/skills/"):
                counterpart = ".claude/skills/" + name.removeprefix(".agents/skills/")
                if counterpart not in desired:
                    desired[counterpart] = dict(entry)
    # Both folders: a drifted .agents copy can leave only the .claude copy preserved.
    skills = sorted({name.split("/")[2] for name in desired if name.startswith((".agents/skills/", ".claude/skills/"))})
    enabled = _enabled(registry, skills, ai_traces, data_mode, packs)
    problems = catalog.selection_errors(registry, enabled)
    if problems:
        raise AgfError(f"Module selection is inconsistent: {'; '.join(problems)}. No files were changed.")
    for name in enabled:
        missing = [host for host in hosts if host not in registry[name]["hosts"]]
        if missing:
            notices.append(f"Module {name} does not declare support for {', '.join(HOST_NAMES[host] for host in missing)}.")
    lock = _lock(registry, enabled, desired, tools_mode, third)
    desired[LOCK] = {"data": lock, "source": "generated:lock", "sha256": _sha(lock)}
    policy = _policy(root)
    violations = catalog.policy_violations(registry, enabled, policy)
    for name, entry in desired.items():
        path = _path(root, name)
        if name in previous:
            action = "keep" if previous[name]["sha256"] == entry["sha256"] else "update"
        elif path.exists():
            conflicts.append({"path": name, "reason": "existing unmanaged destination"})
            action = "conflict"
        else:
            action = "create"
        operations.append({"path": name, "action": action, "source": entry["source"], "sha256": entry["sha256"]})
    for name in previous.keys() - desired.keys():
        skill = name.split("/")[2] if name.startswith((".agents/skills/", ".claude/skills/")) else None
        retired = skill is not None and (skill not in owners or not (source / "skills" / skill / "SKILL.md").is_file())
        operations.append({"path": name, "action": "retire" if retired else "remove", "source": previous[name].get("source")})
    folded: dict[str, str] = {}
    for name in desired:
        key = name.casefold()
        if key in folded and folded[key] != name:
            conflicts.append({"path": name, "reason": f"portable case collision with {folded[key]}"})
        folded[key] = name
    report = {
        "command": "project", "target": str(root), "source": str(source),
        "mode": "update" if old else "install", "hosts": hosts, "applied": False,
        "tools_mode": tools_mode, "previous_tools_mode": old.get("tools_mode", "copy") if old else None,
        "ai_traces": ai_traces, "ai_traces_exclude": traces.exclude(root) if ai_traces == "exclude" else None, "data_mode": data_mode, "standard": standard or dict(standards.LOOSE),
        "refresh_skills": selected,
        "available_skills": sorted(skill for skill in builtin_owners if (source / "skills" / skill / "SKILL.md").is_file()),
        "modules": enabled,
        "migration": {"from": old["version"], "to": SCHEMA} if old and old["version"] != SCHEMA else None,
        "policy": {"path": POLICY, "present": policy is not None, "deny": (policy or {}).get("deny", []), "violations": violations,
                   "meaning": "Compared with each module's declared permissions before install and update; not enforced while tools run."},
        "operations": sorted(operations, key=lambda item: item["path"]),
        "drift": drift, "conflicts": conflicts, "notices": notices,
        "ready": not drift and not conflicts and not violations,
        "outside_managed_files": _outside(root, ai_traces, (old or {}).get("ai_traces")),
        "scope": "Managed rules, skills and guides; shared references the source tools, copy includes a Python tools snapshot. "
                 "Outside them only what outside_managed_files lists is written. No host settings, guard, "
                 "dependencies or credentials are installed.",
    }
    return report, desired


def _outside(root: Path, mode: str, before: str | None) -> list[str]:
    """What install or update writes outside the managed files (2026-12-15: the preview used to say no hooks are installed)."""
    found = []
    if mode == "exclude":
        block, hook = traces.exclude(root), traces.hook(root)
        if block["status"] in ("WOULD_ADD", "WOULD_UPDATE"):
            found.append(f"{block['exclude_file']}: a marked block that keeps AI tool files (CLAUDE.md, AGENTS.md, .claude/, .agents/, .agf/, .ai/ ...) "
                         "out of Git; it belongs to this clone and is never committed")
        if hook["status"] in ("WOULD_ADD", "WOULD_UPDATE"):
            found.append(f"{hook['hook']}: a commit-msg hook that refuses commit messages with AI co-author lines")
        if found:
            found.append("--keep-ai-traces leaves these out; on an update it also removes them")
    elif before == "exclude":
        block, hook = traces.remove(root), traces.hook(root, remove=True)
        found += [f"{item}: removed, because --keep-ai-traces was chosen" for item, status in
                  ((block.get("exclude_file"), block["status"]), (hook.get("hook"), hook["status"])) if status == "WOULD_REMOVE"]
    return found


def _replace_bytes(path: Path, data: bytes) -> tuple[int, int] | None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".agf-" + uuid.uuid4().hex + ".tmp")
    created = False
    identity = None
    try:
        if os.name == "posix":
            try:
                previous_mode = stat.S_IMODE(path.stat().st_mode)
            except FileNotFoundError:
                previous_mode = None
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            created = True
            try:
                identity = _identity(os.fstat(descriptor))
            except OSError:
                pass
            try:
                stream = os.fdopen(descriptor, "wb")
            except BaseException:
                os.close(descriptor)
                raise
            with stream:
                stream.write(data)
                stream.flush()
                if previous_mode is not None:
                    os.fchmod(stream.fileno(), previous_mode)
        else:
            stream = temporary.open("xb")
            created = True
            with stream:
                try:
                    identity = _identity(os.fstat(stream.fileno()))
                except (OSError, AttributeError):
                    pass
                stream.write(data)
        os.replace(temporary, path)
        return identity
    finally:
        if created and identity is not None and temporary.exists() and _identity(temporary.lstat()) == identity:
            temporary.unlink()


def _content(path: Path) -> bytes | None:
    if path.is_file():
        return path.read_bytes()
    if path.exists() or path.is_symlink():
        raise AgfError(f"Destination is not a regular file: {path}")
    return None


def _identity(info) -> tuple[int, int] | None:
    # Some filesystems do not provide a useful file ID; never infer ownership.
    return (info.st_dev, info.st_ino) if info.st_ino else None


def _open_create(path: Path, private: bool):
    if private and os.name == "posix":
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            return os.fdopen(descriptor, "wb")
        except BaseException as exc:
            os.close(descriptor)
            if isinstance(exc, OSError):
                raise AgfError(f"Cannot open newly created file {path}; it may remain and needs inspection: {exc}") from exc
            raise
    return path.open("xb")


def _write_snapshot(root: Path, path: Path, text: str) -> None:
    directory = _path(root, ".agf/history")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with _open_create(path, private=True) as stream:
            stream.write(text.encode("utf-8"))
    except (OSError, AgfError) as exc:
        # No project mutations have started. Do not remove an ambiguous file.
        raise AgfError(f"Cannot write rollback snapshot {path}; project changes were not started; inspect any partial snapshot: {exc}") from exc


def _write_checked(root: Path, name: str, expected: bytes | None, data: bytes | None, touched: dict) -> None:
    """Recheck each destination; exclusive create protects an absent path.

    This narrows concurrent edits but cannot make a comparison and replace
    atomic against another process. Never treat this as a filesystem lock.
    """
    path = _path(root, name)
    if _content(path) != expected:
        raise AgfError(f"Destination changed during operation: {name}")
    if expected == data:
        return
    if data is None:
        touched[name] = (expected, None)
        path.unlink()
    elif expected is None:
        path.parent.mkdir(parents=True, exist_ok=True)
        created = False
        identity = None
        try:
            with _open_create(path, private=name.startswith(".agf/")) as stream:
                created = True
                try:
                    identity = _identity(os.fstat(stream.fileno()))
                except (OSError, AttributeError):
                    pass
                stream.write(data)
        except (OSError, AgfError):
            # Preserve an independent creator's file when exclusive open fails.
            # A partially created file can be cleaned only when it still looks
            # like the bytes this write attempted; otherwise leave it for review.
            if created:
                try:
                    actual = _content(_path(root, name))
                    touched[name] = (None, actual if actual is not None and data.startswith(actual) else data, identity)
                except (OSError, AgfError):
                    touched[name] = (None, data, identity)
            raise
        touched[name] = (None, data, identity)
    else:
        # Register before replacement so recovery also handles a failure raised
        # after the filesystem changed, without overwriting an unrelated edit.
        touched[name] = (expected, data, None)
        identity = _replace_bytes(path, data)
        touched[name] = (expected, data, identity)


def _recover(root: Path, touched: dict) -> list[str]:
    """Undo our completed writes only if they still contain what we wrote."""
    failures = []
    for name, operation in reversed(list(touched.items())):
        prior, written = operation[:2]
        try:
            actual = _content(_path(root, name))
            if actual == prior:
                continue
            if len(operation) == 3:
                owner = operation[2]
                current = _identity(_path(root, name).lstat())
                if owner is None or current != owner:
                    failures.append(f"{name}: partial file ownership cannot be confirmed; preserved")
                    continue
            if actual != written:
                failures.append(f"{name}: changed after our write; preserved")
                continue
            _write_checked(root, name, written, prior, {})
        except (OSError, AgfError) as exc:
            failures.append(f"{name}: {exc}")
    return failures


def first_mode(root: Path) -> str:
    """The data mode of a new project: sending is allowed, unless the project around it is stricter. Otherwise an AI could
    install AGF in a folder of a commercial product and send that folder's files (review 2026-12-25)."""
    from . import ask
    return ask.mode_of(root.parent)


def _write_down(root: Path, standard: dict | None, report: dict) -> None:
    try:
        standards.remember(root, standard)
    except OSError as error:  # the project itself is done; what is missing is only the help for commands that read a whole tree
        report.setdefault("notices", []).append(f"Could not write {standards.written_down()} ({type(error).__name__}), so the guard does not notice commands that read this project from a folder above it.")


def project(args: argparse.Namespace) -> dict:
    if getattr(args, "computer", False):
        from . import leave  # it uses this module
        return leave.computer(args)
    root = Path(args.target).resolve()
    if not root.is_dir():
        raise AgfError(f"Target must be an existing project directory: {root}")
    old = _manifest(root)
    if args.operation == "status":
        old = _handed_over(root, old)
        drift = _drift(root, old)
        tools_mode = old.get("tools_mode", "copy") if old else None
        entry = Path(old["source"]) / "scripts/agf.py" if tools_mode == "shared" else root / ".agf/managed/runtime/scripts/agf.py"
        tools_available = old is not None and entry.is_absolute() and entry.is_file()
        rule_entries, warnings = _rule_entries(root, (old or {}).get("hosts", []))
        parents, launch_notices = _launch_notices(root, (old or {}).get("hosts", []))
        modules = _modules_of(old)
        findings = [{"kind": "drift", **item} for item in drift] + [{"kind": "warning", "message": text} for text in warnings]
        if old is not None and not tools_available:
            findings.append({"kind": "tools_unavailable", "message": f"The {tools_mode} tools entry is missing: {entry}"})
        third_failed = []
        for name, recorded in sorted((old or {}).get("third_party", {}).items()):
            problem = _third_problem(name, recorded)
            if problem:
                third_failed.append(name)
                findings.append({"kind": "third_party", "module": name, "message": problem})
        next_steps = []
        if old is None:
            next_steps.append(_no_install(root))
        elif drift:
            next_steps.append("Inspect the drifted files; keep or move local edits, then rerun agf install status.")
        elif third_failed:
            next_steps.append(f"Third-party modules {', '.join(third_failed)} no longer match their review. agf install update --apply removes them; "
                              "vet the checkout again to bring one back.")
        elif old["version"] != SCHEMA:
            next_steps.append(f"Run agf install update --target {_quote(root)} to preview the migration to manifest schema {SCHEMA}, then add --apply.")
        else:
            from . import install  # it is built on this module
            next_steps += [note for note in [install.reminder(root)] if note]
        return {"command": "project status", "target": str(root), "installed": old is not None,
                "status": "NOT_INSTALLED" if old is None else "DRIFT" if drift else "THIRD_PARTY_FAILED" if third_failed
                          else "TOOLS_UNAVAILABLE" if not tools_available else "CLEAN",
                "summary": "No managed installation." if old is None else f"{len(old['files'])} managed files, {len(drift)} drifted; manifest schema {old['version']}.",
                "findings": findings, "changes": [], "next_steps": next_steps, "paths": _paths(root),
                "schema": (old or {}).get("version"), "migration_needed": bool(old) and old["version"] != SCHEMA, "modules": modules,
                "rule_entries": rule_entries, "warnings": warnings,
                "parent_claude_dirs": parents, "launch_notices": launch_notices,
                "handoff_notices": _handoff_notices(root, (old or {}).get("hosts", [])) if old else [],
                "hosts": (old or {}).get("hosts", []), "managed_files": len((old or {}).get("files", {})),
                "drift": drift, "clean": old is not None and not drift,
                "tools_mode": tools_mode, "tools_available": tools_available,
                "ready": old is not None and not drift and tools_available,
                "skills": (old or {}).get("skills", []), "ai_traces": (old or {}).get("ai_traces", "keep") if old else None,
                "data_mode": (old or {}).get("data_mode", "off") if old else None, "standard": (old.get("standard") or dict(standards.LOOSE)) if old else None,
                "third_party": (old or {}).get("third_party", {}),
                "source": (old or {}).get("source"), "_exit_code": 1 if drift or third_failed or (old and not tools_available) else 0}
    if args.operation in ("rollback", "uninstall"):
        done = (_rollback if args.operation == "rollback" else _uninstall)(root, old, args.apply)
        if args.apply:
            _write_down(root, (_manifest(root) or {}).get("standard"), done)
        return done
    old = _handed_over(root, old)
    removing, drop_third, released = set(), set(), []
    if args.operation == "remove":  # an update without these skills (round 4, 2026-12-19)
        if old is None:
            raise AgfError(_no_install(root))
        removing, drop_third, released = _removal(root, old, getattr(args, "skill", None) or [])
        old = {**old, "files": {name: entry for name, entry in old["files"].items() if name not in released}}
        args = argparse.Namespace(**{**vars(args), "operation": "update", "skill": [], "module": None})
    if args.operation == "install" and old is not None:
        raise AgfError("Framework already managed here; use agf install update or agf install plan.")
    if args.operation == "update" and old is None:
        raise AgfError(_no_install(root))
    recorded_source = (old or {}).get("source")
    if not args.source and recorded_source and not Path(recorded_source).is_absolute():
        raise AgfError("Recorded framework source is not a native absolute path in this environment. Provide --source with an accessible checkout; no implicit path conversion was attempted.")
    source = Path(args.source or recorded_source or SOURCE).resolve()
    hosts = sorted(set(args.host or (old or {}).get("hosts") or ["opencode"]))
    installed_skills = old["skills"] if old and "skills" in old else sorted({name.split("/")[2] for name in (old or {}).get("files", {}) if name.startswith(".agents/skills/")})
    if not (source / "skills").is_dir():
        raise AgfError(f"Framework source is unavailable or incomplete: {source}. Provide --source with a complete framework checkout; no project files were changed.")
    registry = catalog.load(source)
    owners = catalog.skill_owners(registry)
    available = {skill for skill in owners if (source / "skills" / skill / "SKILL.md").is_file()}
    # A skill still in the source but without a module would otherwise be retired (deleted) by the update.
    orphans = [skill for skill in installed_skills if skill not in owners and (source / "skills" / skill / "SKILL.md").is_file()]
    if orphans:
        raise AgfError(f"Installed skills {', '.join(orphans)} are in the source but have no module; add "
                       f"{', '.join(f'modules/{skill}/module.json' for skill in orphans)} to the framework source. No files were changed.")
    requested = getattr(args, "skill", None)
    named, third_named, empty, named_packs = [], [], [], set()
    for name in getattr(args, "module", None) or []:
        if name in registry:
            if registry[name]["scope"] == "framework":
                raise AgfError(f"Module {name} describes the framework repository itself and is never installed into a project.")
            if registry[name]["option"]:
                raise AgfError(f"Module {name} is turned on with {registry[name]['option']}, not --module.")
            named += registry[name]["skills"]
            if registry[name]["pack"]:
                named_packs.add(name)
            elif not registry[name]["skills"]:
                paths = [path for item in registry[name]["components"] for path in item["paths"]]
                empty.append(f"Module {name} has nothing to install yet" + (f"; read {', '.join(paths)} in the framework instead." if paths else "."))
        else:
            third_named.append(name)
    base = requested if requested is not None else (set(installed_skills) & available if old else [])
    selected = sorted(set(base) | set(named))
    # Use-time check: every third-party module, named now or installed before, must still match its review.
    accept = set(getattr(args, "accept_warn", None) or [])
    previous_third = (old or {}).get("third_party", {})
    third, blocked, removed = {}, [], []
    for name in sorted((set(third_named) | set(previous_third)) - drop_third):
        accepted = name in accept or bool(previous_third.get(name, {}).get("accepted_warn"))
        entry, problem = thirdparty.usable(name, accepted)
        if problem and name in third_named:
            blocked.append({"module": name, "problem": problem})
        elif problem:
            removed.append(f"Third-party module {name} failed its use-time check ({problem}); this update removes its files. Vet it again to bring it back.")
        else:
            third[name] = dict(entry, accepted_warn=accepted)
    tools_mode = getattr(args, "tools", None) or (old.get("tools_mode", "copy") if old else "shared")
    # New projects leave no AI traces by default; older installs keep what they recorded until asked.
    ai_traces = getattr(args, "ai_traces", None) or ((old.get("ai_traces", "keep") if old else "exclude"))
    # New projects send mechanical work to free models in personal mode; older installs stay off until asked (2026-11-29).
    # A folder in a strict project is strict too; what may be sent follows from the standard, and can only be made less.
    standard = getattr(args, "standard", None) or (old.get("standard") if old else standards.of(root))
    data_mode = getattr(args, "data_mode", None) or ((old.get("data_mode", "off") if old else first_mode(root)))
    if standards.strict(standard):
        from . import ask
        data_mode = max(data_mode, standards.data_mode(standard), key=ask.STRICTNESS.get)
    routing = catalog.by_option(registry, "--data-mode")
    known_packs = set(catalog.packs(registry))
    packs_before = set((old or {}).get("modules") or []) & known_packs
    chosen = getattr(args, "packs", None)
    packs = set(chosen) if chosen is not None else packs_before | named_packs
    if data_mode in DATA_MODES and routing in known_packs:
        packs.add(routing)
    elif chosen is None and old and old.get("data_mode") in DATA_MODES:
        packs.discard(routing)  # --data-mode off takes the pack out that the mode had brought; without a mode it is only a guide
    only = bool(old) and bool(getattr(args, "packs_only", False))
    report, desired = _plan(root, source, hosts, old, selected, tools_mode, ai_traces, registry, third, data_mode=data_mode, dropped=removing,
                            packs=packs, packs_before=packs_before if only else None, standard=standard)
    report["packs"] = sorted(packs)
    if getattr(args, "sink", None) is not None:  # agf install compares the contents, not only the names
        args.sink.update(desired)
    report["notices"] = removed + empty + report["notices"]
    if removing:
        report.update(removing=sorted(removing), kept_changed=released)
        if released:
            report["notices"].append(f"Kept {len(released)} files you changed; they are no longer managed: {', '.join(released[:8])}"
                                     + (" ..." if len(released) > 8 else ""))
        other = [item["path"] for item in report["operations"] if item["action"] != "keep" and item["path"] != LOCK
                 and not (item["path"].startswith((".agents/skills/", ".claude/skills/")) and item["path"].split("/")[2] in removing)]
        if other:
            report["notices"].append(f"This also refreshes {len(other)} framework files from the source, as agf install update would: {', '.join(other[:5])}")
    if old is None and data_mode == "personal" and routing in report["modules"]:
        report["notices"].append("agf ask runs in personal mode here: files not yet published may go to the free models listed in adapters/models.json, "
                                 "and some of their providers may use them to improve their products. For a commercial product, pass "
                                 "--data-mode commercial (they get published files only; other project files can go only to the Claude fallback) or --data-mode off.")
    third_record = {name: {"commit": item["commit"], "version": item["version"], "accepted_warn": item["accepted_warn"]}
                    for name, item in sorted(third.items()) if name in report["modules"]}
    report["gate"] = {"third_party": [{"module": name, **record} for name, record in third_record.items()], "blocked": blocked,
                      "built_in": "not scanned at install; the framework repository is scanned in CI (Gitleaks, Zizmor) and with agf safe scan"}
    if blocked:
        report["ready"] = False
    if old is None and _is_home(root):
        report["notices"].append("The target is your home directory: rules installed here reach every project below it. "
                                 "Pass --target with the project's absolute path instead.")
    violations = report["policy"]["violations"]
    _finish(report, root, args)
    if not args.apply or args.operation == "plan":
        report["_exit_code"] = 5 if violations or blocked else 0 if report["ready"] else 1
        return report
    if blocked:
        report.update(_event(root, "gate_block", None, report["modules"], registry, blocked=blocked))
        raise PolicyError("Blocked by the security gate: " + "; ".join(item["problem"] for item in blocked) + ". No files were changed.", report)
    if violations:
        report.update(_event(root, "policy_block", None, report["modules"], registry, violations=violations))
        denied = ", ".join(f"{item['module']} ({item['permission']})" for item in violations)
        raise PolicyError(f"Blocked by {POLICY}: it denies {denied}. No files were changed.", report)
    if not report["ready"]:
        raise AgfError("Configuration blocked by local drift or an existing unmanaged file; inspect agf install plan. No files were changed.")
    changed = [item for item in report["operations"] if item["action"] != "keep"]
    if (not changed and old and old["version"] == SCHEMA and old.get("hosts") == hosts and old.get("source") == str(source)
            and old.get("tools_mode", "copy") == tools_mode and old.get("ai_traces", "keep") == ai_traces and old.get("third_party", {}) == third_record
            and old.get("data_mode", "off") == data_mode and (old.get("standard") or standards.LOOSE) == (standard or standards.LOOSE)):
        report.update({"applied": False, "unchanged": True, "status": "UNCHANGED", "summary": "Already up to date; no transaction was written."})
        return report
    before = {}
    for item in changed:
        name = item["path"]
        data = _content(_path(root, name))
        if item["action"] == "create" and data is not None:
            raise AgfError(f"Destination appeared after planning: {name}; no files were changed.")
        before[name] = data
    manifest_path = _path(root, MANIFEST)
    previous_bytes = manifest_path.read_bytes() if old else None
    transaction = uuid.uuid4().hex
    # The absolute source stays here: Git hooks and OpenCode plugins installed by
    # earlier versions read it on every run (templates/git-hook.py, opencode-plugin.js).
    new_manifest = {"version": SCHEMA, "source": str(source), "hosts": hosts, "tools_mode": tools_mode, "ai_traces": ai_traces, "data_mode": data_mode, "standard": standard or dict(standards.LOOSE),
                    "skills": sorted({name.split("/")[2] for name in desired if name.startswith(".agents/skills/")}),
                    "modules": report["modules"], "third_party": third_record, "transaction": transaction,
                    "source_version": (old.get("source_version") if only else _source_version(source)),
                    "source_fingerprint": _sha(json_text({name: entry["sha256"] for name, entry in sorted(desired.items())}).encode("utf-8")),
                    "files": {name: {"sha256": entry["sha256"], "source": entry["source"]} for name, entry in desired.items()}}
    created_dirs = sorted({parent for item in changed if item["action"] == "create" for parent in _new_parents(root, item["path"])},
                          key=lambda name: (-name.count("/"), name))
    snapshot = {"version": SCHEMA, "before_manifest": base64.b64encode(previous_bytes).decode("ascii") if previous_bytes else None,
                "before_files": {name: base64.b64encode(data).decode("ascii") if data is not None else None for name, data in before.items()},
                "after_files": {item["path"]: desired.get(item["path"], {}).get("sha256") for item in changed},
                "after_manifest_sha256": _sha(json_text(new_manifest).encode("utf-8")),
                "created_dirs": created_dirs}
    history_path = _path(root, f".agf/history/{transaction}.json")
    # Recheck immediately before mutation, including the manifest itself.
    if _drift(root, old) or (manifest_path.read_bytes() if manifest_path.exists() else None) != previous_bytes:
        raise AgfError("Project changed after planning; rerun agf install plan.")
    for name, data in before.items():
        path = _path(root, name)
        if (path.read_bytes() if path.is_file() else None) != data:
            raise AgfError(f"Destination changed after planning: {name}")
    # A new private state directory may contain paths and rollback contents.
    # exist_ok preserves the permissions of any existing user directory.
    _path(root, ".agf").mkdir(mode=0o700, exist_ok=True)
    _write_snapshot(root, history_path, json_text(snapshot))
    touched = {}
    try:
        for item in changed:
            name = item["path"]
            data = None if item["action"] in ("remove", "retire") else desired[name]["data"]
            _write_checked(root, name, before[name], data, touched)
        _write_checked(root, MANIFEST, previous_bytes, json_text(new_manifest).encode("utf-8"), touched)
    except (OSError, AgfError) as exc:
        failures = _recover(root, touched)
        if failures:
            raise AgfError(f"Configuration failed: {exc}; recovery incomplete: {'; '.join(failures)}. Snapshot: {history_path}") from exc
        _prune(root, created_dirs)
        raise AgfError(f"Configuration failed; completed writes were reverted where unchanged: {exc}. Snapshot: {history_path}") from exc
    # Folders left empty by removed files (a removed or retired skill) go too; rollback recreates what it writes back.
    _prune(root, sorted({parent.as_posix() for item in changed if item["action"] in ("remove", "retire")
                         for parent in PurePosixPath(item["path"]).parents if parent.as_posix() != "."}, key=lambda name: (-name.count("/"), name)))
    report.update({"applied": True, "transaction": transaction, "manifest": str(manifest_path), "status": "APPLIED",
                   "summary": f"Applied {len(changed)} changes in transaction {transaction}; agf install rollback --apply restores the previous state."})
    report.update(_event(root, "install" if old is None else "remove" if removing else "update", transaction, report["modules"], registry, changed=len(changed)))
    _write_down(root, standard, report)
    # The exclude block lives in the clone's own .git/info/exclude, outside the managed files; keep it in step.
    report.update(_sync_traces(root, ai_traces, (old or {}).get("ai_traces")))
    report["next_steps"] = _after(root, hosts, report["refresh_skills"], old is None)
    return report


# One request for each skill, so that a first try does not start from an empty prompt.
FIRST_TASKS = {"review-sql": "This query is slow; here are the query and its plan."}


def _after(root: Path, hosts: list[str], skills: list[str], first: bool) -> list[str]:
    """What to do once files are in place; 2026-12-22, a first try on an empty system ended here without a word."""
    place = _quote(root)
    steps = [f"Check the files at any time: agf install status --target {place}"]
    if first:
        task = next((FIRST_TASKS[skill] for skill in skills if skill in FIRST_TASKS), "Explain what this project does, with the files that show it.")
        steps += [f"Start a new conversation in that folder (cd {place}, then {' or '.join(HOST_COMMANDS[host] for host in hosts)}) and give it a "
                  f"small real task, for example: {task}",
                  f"See what an undo would change (nothing happens without --apply): agf install uninstall --target {place}",
                  "The rules are text that a model can overlook. The guard is what stops a push or a deletion; connecting it is your choice: "
                  "docs/setup.md in the framework folder."]
    return steps


def _apply_command(report: dict, root: Path, args: argparse.Namespace) -> str:
    """The same choices as this plan, spelled out, so the command can be pasted as is."""
    argv = ["agf", "install", "update" if report["mode"] == "update" else "exact", "--target", str(root)]
    if report.get("removing"):
        argv = ["agf", "install", "remove", "--target", str(root)] + [part for skill in report["removing"] for part in ("--skill", skill)]
        argv += ["--source", report["source"]] if getattr(args, "source", None) else []
        argv.append("--apply")
        import shlex
        return shlex.join(argv) if os.name != "nt" else __import__("subprocess").list2cmdline(argv)
    if getattr(args, "source", None):
        argv += ["--source", report["source"]]
    for host in report["hosts"]:
        argv += ["--host", host]
    for skill in report["refresh_skills"]:
        argv += ["--skill", skill]
    for name in report.get("packs", []):
        argv += ["--module", name] if name != "other-models" else []  # that one comes with --data-mode
    argv += ["--tools", report["tools_mode"], "--exclude-ai-traces" if report["ai_traces"] == "exclude" else "--keep-ai-traces",
             "--data-mode", report.get("data_mode") or "off", "--apply"]
    if os.name == "nt":
        import subprocess
        return subprocess.list2cmdline(argv)
    import shlex
    return shlex.join(argv)


def _quote(path) -> str:
    """One word of a command that a person pastes. On Windows double quotes work in both terminals, but PowerShell runs
    what $( ) holds inside them."""
    text = str(path)
    if os.name == "posix":
        import shlex
        return shlex.quote(text)
    if re.fullmatch(r"[\w.:\\/~=-]+", text):
        return text
    return "'" + text.replace("'", "''") + "'" if "$" in text or "`" in text else f'"{text}"'


def _paths(root: Path) -> dict:
    return {"target": str(root), "manifest": str(root / MANIFEST), "lock": str(root / LOCK), "policy": str(root / POLICY),
            "history": str(root / ".agf/history"), "events": str(root / EVENTS)}


def _finish(report: dict, root: Path, args: argparse.Namespace) -> None:
    """The fields every agf result carries (schema_version, command, exit_code come from the CLI)."""
    findings = [{"kind": "drift", **item} for item in report["drift"]]
    findings += [{"kind": "conflict", **item} for item in report["conflicts"]]
    findings += [{"kind": "policy", **item} for item in report["policy"]["violations"]]
    findings += [{"kind": "gate", **item} for item in report.get("gate", {}).get("blocked", [])]
    changes = [item for item in report["operations"] if item["action"] != "keep"]
    blocked = ("policy" if report["policy"]["violations"] else "gate" if report.get("gate", {}).get("blocked") else
               "drift" if report["drift"] else "conflict" if report["conflicts"] else None)
    counts = ", ".join(f"{sum(1 for item in changes if item['action'] == action)} {action}" for action in ("create", "update", "remove", "retire"))
    next_steps = []
    if blocked == "policy":
        next_steps.append(f"Change the module selection, or ask the project owner to change {POLICY}; agf never edits the policy.")
    elif blocked == "gate":
        next_steps += [f"{item['module']}: {item['problem']}." for item in report["gate"]["blocked"]]
    elif blocked:
        next_steps.append("Inspect drift and conflicts in this report; keep or move local edits, then plan again.")
    elif changes and not args.apply:
        next_steps.append(f"Review operations, then apply them: {_apply_command(report, root, args)}")
    report.update({"status": "POLICY_BLOCKED" if blocked in ("policy", "gate") else "BLOCKED" if blocked else "READY",
                   "summary": f"{report['mode'].capitalize()} plan: {counts}; modules {', '.join(report['modules'])}." + (f" Blocked by {blocked}." if blocked else ""),
                   "findings": findings, "changes": changes, "paths": _paths(root), "next_steps": next_steps})


def _new_parents(root: Path, name: str) -> list[str]:
    """Directories a create would make; rollback removes them again if they end up empty."""
    found = []
    for parent in PurePosixPath(name).parents:
        if str(parent) in (".", "") or (root / parent).exists():
            break
        found.append(parent.as_posix())
    return found


def _event(root: Path, kind: str, transaction: str | None, modules: list[str], registry: dict, **fields) -> dict:
    """Append one line to the event log; a failure is reported, never raised after the change."""
    line = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": kind, "transaction": transaction,
            "modules": modules, "agf_version": registry[BASIC]["version"] if registry else None, **fields}
    try:
        path = _path(root, EVENTS)
        if not path.parent.is_dir():
            if not _path(root, ".agf").is_dir():
                return {}
            path.parent.mkdir(mode=0o700, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(path, flags, 0o600)
        with os.fdopen(descriptor, "ab") as stream:
            stream.write(json.dumps(line, ensure_ascii=False, sort_keys=True).encode("utf-8") + b"\n")
        return {}
    except (OSError, AgfError) as exc:
        return {"event_warning": f"The event was not recorded in {EVENTS}: {exc}"}


def _sync_traces(root: Path, mode: str, before: str | None) -> dict:
    """Keep the exclude block and commit-msg hook in step with the no-trace mode. "keep" leaves
    them alone, so a block the user added by hand survives updates; only a switch away from
    "exclude" removes what this mode put there (S18 review). These live outside the managed
    files, so a failure here is reported, not raised after the managed files already changed."""
    try:
        if mode == "exclude":
            return {"ai_traces_exclude": traces.exclude(root, apply=True), "ai_traces_hook": traces.hook(root, apply=True)}
        if before == "exclude":
            return {"ai_traces_exclude": traces.remove(root, apply=True), "ai_traces_hook": traces.hook(root, apply=True, remove=True)}
        return {}
    except (AgfError, OSError) as exc:
        return {"ai_traces_warning": f"Managed files were written, but the AI-trace exclude block or hook was not: {exc}"}


def _skill_files(manifest: dict) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for name in manifest.get("files", {}):
        if name.startswith((".agents/skills/", ".claude/skills/")):
            found.setdefault(name.split("/")[2], []).append(name)
    return found


def _removal(root: Path, old: dict, names: list[str]) -> tuple[set, set, list[str]]:
    """Which skills and third-party modules go, and the files of those skills the user changed (kept, no longer managed)."""
    if not names:
        raise AgfError("Name the skills to remove with --skill (repeatable); agf install uninstall removes the whole framework.")
    by_skill = _skill_files(old)
    missing = sorted(set(names) - set(by_skill))
    if missing:
        raise AgfError(f"Not installed here: {', '.join(missing)}. Installed skills: {', '.join(sorted(by_skill)) or 'none'}.")
    module_of = {}
    for skill, files in by_skill.items():
        source = str(old["files"][files[0]].get("source") or "")
        if source.startswith("third-party:"):
            module_of[skill] = source.removeprefix("third-party:").split("@", 1)[0]
    drop_third = set()
    for skill in names:
        module = module_of.get(skill)
        if module:
            brings = sorted(item for item, owner in module_of.items() if owner == module)
            if not set(brings) <= set(names):
                raise AgfError(f"Third-party module {module} brings {', '.join(brings)}; remove all of them, or vet it again with --skill "
                               "for the ones to keep. No files were changed.")
            drop_third.add(module)
    released = []
    for skill in names:
        for name in by_skill[skill]:
            path = _path(root, name)
            if path.is_file() and _sha(path.read_bytes()) != old["files"][name]["sha256"]:
                released.append(name)
    return set(names), drop_third, sorted(released)


def _notes_of_the_hook(root: Path) -> list[str]:
    """What the step hook keeps for itself: which files a conversation began with. Nobody reads it afterwards; until 2026-12-26 it stayed behind without a word."""
    folder = _path(root, ".agf/steps")
    names = [item.name for item in folder.glob("*") if item.is_file() and (item.name in ("first.json", "last.json", "cut-off.json", "lock", ".gitignore") or item.name.startswith("session-"))] if folder.is_dir() else []
    return [f".agf/steps/{name}" for name in sorted(names)] + ([".agf/last-run.json"] if _path(root, ".agf/last-run.json").is_file() else [])


def _yours(root: Path) -> list[str]:
    """Records of the work that people and models wrote while the framework was here. They are the project's, so they stay, and are named."""
    from . import steps
    found = []
    try:
        page = steps.page_path(root, steps.config(root))
        if page.is_file() and steps.BLOCK.search(page.read_text(encoding="utf-8", errors="replace")):
            found.append(page.relative_to(root).as_posix())
    except (AgfError, OSError, ValueError):
        pass
    folder = _path(root, ".agf")
    for item in sorted(folder.iterdir()) if folder.is_dir() else []:
        name = f".agf/{item.name}"
        if item.name not in ("managed", "history", "steps", "manifest.json", "last-run.json") and name != MANIFEST and name not in found:
            found.append(name + ("/" if item.is_dir() else ""))
    return found


def _uninstall_view(value: dict) -> list[str]:
    if "rows" in value:  # the whole computer (agf/leave.py)
        return value["rows"]
    done, rows = value["applied"], []
    if value["kept_changed"]:
        rows += [say("你改過的檔，留著：", "Files you changed; they stay:"), *(f"  {name}" for name in value["kept_changed"][:12]), *(["  …"] if len(value["kept_changed"]) > 12 else [])]
    if value["yours"]:
        rows += [say("你的工作紀錄，留著（不想要就自己刪）：", "Records of your work; they stay (delete them yourself if you do not want them):"), *(f"  {name}" for name in value["yours"])]
        if value["yours_seen_by_git"]:
            rows.append(say("  注意：AGF 原本讓 Git 看不到這些檔，移除以後 Git 就看得到。不想公開的話，commit 以前先看一下。",
                            "  Note: AGF kept these out of Git, and after the removal Git sees them. Look before you commit if they should not become public."))
    rows += value["notices"]
    if done:
        rows += ["", say(f"拿掉的檔都有備份：{value['backup']}", f"Copies of what was taken out: {value['backup']}")]
    return rows


def _uninstall(root: Path, old: dict | None, apply: bool) -> dict:
    """Remove the framework from a project: every managed file still as installed, the manifest and history, and the
    no-trace exclude block and hook this mode wrote. Files the user changed stay and are listed. Everything removed is
    copied to a backup outside the project first (agf safe restore brings it back, with a delete grant)."""
    from . import backup
    if old is None:
        raise AgfError(_no_install(root))
    remove, kept, missing = [], [], []
    for name, entry in sorted(old["files"].items()):
        path = _path(root, name)
        if not path.is_file():
            missing.append(name)
        elif _sha(path.read_bytes()) == entry["sha256"]:
            remove.append(name)
        else:
            kept.append(name)
    history = sorted(item.relative_to(root).as_posix() for item in _path(root, ".agf/history").glob("*") if item.is_file()) if _path(root, ".agf/history").is_dir() else []
    state = [MANIFEST] + history + _notes_of_the_hook(root)
    yours = [name for name in _yours(root) if name not in remove + state]
    entries = []
    for host in old.get("hosts", []):
        for entry in IMPORT_ENTRIES.get(host, ()) + ("AGENTS.md", "GEMINI.md"):
            path = root / entry
            if (entry not in remove and entry not in entries and path.is_file()
                    and ".agf/managed" in path.read_text(encoding="utf-8", errors="replace")):
                entries.append(entry)
    traced = old.get("ai_traces") == "exclude" and traces.is_repository(root)
    report = {"command": "project uninstall", "target": str(root), "applied": False, "status": "PREVIEW",
              "remove": remove + state, "kept_changed": kept, "missing": missing,
              "ai_traces": "removes the exclude block and commit-msg hook it wrote" if traced else "nothing to undo",
              "notices": [say(f"{entry} 裡還有一行指到 .agf/managed，那是你的檔，所以沒有改；請自己刪掉那一行", f"{entry} still points at .agf/managed; it is your file, so remove that line yourself") for entry in entries],
              "yours": yours, "yours_seen_by_git": yours if traced else [],
              "summary": say(f"會拿掉 AGF 裝的 {len(remove) + len(state)} 個檔。現在只是列出來，還沒有動任何檔案。", f"This would take out the {len(remove) + len(state)} files that AGF put here. It is only a list; nothing was touched yet."),
              "meaning": "Nothing was copied or deleted; add --apply." if not apply else ""}
    if not apply:
        report["next_steps"] = [say("確定要移除：", "To remove it: ") + f"agf install uninstall --target {_quote(root)} --apply"]
        return report
    destination = backup._destination(root)
    manifest = {"schema": 1, "command": "project-uninstall", "project": str(root), "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "paths": []}
    for name in remove + state:
        copied = backup._copy(_path(root, name), destination / "files" / name)
        manifest["paths"].append({"path": name, "kind": "file", "copied": copied})
    if traced:  # outside the restorable paths (restore never writes into .git), kept so nothing is lost (Codex review 2026-12-19)
        manifest["git_files"] = []
        for label, path in (("info/exclude", traces._exclude_file(root)), ("hooks/commit-msg", traces._hook_file(root))):
            if path.is_file():
                manifest["git_files"].append({"path": label, "copied": backup._copy(path, destination / "git" / label)})
    (destination / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for entry in manifest["paths"]:  # still what was copied, or stop before deleting anything
        if _sha(_path(root, entry["path"]).read_bytes()) != entry["copied"][0]["sha256"]:
            raise AgfError(f"{entry['path']} changed after it was copied; nothing was deleted. Backup: {destination}")
    for name in remove + state:
        _path(root, name).unlink()
    parents = sorted({parent.as_posix() for name in remove + state for parent in PurePosixPath(name).parents if parent.as_posix() != "."},
                     key=lambda name: (-name.count("/"), name))
    _prune(root, parents)
    if traced:
        report.update(_sync_traces(root, "keep", "exclude"))
    report.update(applied=True, status="UNINSTALLED", summary=say(f"移除好了：AGF 裝的 {len(remove) + len(state)} 個檔都拿掉了，你自己的檔案都沒有動。", f"Removed: the {len(remove) + len(state)} files that AGF put here are gone. None of your own files was touched."), backup=str(destination), restore=f"agf safe restore {destination} --apply",
                  meaning="Restoring the backup needs a delete grant for the project, or copy the files back by hand."
                          + (f" The exclude block and commit-msg hook are copied under {destination / 'git'}; agf check traces exclude --apply and "
                             "agf check traces hook --apply write them again." if traced else ""))
    from . import connect  # it uses this module
    if left := connect.still_there():
        report["next_steps"] = [left]
    return report


def _rollback(root: Path, old: dict | None, apply: bool) -> dict:
    if old is None:
        raise AgfError("No managed installation to roll back.")
    history = _path(root, f".agf/history/{old['transaction']}.json")
    snapshot = read_json(history)
    if not isinstance(snapshot, dict) or snapshot.get("version") not in READABLE or not isinstance(snapshot.get("before_files"), dict) or not isinstance(snapshot.get("after_files"), dict):
        raise AgfError("Invalid rollback snapshot.")
    created_dirs = snapshot.get("created_dirs", [])
    if not isinstance(created_dirs, list) or not all(isinstance(name, str) and any(path.startswith(name + "/") for path in snapshot["before_files"]) for name in created_dirs):
        raise AgfError("Invalid rollback snapshot: created_dirs must be parents of the restored files.")
    if set(snapshot["before_files"]) != set(snapshot["after_files"]):
        raise AgfError("Rollback snapshot paths do not match.")
    before = {}
    try:
        for name, data in snapshot["before_files"].items():
            if not _managed_name(name):
                raise AgfError(f"Invalid rollback destination: {name}")
            _path(root, name)
            before[name] = base64.b64decode(data, validate=True) if data is not None else None
        previous_bytes = base64.b64decode(snapshot["before_manifest"], validate=True) if snapshot.get("before_manifest") is not None else None
    except (ValueError, TypeError) as exc:
        raise AgfError(f"Invalid rollback data: {exc}") from exc
    drift = _drift(root, old)
    for name, expected in snapshot["after_files"].items():
        path = _path(root, name)
        actual = digest(path) if path.is_file() else None
        if actual != expected and not any(item["path"] == name for item in drift):
            drift.append({"path": name, "expected": expected, "actual": actual})
    if digest(_path(root, MANIFEST)) != snapshot.get("after_manifest_sha256"):
        drift.append({"path": MANIFEST, "reason": "manifest changed since transaction"})
    operations = [{"path": name, "action": "restore" if data is not None else "remove"} for name, data in before.items()]
    report = {"command": "project rollback", "target": str(root), "applied": False,
              "transaction": old["transaction"], "operations": operations,
              "drift": drift, "ready": not drift, "_exit_code": 1 if drift else 0,
              "status": "BLOCKED" if drift else "READY",
              "summary": f"Rollback of transaction {old['transaction']}: {len(operations)} files." + (" Blocked by drift." if drift else ""),
              "findings": [{"kind": "drift", **item} for item in drift], "changes": operations, "paths": _paths(root),
              "next_steps": ["Inspect the drifted files; keep or move local edits first."] if drift else
                            ([] if apply else ["Run the same command with --apply to restore these files."])}
    # Rollback installs whatever the previous state had, so it meets the same policy as install.
    try:
        restored = json.loads(previous_bytes) if previous_bytes else None
    except ValueError:
        restored = None
    policy = _policy(root)
    restored_modules = _modules_of(restored) if isinstance(restored, dict) and isinstance(restored.get("files"), dict) else []
    registry = _registry_or_none(old)
    restored_third = restored.get("third_party", {}) if isinstance(restored, dict) and isinstance(restored.get("third_party"), dict) else {}
    try:
        entries = thirdparty.load_registry()["modules"] if restored_third else {}
    except AgfError:
        entries = {}
    unknown = sorted(name for name in restored_third if name not in entries)
    if policy and policy["deny"] and restored_modules and (registry is None or unknown):
        missing = f"the framework source {old.get('source')}" if registry is None else f"the third-party registry entries for {', '.join(unknown)}"
        raise AgfError(f"{POLICY} denies {', '.join(policy['deny'])}, but {missing} cannot be read, "
                       "so the modules being restored cannot be checked. No files were changed.")
    checked = {**(registry or {}), **_third_definitions({name: entries[name] for name in restored_third if name in entries})}
    violations = catalog.policy_violations(checked, restored_modules, policy)
    # Restoring a third-party module is a use: the registry must still vouch for the commit being restored.
    gate_blocked = [{"module": name, "problem": problem} for name, recorded in sorted(restored_third.items())
                    if isinstance(recorded, dict) and (problem := _third_problem(name, recorded))]
    report["policy"] = {"path": POLICY, "present": policy is not None, "deny": (policy or {}).get("deny", []), "violations": violations,
                        "meaning": "Compared with the declared permissions of the modules the rollback would restore."}
    report["gate"] = {"blocked": gate_blocked}
    if violations or gate_blocked:
        report["findings"] += [{"kind": "policy", **item} for item in violations] + [{"kind": "gate", **item} for item in gate_blocked]
        report.update({"ready": False, "_exit_code": 5, "status": "POLICY_BLOCKED",
                       "next_steps": ([f"The state being restored has modules that {POLICY} denies; agf never edits the policy."] if violations else [])
                                     + [f"{item['module']}: {item['problem']}." for item in gate_blocked]})
    if not apply:
        return report
    if gate_blocked:
        report.update(_event(root, "gate_block", old["transaction"], restored_modules, registry, blocked=gate_blocked))
        raise PolicyError("Rollback blocked by the security gate: " + "; ".join(item["problem"] for item in gate_blocked) + ". No files were changed.", report)
    if violations:
        report.update(_event(root, "policy_block", old["transaction"], restored_modules, registry, violations=violations))
        raise PolicyError(f"Rollback blocked by {POLICY}: the restored state has "
                          f"{', '.join(item['module'] + ' (' + item['permission'] + ')' for item in violations)}. No files were changed.", report)
    if drift:
        raise AgfError("Rollback blocked by local drift. No files were changed; preserve and reconcile the local changes first.")
    current = {name: _content(_path(root, name)) for name in before}
    manifest_bytes = _path(root, MANIFEST).read_bytes()
    if _sha(manifest_bytes) != snapshot.get("after_manifest_sha256"):
        raise AgfError("Manifest changed during rollback; no files were changed.")
    for name, data in current.items():
        actual = _sha(data) if data is not None else None
        if actual != snapshot["after_files"][name]:
            raise AgfError(f"Destination changed during rollback: {name}; no files were changed.")
    touched = {}
    try:
        for name, data in before.items():
            _write_checked(root, name, current[name], data, touched)
        _write_checked(root, MANIFEST, manifest_bytes, previous_bytes, touched)
    except (OSError, AgfError) as exc:
        failures = _recover(root, touched)
        if failures:
            raise AgfError(f"Rollback failed: {exc}; recovery incomplete: {'; '.join(failures)}. Snapshot: {history}") from exc
        raise AgfError(f"Rollback failed; completed writes were reverted where unchanged: {exc}. Snapshot: {history}") from exc
    _prune(root, created_dirs)
    report.update({"applied": True, "status": "APPLIED", "next_steps": []})
    restored = restored if isinstance(restored, dict) else {}
    report.update(_event(root, "rollback", old["transaction"], old.get("modules", []), registry, restored_schema=restored.get("version")))
    report.update(_sync_traces(root, restored.get("ai_traces", "keep"), old.get("ai_traces")))
    return report


def _third_problem(name: str, recorded: dict) -> str | None:
    """Why the registry no longer vouches for the commit this project has installed."""
    try:
        return thirdparty.vouches(name, recorded.get("commit"), accept_warn=True)
    except AgfError as exc:
        return str(exc)


def _prune(root: Path, names: list[str]) -> None:
    """Remove directories a transaction created, deepest first, only when empty."""
    for name in names:
        try:
            directory = _path(root, name)
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()
        except (OSError, AgfError):
            pass


def _modules_of(manifest: dict | None) -> list[str]:
    """The modules a manifest has enabled; for schema 1, what it would enable once migrated."""
    if not manifest:
        return []
    if manifest.get("version", 1) >= 2 and isinstance(manifest.get("modules"), list):
        return list(manifest["modules"])
    skills = manifest.get("skills")
    if not isinstance(skills, list):
        skills = sorted({name.split("/")[2] for name in manifest.get("files", {}) if name.startswith(".agents/skills/")})
    return sorted({BASIC, *skills, *(["no-ai-traces"] if manifest.get("ai_traces") == "exclude" else []),
                   *(["model-routing"] if manifest.get("data_mode") in DATA_MODES else [])})


def _registry_or_none(manifest: dict) -> dict | None:
    """Module declarations for rollback's policy check and event line; the files themselves come from the snapshot."""
    try:
        return catalog.load(Path(manifest["source"]), require_files=False)
    except (AgfError, OSError, KeyError, TypeError):
        return None


def register(subparsers) -> None:
    probe = subparsers.add_parser("doctor", help="Discover executables without running or installing them")
    probe.add_argument("--host", type=host_name, choices=(*HOSTS, "all"), default="all")
    probe.add_argument("--root", help="Optionally inspect a project directory for local .git/.svn/.hg markers")
    probe.set_defaults(func=doctor, terminal_view=_doctor_view)
    command = subparsers.add_parser("project", help="Plan, synchronize and restore managed project files")
    operations = command.add_subparsers(dest="operation", required=True)
    for operation in ("plan", "install", "update", "status", "rollback", "remove", "uninstall"):
        parser = operations.add_parser(operation)
        if operation == "uninstall":
            from . import leave
            leave.options(parser)
        parser.add_argument("--target", default=".")
        parser.add_argument("--source", help="Framework checkout; defaults to this package or the recorded source")
        parser.add_argument("--host", type=host_name, choices=HOSTS, action="append", help="Repeat for selected hosts; defaults to recorded hosts or opencode")
        parser.add_argument("--skill", action="append", help="Install only named skills (repeatable). New projects get no skills by default; updates preserve existing selections except retired skills.")
        parser.add_argument("--tools", choices=("shared", "copy"), help="shared: use one framework tools checkout (new-install default); copy: include tools for offline delivery. Updates keep the recorded mode unless this is explicit.")
        parser.add_argument("--module", action="append", help="Install a module by name (repeatable): a built-in skill module, or a third-party module recorded by agf install module vet")
        parser.add_argument("--accept-warn", action="append", metavar="MODULE", help="Install a third-party module whose review has warnings (repeatable)")
        parser.add_argument("--apply", action="store_true", help="Write the reviewed plan (plan and status always remain read-only)")
        parser.add_argument("--data-mode", choices=("personal", "commercial", "off"),
                            help="What agf ask may send: personal (public and project data; new projects), commercial (public data; project data only to the Claude fallback), off (nothing)")
        traces_mode = parser.add_mutually_exclusive_group()
        traces_mode.add_argument("--keep-ai-traces", dest="ai_traces", action="store_const", const="keep",
                                 help="Do not exclude AI tool files or add the no-trace rule (new installs exclude by default)")
        traces_mode.add_argument("--exclude-ai-traces", dest="ai_traces", action="store_const", const="exclude",
                                 help="Keep AI tool files out of Git via .git/info/exclude and add the no-trace rule")
        parser.set_defaults(func=project, terminal_view=_uninstall_view if operation == "uninstall" else ("target", "hosts", "refresh_skills", "modules", "data_mode", "notices", "outside_managed_files",
                                                       "warnings", "launch_notices", "handoff_notices"))

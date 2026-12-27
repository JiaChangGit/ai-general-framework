#!/usr/bin/env python3
"""Claude Code PreToolUse hook: refuse a few actions that written rules failed to stop.

Install by adding it to the "PreToolUse" hooks of a settings file (see
templates/claude-guard-settings.example.json). A user-level settings file applies
to every session, wherever it starts; a project's .claude/settings.json applies
only to sessions started in that directory.

It refuses, by exit code 2 with the reason on stderr (Claude Code shows the
reason to the model and does not run the tool):
  - git push, whatever wraps it on the command line: `git -C dir`, global git
    options, a path to git, `sh -c` / `bash -lc` / `eval`, `( )`, `{ }`, `if/then`,
    `cd x &&`, `pushd`/`popd`, `env`, `sudo -u`, `timeout -s`, `nice -n`, `xargs`, and rtk
    (`rtk git`, `rtk proxy`, `rtk err`, `rtk run`);
  - every gh and glab command that is not known to read only: pull requests, releases,
    workflow runs, secrets, comments, and `gh api` with any method but GET (2026-12-15:
    a list of forbidden commands always missed some, so the list is now what may pass);
  - MCP tools whose name says they push, open or merge a pull request, make a release or
    delete a repository, and every tool of a GitHub or GitLab server that does not read;
  - shell writes into the files that can switch this guard off (the settings and hook files
    of Claude Code, Codex, Antigravity and OpenCode, .git/config): Edit and Write stay
    possible, because there the new text is checked and the old one backed up;
  - `pkill -f` / `pkill --full` and `killall`, which also match the shell running them;
  - writes into protected paths: Edit/Write/MultiEdit/NotebookEdit on a protected
    file, and Bash commands whose target is protected: redirection (> >> >| &>),
    tee, cp/mv/install/ln/rsync/scp (including -t DIR), rm, rmdir, touch, mkdir,
    truncate, chmod, chown, shred, unlink, sed -i, perl -i, dd of=, find -delete,
    tar -x -C, curl -o, wget -O/-P, unzip -d, and git subcommands that write when
    the repository (-C, --git-dir, --work-tree or the current directory) is protected;
  - the same checks inside MCP tools (mcp__<server>__<tool>), when the settings matcher
    includes them: an argument named like a command (command, cmd, script, ..., with a
    sibling args list), at any depth, is checked as a Bash command, and a path argument
    (path, file, source, destination, uri, ...) as a write when a word of the tool's name
    says it changes something (write, edit, delete, move, run, ..., also compounds such
    as writefile). Relative paths count only against an absolute working directory given
    in the call. Unrecognised arguments pass; arguments nested over 64 levels are refused.

Text that the shell never runs is not read as commands: words inside single
quotes, and a heredoc body read by a program that is not a shell (the text
of `python3 - <<'EOF'` or `cat <<'EOF' > notes.md`). A heredoc read by a shell,
eval, source or ssh (`bash <<'EOF'`, `cat <<EOF | sh`) is checked like any other
command line, and so are the $(...) and backticks of an unquoted heredoc. A
heredoc without its closing line leaves the rest of the command checked.

Worktrees and branches (2026-11-29): with "worktree_roots", git worktree add,
move and remove are allowed from a protected repository, or from one of its
worktrees, when the worktree's path is inside one of those roots, and commits on
other branches then happen in the worktree. For any repository whose shared .git
directory is inside a protected path (the protected repository and all of its
worktrees, also reached with -C, --git-dir or a GIT_DIR= prefix), commands that
would move a "protected_branches" branch are refused: commit, merge, rebase,
reset, cherry-pick, revert, am and pull while it is checked out; rebase of it;
branch -f/-d/-D/-m/-c with it, or creating a branch with that name (starting a
new branch from it is fine); update-ref on it or on HEAD while HEAD is it;
symbolic-ref onto it; checkout or switch onto it; and fetch refspecs whose
destination matches it, wildcards included. Worktree add with --force, onto a
protected branch (also one named after the worktree's folder, which git uses
when no branch is given), or outside the roots is refused.

Deletion in target projects: inside "delete_protected_paths", rm, rmdir,
unlink, shred, truncate, find -delete or find -exec rm (every starting path),
and the git commands that throw away work (clean, reset --hard/--merge/--keep,
checkout -- or . or -f, switch -f/--discard-changes, restore, rm,
branch -d/-D, stash drop/clear, worktree remove --force) are refused, so the
user runs them. `agf install remove` or `uninstall` with --apply on a target
project is refused too unless the user opened a delete grant for it (round 4).
`agf install guard --remove` is always refused: only the user takes the guard out.
Removing a symlink that sits in a target project is refused
even when it points elsewhere. Not covered: mv out of a project, and
`git checkout <commit> <path>` without "--".

Shell variables in paths: a name set earlier on the same command line
(`R=dir; rm $R/x`, `export R=dir`), $PWD and the hook's own environment are
filled in. A deleting command whose path still holds something unknown (an unset
name, $(...), backticks, ${X:-y}, $1, a loop variable) is refused while
delete_protected_paths is set; for writes an unknown path is read literally.

What it cannot see: anything a program does once it runs (`python3 -c "open(...)"`,
a script or Makefile that pushes, curl), a variable set by a script or in an earlier
Bash call, and commands built at run time. Known and left as they are: a shell alias or
a Git alias defined and used in one call, `busybox sh -c`, and a subcommand that xargs
reads from its input. It is a guard against mistakes, not a sandbox: a model that is
being manipulated gets past it, so keep credentials that can push away from the model.

Configuration: JSON at the path given as the first argument, else $AGF_GUARD_CONFIG,
else defaults (block push, pull requests and pattern kills; no protected paths):
  {"protected_paths": ["/abs/dir", "~/other"], "block_push": true,
   "block_pull_requests": true, "block_pkill": true,
   "worktree_roots": ["~/src/agf-wt"], "protected_branches": ["main", "master"],
   "delete_protected_paths": ["~/src/my-project"]}
"block_pull_requests" covers everything gh, glab and MCP tools change on the remote;
"block_push" covers git push, also through an MCP tool.
A configuration that cannot be read, a call the hook cannot parse, or commands
nested deeper than it follows are refused, so a typo or an unexpected input
does not silently remove the protection.
"""
from __future__ import annotations

import fnmatch
import itertools
import json
import os
import re
import shlex
import sys
import threading
import time
from pathlib import Path

DEFAULTS = {"protected_paths": [], "block_push": True, "block_pull_requests": True, "block_pkill": True,
            "worktree_roots": [], "protected_branches": ["main", "master"], "delete_protected_paths": [],
            "main_protected_paths": [], "protect_home_startup": True}
PATH_LISTS = ("protected_paths", "worktree_roots", "delete_protected_paths", "main_protected_paths")
# Any spelling counts: a search for "agf" in front of it missed a line continuation, a quoted ";" and $A (review 2026-12-25).
SAFE_COMMAND = re.compile(r"""\bsafe(?:-|["'\\\s]+)(?:delete|git|remote|push)\b""")  # agf safe push; until 2026-12-25 agf safe-remote
# `|` and `|&` feed the shell. After `||` it runs on its own: a script it names is checked like any command, a bare one could still read a pipe.
# The word after an option such as `env -u NAME` can be read in one way only, so a long line cannot make the search slow.
SHELL_INPUT = re.compile(r"(?<!\|)\|&?\s*(?:#[^\n]*\n\s*)*(?:(?:(?:\S*/)?(?:env|command|exec|nohup|nice|time)|-\S+(?:\s+\d+)?|(?:-[i0v]*[uCaf]|--unset|--chdir)\s+(?!(?:\S*/)?(?:env|command|exec|nohup|nice|time)\s)[^\s\d=-][^\s=]*|[A-Za-z_]\w*=\S*)\s+)*(?:\S*/)?(?:sh|bash|zsh|dash|ksh)\b(?!\s+-c\b)|\|\|\s*(?:\S*/)?(?:sh|bash|zsh|dash|ksh)\b(?!\s+(?:-c\b|[\w./~]))|(?:^|[\s;&|(])(?:\S*/)?(?:sh|bash|zsh|dash|ksh)\s+(?:-\S+\s+)*<<<")
# env splits the string of -S into words itself, so its quotes hide nothing. The option may be joined to the string, follow -i or -v, be cut short (--split=),
# or stand inside the quotes ('-Sbash').
SPLIT_STRING = re.compile(r"""((?:^|[\s;&|(/])env\s(?:[^|;&\n'"]|'[^']*'|"[^"]*")*?(?<=\s))['"]?(?:-[i0v]*S|--s[a-z-]*)(?:=|\s*)('[^']*'|"[^"]*"|(?=[^\s=]))""")
ELEVATE = {"sudo", "gsudo", "su", "doas", "pkexec", "run0", "sudoedit", "sudo-rs", "sg", "chroot", "nsenter", "setpriv", "systemd-run", "machinectl"}
# Programs that run another command given among their arguments; sudo anywhere in them counts (review 2026-12-05).
RUNNERS = {"setsid", "taskset", "flock", "watch", "chrt", "unshare", "parallel", "find", "script", "nice", "ionice", "stdbuf",
           "time", "timeout", "xargs", "env", "nohup", "busybox"}
# Files and folders a model could use to catch the sudo password or replace a command: shell startup files, folders
# early on PATH, the git configuration (aliases) and the grant counters. Writes there are refused (review 2026-12-05).
HOME_STARTUP = (".bashrc", ".bash_profile", ".bash_login", ".bash_logout", ".profile", ".bash_aliases", ".zshrc", ".zprofile",
                ".zshenv", ".zlogin", ".inputrc", ".pam_environment", ".gitconfig", ".config/git", ".config/fish",
                ".config/environment.d", ".local/bin", "bin", ".local/state/agf", ".local/share/agf")
GIT_BUILTINS = {"add", "am", "apply", "archive", "bisect", "blame", "branch", "bundle", "cat-file", "checkout", "cherry", "cherry-pick",
                "clean", "clone", "commit", "config", "count-objects", "describe", "diff", "difftool", "fast-export", "fast-import",
                "fetch", "filter-branch", "for-each-ref", "format-patch", "fsck", "gc", "grep", "hash-object", "help", "http-push", "init",
                "log", "ls-files", "ls-remote", "ls-tree", "maintenance", "merge", "merge-base", "mergetool", "mv", "notes", "pull",
                "push", "range-diff", "rebase", "reflog", "remote", "repack", "replace", "reset", "restore", "rev-list", "rev-parse",
                "revert", "rm", "send-email", "send-pack", "shortlog", "show", "show-ref", "sparse-checkout", "stash", "status",
                "submodule", "switch", "symbolic-ref", "tag", "update-index", "update-ref", "var", "verify-commit", "version",
                "whatchanged", "worktree"}
COUNTING = False  # main() turns it on: a sudo line judged by a test or a script is no attempt
SESSION: str | None = None  # the host's session id of the call being judged (sudo attempts and grants are per session)
HOST = "claude"
HEAVY: list[str] = []  # why the call being judged is heavy work (a reminder, never a refusal)


def _grants():
    """agf.grants of the framework this hook sits in, or None: then no grant is ever accepted (Phase 6)."""
    root = Path(__file__).resolve().parents[1]
    if not (root / "agf" / "grants.py").is_file():
        return None
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        from agf import grants
    except Exception:  # an import problem must not open anything
        return None
    return grants


def _backup():
    """agf.backup of the framework this hook sits in, or None (then a settings file is not edited: it cannot be backed up)."""
    if _grants() is None:
        return None
    try:
        from agf import backup
    except Exception:
        return None
    return backup


CLAUDE_SETTINGS = re.compile(r"settings(\.local)?\.json")


def settings_file(target: Path) -> bool:
    """Settings files the settings grant covers (2026-12-06): Claude Code's and the guard's under any .claude folder, a
    repository's .git/config, and the global settings of Codex, Gemini CLI and OpenCode."""
    if target.parent.name == ".claude" and (CLAUDE_SETTINGS.fullmatch(target.name) or target.name == "agf-guard.json"):
        return True
    if target.name == "config" and target.parent.name == ".git":
        return True
    if target.name == "hooks.json" and target.parent.name in AGENT_FOLDERS:  # Antigravity's workspace hooks (2026-12-06)
        return True
    home = Path.home()
    return any(folder in target.parents for folder in (home / ".codex", home / ".gemini", home / ".config" / "opencode"))


AGENT_FOLDERS = {".agents", ".agent", "_agents", "_agent"}  # the workspace folders Antigravity reads (antigravity.google/docs)
# Files in the home folder that switch the guard on or off for a host; a folder stands for everything in it.
GUARD_HOME = (".codex/hooks.json", ".codex/config.toml", ".gemini/config/hooks.json", ".gemini/settings.json",
              ".gemini/antigravity-cli/settings.json", ".config/opencode/opencode.json", ".config/opencode/opencode.jsonc",
              ".config/opencode/config.json", ".config/opencode/plugin", ".config/opencode/plugins")


def resolved(path: str, cwd: Path) -> Path:
    drive = re.match(r"(?:/cygdrive)?/([A-Za-z])(?:/|$)", path) if os.name == "nt" else None
    if drive:
        path = f"{drive.group(1)}:/{path[drive.end():]}"  # Git Bash writes C:\\x as /c/x, Cygwin as /cygdrive/c/x (S15)
    return (cwd / Path(path).expanduser()).resolve()


def guard_switch(path: str, cwd: Path, removal: bool = False) -> Path | None:
    """The file that can switch the guard off which a write to `path` would change, or None. With removal, also a folder
    that holds such a file. Edit and Write are judged by check_settings_edit instead (2026-12-15)."""
    if not path or path.startswith("-"):
        return None
    try:
        home = [(Path.home() / name).resolve() for name in GUARD_HOME]
    except RuntimeError:
        home = []
    joined = cwd / Path(path).expanduser()
    for target in {resolved(path, cwd), joined.parent.resolve() / joined.name}:
        if any(target == item or item in target.parents for item in home):
            return target
        folder, name = target.parent.name, target.name
        if (folder == ".claude" and (CLAUDE_SETTINGS.fullmatch(name) or name == "agf-guard.json")) or (folder == ".git" and name == "config") \
                or (folder in AGENT_FOLDERS and name == "hooks.json"):
            return target
        if removal:
            held = [item for item in home if target in item.parents]
            if name == ".claude":
                held += [target / item for item in ("settings.json", "settings.local.json", "agf-guard.json")]
            elif name in AGENT_FOLDERS:
                held.append(target / "hooks.json")
            found = next((item for item in held if item.exists()), None)
            if found:
                return found
    return None


def refuse_switch(path: str, cwd: Path, how: str, removal: bool = False) -> None:
    refuse_loosening(path, cwd, how, removal)
    if (target := guard_switch(path, cwd, removal)):
        raise Refuse(f"{how} {target}, a settings file that can switch the guard off; use Edit or Write with the whole text, which is "
                     "checked and backed up first, or leave it to the user")


def _antigravity_guard(hooks: dict) -> bool:
    """An enabled hook group in Antigravity's hooks.json runs the guard before every tool call."""
    for group in hooks.values() if isinstance(hooks, dict) else []:
        if not isinstance(group, dict) or group.get("enabled", True) is False:
            continue
        for entry in group.get("PreToolUse") or []:
            if not isinstance(entry, dict) or entry.get("matcher", "") not in ("", "*"):
                continue
            if any("claude-guard-hook" in str(hook.get("command", "")) and hook.get("type", "command") == "command"
                   for hook in entry.get("hooks") or [] if isinstance(hook, dict)):
                return True
    return False


def resulting_text(tool: str, data: dict, target: Path) -> str | None:
    """The file's text after the edit, or None when the hook cannot tell."""
    try:
        old = target.read_text(encoding="utf-8") if target.exists() else ""
    except (OSError, UnicodeDecodeError):
        return None
    if tool == "Write":
        return data.get("content") if isinstance(data.get("content"), str) else None
    edits = data.get("edits") if tool == "MultiEdit" else [data] if tool == "Edit" else None
    if not isinstance(edits, list):
        return None
    text = old
    for edit in edits:
        before, after = (edit.get("old_string"), edit.get("new_string")) if isinstance(edit, dict) else (None, None)
        if not isinstance(before, str) or not isinstance(after, str) or before not in text:
            return None
        text = text.replace(before, after) if edit.get("replace_all") else text.replace(before, after, 1)
    return text


def _has_guard(settings: dict) -> bool:
    entries = (settings.get("hooks") or {}).get("PreToolUse") if isinstance(settings.get("hooks"), dict) else None
    return any("claude-guard-hook" in str(hook.get("command", "")) for entry in entries or [] if isinstance(entry, dict)
               for hook in entry.get("hooks") or [] if isinstance(hook, dict))


def loosens(target: Path, old: str, new: str) -> str | None:
    """Why the edit would loosen the guard, or None. A settings grant does not cover that (2026-12-06)."""
    if target.name == "config" and target.parent.name == ".git":
        return "sets core.hooksPath in .git/config" if re.search(r"hookspath", new, re.I) else None
    if target.name == "hooks.json":  # Antigravity: ~/.gemini/config/hooks.json or a workspace .agents/hooks.json
        try:
            before = json.loads(old) if old.strip() else {}
            after = json.loads(new)
        except ValueError:
            return f"would leave {target.name} unreadable"
        if _antigravity_guard(before) and not _antigravity_guard(after):
            return f"removes or turns off the guard hook in {target}"
        return None
    if target.suffix != ".json" or target.parent.name != ".claude":
        return None
    try:
        before = json.loads(old) if old.strip() else {}
        after = json.loads(new)
    except ValueError:
        return f"would leave {target.name} unreadable"
    if not isinstance(after, dict):
        return f"would leave {target.name} without its settings object"
    if target.name == "agf-guard.json":
        for key in (*PATH_LISTS, "protected_branches"):
            dropped = set(map(str, before.get(key) or [])) - set(map(str, after.get(key) or []))
            if dropped:
                return f"removes {', '.join(sorted(dropped))} from {key} in the guard configuration"
        for key in ("block_push", "block_pull_requests", "block_pkill", "protect_home_startup"):
            if before.get(key, True) is not False and after.get(key, True) is False:
                return f"turns {key} off in the guard configuration"
        return None
    if isinstance(before, dict) and _has_guard(before) and not _has_guard(after):
        return f"removes the guard hook from {target}"
    return None


def check_settings_edit(tool: str, data: dict, target: Path, config: dict) -> None:
    """A settings file: never loosen the guard or skip git hooks; a file the guard protects needs the user's settings
    grant; every edit is backed up first (a rule since 2026-12-06)."""
    new = resulting_text(tool, data, target)
    if new is None:
        raise Refuse(f"edits the settings file {target} in a way the hook cannot read; use Edit or Write with the whole text")
    try:
        old = target.read_text(encoding="utf-8") if target.exists() else ""
    except (OSError, UnicodeDecodeError):
        raise Refuse(f"edits the settings file {target}, which the hook cannot read to back up")
    if (reason := loosens(target, old, new)):
        raise Refuse(f"{reason}{NEVER}")
    root = protected(str(target), target.parent, config)
    project = target.parent.parent
    if root and not granted(project, "settings", f"{tool} {target}", record=False):
        raise Refuse(f"uses {tool} on the protected settings file {target}; {GRANT_HINT.format(project=project, action='settings')}")
    module = _backup()
    if target.exists():
        try:
            if module is None:
                raise OSError("the framework's backup module is unavailable")
            module.save_copy(target, "settings")
        except Exception as error:
            raise Refuse(f"edits {target}, but it could not be backed up first ({type(error).__name__}: {error})")
    if root:
        granted(project, "settings", f"{tool} {target}")  # logged only once it is backed up and about to happen


def granted(project: Path, action: str, command: str, record: bool = True):
    """The user's active grant for this action in this project (recorded when used, unless record is False), or None."""
    module = _grants()
    if module is None:
        return None
    grant = module.active(project, action, session=SESSION)
    if grant and record:
        module.record_use(grant, tool=f"{HOST} guard", command=command, session=SESSION)
    return grant


def elevate() -> None:
    """A model tried sudo (or su, doas, pkexec, run0): count it for this session and refuse (Phase 6)."""
    module = _grants()
    # Only a call that a host really sent counts: on 2026-12-22 a script that imported this file to compare two versions
    # was counted 446 times and switched off every grant the user had opened.
    count = module.note_sudo(SESSION) if module and COUNTING else 0
    left = max(0, 3 - count)
    raise Refuse(f"runs sudo or another way to become root; models may not ({count} attempt(s) in this session; "
                 + ("this session can no longer use temporary grants)" if left == 0 else f"{left} more and this session loses temporary grants)"))


GRANT_HINT = ("the user can allow it for a while in their own terminal with "
              "`/usr/bin/sudo /usr/local/sbin/agf-grant add {project} {action} 30m; /usr/bin/sudo -k`")
# Git commands that move the checked-out branch, refused while it is a protected branch.
MOVES_HEAD = {"commit", "merge", "rebase", "reset", "cherry-pick", "revert", "am", "pull"}
DELETES = {"rm", "rmdir", "unlink", "shred", "truncate"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "time"}
# Commands that run the command that follows them, and their options that take a value.
WRAPPERS = {
    "sudo": {"-u", "-g", "-C", "-D", "-h", "-p", "-U", "-r", "-t", "-T", "--user", "--group", "--chdir",
             "--host", "--prompt", "--role", "--type", "--other-user", "--close-from"},
    "env": {"-u", "--unset", "-C", "--chdir"},
    "timeout": {"-s", "--signal", "-k", "--kill-after"},
    "nice": {"-n", "--adjustment"},
    "ionice": {"-c", "-n", "-p", "-t", "--class", "--classdata"},
    "stdbuf": {"-i", "-o", "-e", "--input", "--output", "--error"},
    "xargs": {"-n", "-P", "-I", "-L", "-d", "-a", "-E", "-s", "--max-args", "--max-procs", "--replace",
              "--max-lines", "--delimiter", "--arg-file", "--eof", "--max-chars"},
    "command": set(), "nohup": set(), "exec": {"-a"}, "builtin": set(), "nocorrect": set(),
}
# `agf check run -- COMMAND` (until 2026-12-25 `agf run`) and `agf limits run --need 2g -- COMMAND` start the command that follows; these options take a value.
AGF_PLACE = ("--root", "--target", "--repo", "--cwd")  # agf takes each of them for the project (2026-12-25)
_RUN_OPTIONS = (*AGF_PLACE, "--timeout", "--max-chars", "--max-output-bytes", "--encoding", "--output-dir")
AGF_RUNNERS = {"run": _RUN_OPTIONS, "check": _RUN_OPTIONS, "limits": ("--need", "--keep", "--log", "--timeout", "--battery")}
AGF_FILE = re.compile(r"(?:.*[\\/])?agf(?:\.(?:py|sh|ps1|cmd|exe))?", re.I | re.S)
AGF_STARTERS = re.compile(r"(?:py(?:thon[\d.]*)?|sh|bash|dash|ash|zsh|ksh|pwsh|powershell)(?:\.exe)?", re.I)
JOB_MB = 1500  # one compiler of a large C++ program
# wsl.exe starts a command in another Linux on the same computer, and `-u root` needs no password there (2026-12-22: a
# sudo inside `wsl.exe -d NAME -- sh -c ...` went past this hook). These options take a value.
WSL = {"wsl", "wsl.exe"}
WSL_VALUES = {"-d", "--distribution", "--distribution-id", "-u", "--user", "--cd", "--shell-type", "-t", "--terminate",
              "-s", "--set-default", "--set-default-version"}
RTK_WRAPPING = {"err", "test", "summary", "proxy"}
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
GIT_WRITES = {"add", "am", "apply", "checkout", "cherry-pick", "clean", "commit", "fetch", "gc", "init", "merge",
              "mv", "notes", "pull", "push", "rebase", "reset", "restore", "revert", "rm", "switch",
              "update-index", "update-ref", "worktree"}
WRITES_ALL_ARGUMENTS = {"rm", "rmdir", "mv", "touch", "mkdir", "truncate", "chmod", "chown", "chgrp", "shred",
                        "unlink", "tee"}
WRITES_LAST_ARGUMENT = {"cp", "rsync", "install", "ln", "scp"}
# chmod, chown and chgrp take a mode or an owner before the paths (2026-12-18: `chmod 777 <elsewhere>` run inside a
# protected folder was refused because 777 was read as a relative path). The first argument is skipped only when it
# looks like a mode or owner, at least one path follows, and every option is a known one: a mode written with a dash
# (`chmod -x a`) or --reference leaves every argument a path.
LEADING_MODE = {"chmod": re.compile(r"[0-7]{1,4}|(?:[ugoa]+[-+=]|[+=])[rwxXstugo]*(?:,[ugoa]*[-+=][rwxXstugo]*)*"),
                "chown": re.compile(r"[\w.-]+(?::[\w.-]*)?|:[\w.-]+"), "chgrp": re.compile(r"[\w.-]+")}
MODE_OPTIONS = re.compile(r"-[RcfvhHLP]+|--|--(?:recursive|changes|silent|quiet|verbose|preserve-root|no-preserve-root|dereference|no-dereference)")
PULL_REQUESTS = {"gh": [("pr", "create"), ("pr", "merge"), ("release", "create")],
                 "glab": [("mr", "create"), ("mr", "merge"), ("release", "create")]}
GH_OPTIONS_WITH_VALUE = {"-R", "--repo", "--hostname"}
# What gh and glab may do without the user: read. Anything not listed is refused, aliases and extensions included.
REMOTE_READ_COMMANDS = {"help", "version", "status", "search", "browse", "completion", "check-update"}
REMOTE_READ_VERBS = {"view", "list", "status", "diff", "checks", "checkout", "download", "watch", "clone", "get", "search", "check",
                     "verify", "verify-asset", "trace", "lint", "contributors"}
REMOTE_READ_NESTED = {"deploy-key", "autolink", "gitignore", "license"}  # gh repo deploy-key list
# Built-in command groups. Anything else is an alias or an extension, which can do anything under any verb (Codex review).
REMOTE_GROUPS = {
    "gh": {"agent-task", "alias", "api", "attestation", "auth", "browse", "cache", "codespace", "completion", "config", "extension", "gist",
           "gpg-key", "help", "issue", "label", "org", "pr", "preview", "project", "release", "repo", "ruleset", "run", "search", "secret",
           "ssh-key", "status", "variable", "version", "workflow"},
    "glab": {"alias", "api", "attestation", "auth", "changelog", "check-update", "ci", "cluster", "completion", "config", "deploy-key", "duo",
             "gpg-key", "help", "incident", "issue", "iteration", "job", "label", "milestone", "mr", "release", "repo", "runner", "schedule",
             "securefile", "snippet", "ssh-key", "stack", "token", "user", "variable", "version"},
}
API_FIELDS = {"-f", "-F", "--field", "--raw-field", "--input"}
API_WITH_VALUE = API_FIELDS | {"-X", "--method", "-H", "--header", "-p", "--preview", "-q", "--jq", "-t", "--template", "--cache", "--hostname"}
# What no grant opens (the user's list of 2026-12-06, studies/research-2026-11/Z8-grant-kinds.md): it cannot be undone
# if done wrong, or it bypasses hooks, CI or security checks.
NEVER = "; no grant opens this (it cannot be undone or it bypasses a check), so only the user does it"
SKIP_CI = re.compile(r"\[(?:skip ci|ci skip|no ci|skip actions|actions skip)\]|\*\*\*NO_CI\*\*\*|skip-checks: *true", re.I)
HOOK_SKIPPERS = {"HUSKY", "SKIP", "PRE_COMMIT_ALLOW_NO_CONFIG", "LEFTHOOK"}
PUBLISHERS = {"npm": ["publish"], "pnpm": ["publish"], "yarn": ["publish"], "bun": ["publish"], "twine": ["upload"], "uv": ["publish"],
              "poetry": ["publish"], "cargo": ["publish"], "gem": ["push"], "flit": ["publish"], "hatch": ["publish"], "pdm": ["publish"]}
FLASHERS = {  # words that write or erase a device; reading it (to back it up) stays allowed
    "st-flash": {"write", "erase"},
    "stm32_programmer_cli": {"-w", "--write", "-e", "--erase", "-d", "--download"},
    "dfu-util": {"-D", "--download"},
    "esptool": {"write_flash", "erase_flash", "erase_region", "write-flash", "erase-flash", "erase-region", "write_mem", "write-mem"},
    "pyocd": {"flash", "erase", "load"},
    "nrfjprog": {"--program", "--eraseall", "--erasepage", "--recover"},
    "avrdude": {"-e"},
}


def flashes(name: str, argv: list[str]) -> bool:
    """Whether the command writes or erases a hardware device (no grant opens that)."""
    tool = name.lower().removesuffix(".py").removesuffix(".exe")
    words = argv[1:]
    if tool in FLASHERS and (FLASHERS[tool] & set(words) or (tool == "dfu-util" and any("mass-erase" in w for w in words))
                             or (tool == "avrdude" and any(re.search(r"^(flash|eeprom|[a-z]*fuse|lock):w", w) for w in option_values(argv, {"-U"})))):
        return True
    return tool == "openocd" and any(re.search(r"\b(program|flash\s+(write|erase)|mass_erase)\b", w) for w in words)


def api_reads(args: list[str]) -> bool:
    """Whether `gh api ARGS` or `glab api ARGS` only reads: a GET, or a GraphQL query whose whole text is on the command line."""
    _, values, positional, _ = parse_options(args, API_WITH_VALUE)
    method = [value.lstrip("=").upper() for key in ("-X", "--method") for value in values.get(key, [])]
    fields = [value for key in API_FIELDS for value in values.get(key, [])]
    if positional[:1] == ["graphql"]:
        return not any(key in values for key in ("--input",)) and not any(re.search(r"mutation|^[^=]*=@|[$`]\(", value, re.I) for value in fields)
    return all(item in ("GET", "HEAD") for item in method) if method else not fields


def remote_command(argv: list[str]) -> tuple[list[str], bool]:
    """(the words of a gh or glab command, whether it only reads)."""
    words, index = [], 1
    while index < len(argv):
        if argv[index] in GH_OPTIONS_WITH_VALUE:
            index += 2
            continue
        if not argv[index].startswith("-"):
            words.append(argv[index])
        index += 1
    group, verb = (words + ["", ""])[:2]
    if not words or (argv[-1] in ("--help", "-h") and not argv[-2].startswith("-")):  # `--body --help` is a body, not help
        return words, True
    if group not in REMOTE_GROUPS.get(os.path.basename(argv[0]), set()):
        return words, False
    if group == "api":
        return words, api_reads(argv[argv.index("api") + 1:])
    if group == "auth" or (group == "config" and any("token" in word for word in words)):  # never print the login itself
        return words, verb == "status" and "--show-token" not in argv and "t" not in short_flags(argv)
    if os.path.basename(argv[0]) == "glab" and group == "variable":
        return words, verb == "list"
    reads = group in REMOTE_READ_COMMANDS or verb in REMOTE_READ_VERBS or verb.endswith("-list") \
        or (group == "repo" and verb in REMOTE_READ_NESTED and words[2:3] in (["list"], ["view"]))
    return words, reads


def never_granted(name: str, argv: list[str], variables: dict | None) -> None:
    """Refuse what no grant opens: publishing packages, flashing hardware, and GitHub actions that cannot be undone or
    that skip checks. Hook and CI bypasses in git are checked where git is parsed."""
    words = [w for w in argv[1:] if not w.startswith("-")]
    if name in PUBLISHERS and (words[:1] == PUBLISHERS[name] or (name == "yarn" and words[:2] == ["npm", "publish"])):
        raise Refuse(f"publishes a package with {name} {' '.join(words[:2])}; a published version cannot be taken back{NEVER}")
    if flashes(name, argv):
        raise Refuse(f"writes or erases a hardware device with {name}{NEVER}")
    if name == "gh":
        tokens, index = [], 1
        while index < len(argv):
            if argv[index] in GH_OPTIONS_WITH_VALUE:
                index += 2
                continue
            if not argv[index].startswith("-"):
                tokens.append(argv[index])
            index += 1
        joined = " ".join(argv[1:])
        if tokens[:2] == ["repo", "delete"]:
            raise Refuse(f"deletes a GitHub repository{NEVER}")
        if tokens[:2] in (["repo", "edit"], ["repo", "create"]) and re.search(r"--visibility[ =]public|--public\b", joined):
            raise Refuse(f"makes a repository public; what is published cannot be taken back{NEVER}")
        if tokens[:2] == ["workflow", "disable"]:
            raise Refuse(f"turns off a CI workflow{NEVER}")
        if tokens[:2] == ["pr", "merge"] and "--admin" in argv:
            raise Refuse(f"merges a pull request with --admin, past the branch protection{NEVER}")
        if tokens[:1] == ["api"] and re.search(r"-X\s*DELETE|--method[ =]DELETE", joined, re.I) and re.search(r"repos/[^/\s]+/[^/\s]+/?(\s|$)", joined):
            raise Refuse(f"deletes a GitHub repository through the API{NEVER}")
# MCP tool arguments, matched by name (case-insensitive). See check_mcp.
MCP_COMMAND_KEYS = {"command", "cmd", "script", "shell", "bash", "commandline", "command_line", "commands"}
MCP_ARGV_KEYS = {"args", "argv", "arguments"}  # next to a command: the rest of its argv
MCP_WORKDIR_KEYS = {"cwd", "workdir", "working_directory", "workingdirectory", "working_dir", "currentworkingdirectory"}
MCP_PATH_KEYS = {"path", "paths", "file", "files", "file_path", "file_paths", "filepath", "filename", "target", "target_path",
                 "destination", "dest", "dst", "to", "output", "output_path", "new_path", "directory", "dir",
                 "source", "source_path", "src", "from", "old_path", "uri"}
# Whole words of the tool name (split on _, -, . and camelCase), so get_output is not "put".
MCP_WRITES = {"write", "edit", "create", "delete", "remove", "rm", "move", "mv", "rename", "update", "put", "append",
              "mkdir", "patch", "apply", "save", "copy", "cp", "upload", "replace", "insert", "run", "exec", "execute"}
# Lowercase compounds have no word boundary: writefile, fileedit, createdirectory (S19 review).
MCP_NOUNS = r"(?:files?|dir|directory|directories|folder|text|content|object|note|page)"
MCP_VERBS = "(?:" + "|".join(sorted(MCP_WRITES)) + ")"
MCP_COMPOUND = re.compile(f"{MCP_VERBS}{MCP_NOUNS}|{MCP_NOUNS}{MCP_VERBS}")
MCP_MAX_DEPTH = 64
# MCP tools that change the remote, by name (2026-12-15: their arguments alone look like nothing in particular).
CODE_HOSTS = {"github", "gitlab", "bitbucket", "gitea", "forgejo", "codeberg"}
MCP_READS = {"get", "list", "search", "read", "download", "view", "fetch", "find", "show", "describe", "compare", "diff", "check", "checks",
             "status", "whoami", "scan", "scanning"}
MCP_CHANGES = {"create", "update", "delete", "set", "add", "remove", "push", "write", "edit", "close", "run"}
MCP_PUSH = re.compile(r"(?:^|_)git_push(?:_|$)|^push_(?:files?|commits?|branch|changes|tags?)(?:_|$)")
MCP_REMOTE = re.compile(r"(?:^|_)(?:create|open|submit|merge|approve|close|update)_(?:an?_|new_|the_)?(?:pull_request|merge_request|pr|mr)(?:_|$)"
                        r"|(?:^|_)(?:create|publish|delete)_(?:an?_|new_)?release(?:$|_(?!notes))|(?:^|_)delete_(?:an?_|the_)?(?:repo|repository)(?:_|$)")

BASH_MAX_DEPTH = 8  # wrappers inside wrappers; deeper is refused rather than passed unchecked


class Refuse(Exception):
    pass


def load_config(argument: str | None) -> dict:
    path = argument or os.environ.get("AGF_GUARD_CONFIG")
    config = dict(DEFAULTS)
    if path:
        loaded = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError("the configuration must be a JSON object")
        unknown = set(loaded) - set(DEFAULTS)
        if unknown:
            raise ValueError(f"unknown keys {sorted(unknown)}")
        config.update(loaded)
    for key in PATH_LISTS:
        paths = config[key]
        if not isinstance(paths, list) or not all(isinstance(p, str) and p.strip() for p in paths):
            raise ValueError(f"{key} must be a list of non-empty path strings")
        config[key] = [Path(p).expanduser().resolve() for p in paths]
        if any(root == Path(root.anchor) for root in config[key]):
            raise ValueError(f"{key} may not name a filesystem root; list the directories instead")
    branches = config["protected_branches"]
    if not isinstance(branches, list) or not all(isinstance(b, str) and b.strip() for b in branches):
        raise ValueError("protected_branches must be a list of branch names")
    for key in ("block_push", "block_pull_requests", "block_pkill"):
        if not isinstance(config[key], bool):
            raise ValueError(f"{key} must be true or false")
    for root in config["worktree_roots"]:
        if any(root == p or p in root.parents for p in config["protected_paths"]):
            raise ValueError(f"worktree root {root} is inside a protected path; put worktrees beside it")
    if not isinstance(config["protect_home_startup"], bool):
        raise ValueError("protect_home_startup must be true or false")
    extra = [Path(os.environ[key]) / "agf" for key in ("XDG_STATE_HOME", "XDG_DATA_HOME") if os.environ.get(key)]
    try:
        home = Path.home()
    except RuntimeError:  # no HOME or USERPROFILE: nothing to protect there, and the configuration must still load
        home = None
    config["home_protected"] = ([(home / name).resolve() for name in HOME_STARTUP if home] + [path.resolve() for path in extra]
                                if config["protect_home_startup"] else [])
    return config


def inside(path: str, cwd: Path, roots: list[Path], entry: bool = False) -> Path | None:
    """The root in `roots` that contains `path` (resolved against cwd), if any.

    entry=True also tests the path itself with only its folder resolved: removing a
    symlink deletes the link, not what it points to (Phase 4 review, M7)."""
    if not path:
        return None
    joined = cwd / Path(path).expanduser()
    targets = [joined.resolve()]
    if entry and joined.name not in ("", ".", ".."):
        targets.append(joined.parent.resolve() / joined.name)
    for target in targets:
        for root in roots:
            if target == root or root in target.parents:
                return root
    return None


def parse_options(args: list[str], with_value: set[str]) -> tuple[set[str], dict, list[str], list[str]]:
    """(flags, option values, positional words before "--", words after "--").

    Reads `-b X`, `-bX`, bundles such as `-fb X`, `--name X` and `--name=X` for the
    options in with_value (Phase 4 review, H2 and M3)."""
    flags, values, positional, index = set(), {}, [], 0
    while index < len(args):
        token = args[index]
        if token == "--":
            return flags, values, positional, args[index + 1:]
        if token.startswith("--"):
            name, eq, value = token.partition("=")
            flags.add(name)
            if name in with_value:
                if not eq and index + 1 < len(args):
                    index += 1
                    value = args[index]
                values.setdefault(name, []).append(value)
        elif token.startswith("-") and len(token) > 1:
            letters = token[1:]
            for position, letter in enumerate(letters):
                flags.add("-" + letter)
                if "-" + letter in with_value:
                    value = letters[position + 1:]
                    if not value and index + 1 < len(args):
                        index += 1
                        value = args[index]
                    values.setdefault("-" + letter, []).append(value)
                    break
        else:
            positional.append(token)
        index += 1
    return flags, values, positional, []


def repository(directory: Path) -> tuple[Path, str | None] | None:
    """(shared .git directory, checked-out branch or None) for the work tree holding `directory`.

    Reads the files Git keeps: .git as a directory, or as a file pointing at the
    worktree's gitdir, whose commondir names the shared one. Never runs git."""
    current = directory
    for _ in range(64):
        marker = current / ".git"
        try:
            if marker.is_dir():
                gitdir, common = marker, marker
                break
            if marker.is_file():
                text = marker.read_text(encoding="utf-8", errors="replace").strip()
                if not text.startswith("gitdir:"):
                    return None
                gitdir = Path(text[7:].strip())
                gitdir = gitdir if gitdir.is_absolute() else (current / gitdir)
                common_file = gitdir / "commondir"
                common = gitdir
                if common_file.is_file():
                    value = Path(common_file.read_text(encoding="utf-8", errors="replace").strip())
                    common = value if value.is_absolute() else gitdir / value
                break
        except OSError:
            return None
        if current.parent == current:
            return None
        current = current.parent
    else:
        return None
    try:
        head = (gitdir / "HEAD").read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        head = ""
    branch = head[len("ref: refs/heads/"):] if head.startswith("ref: refs/heads/") else None
    return common.resolve(), branch


def project_of(found: tuple[Path, str | None]) -> Path:
    """The main work tree of a repository from its shared .git directory: a grant for ~/src/raft also covers its worktrees."""
    return found[0].parent if found[0].name == ".git" else found[0]


def _branch_name(value: str) -> str:
    value = value.lstrip("+")
    return value[len("refs/heads/"):] if value.startswith("refs/heads/") else value


def check_worktree(args: list[str], base: Path, config: dict) -> None:
    """git worktree in a protected repository: only inside worktree_roots, never onto a protected branch."""
    action = args[0] if args else ""
    rest = args[1:]
    if action in {"list", "prune", "lock", "unlock", "repair"}:
        return
    if action not in {"add", "move", "remove"}:
        raise Refuse(f"runs git worktree {action or ''} in the protected repository; only add, move and remove under worktree_roots are allowed")
    flags, values, positional, after = parse_options(rest, {"-b", "-B", "--reason"})
    positional += after
    if action == "add" and flags & {"-f", "--force"}:
        raise Refuse("runs git worktree add --force in the protected repository; it can check out a branch twice")
    paths = positional[:1] if action in {"add", "remove"} else positional[:2]
    for path in paths:
        if not inside(path, base, config["worktree_roots"]):
            raise Refuse(f"runs git worktree {action} on {path}, which is outside worktree_roots; worktrees of the protected repository go under them")
        if inside(path, base, config["protected_paths"]):
            raise Refuse(f"runs git worktree {action} inside a protected path")
    if action == "add":
        names = [name for key in ("-b", "-B") for name in values.get(key, [])]
        if not names and not flags & {"-d", "--detach"}:
            if len(positional) > 1:
                names.append(positional[1])  # a branch given as the commit-ish is checked out there
            elif positional:
                names.append(Path(positional[0]).name)  # with nothing given, git names the branch after the folder (review M1)
        hit = [name for name in names if _branch_name(name) in config["protected_branches"]]
        if hit:
            raise Refuse(f"runs git worktree add on the protected branch {hit[0]}; give the worktree its own branch with -b")
    if action == "remove" and flags & {"-f", "--force"} and any(inside(path, base, config["delete_protected_paths"]) for path in paths):
        raise Refuse("runs git worktree remove --force in a target project; forced deletion is left to the user")


def ff_merge(sub: str, args: list[str]) -> bool:
    """`git merge --ff-only <one branch>`, the only way the framework's own main may move with a grant (2026-12-06)."""
    flags = [item for item in args if item.startswith("-")]
    return sub == "merge" and "--ff-only" in flags and set(flags) <= {"--ff-only", "-q", "--quiet"} \
        and len([item for item in args if not item.startswith("-")]) == 1


def check_branches(sub: str, args: list[str], branch: str | None, config: dict, project: Path | None = None, command: str = "",
                   only_ff_merge: bool = False) -> None:
    """Refuse git commands that would move a protected branch, unless the user's git grant covers the project. In a
    repository under protected_paths (the framework, where the guard itself lives) a grant covers only a fast-forward
    merge run on that branch."""
    names = set(config["protected_branches"])
    is_protected = lambda value: bool(value) and _branch_name(value) in names
    hit = None
    if sub in MOVES_HEAD and branch in names:
        hit = branch
    elif sub == "rebase":
        flags, values, positional, after = parse_options(args, {"--onto", "-s", "--strategy", "-X", "--strategy-option", "-x", "--exec", "--empty", "-C", "--whitespace"})
        if len(positional) > 1 and is_protected(positional[1]):  # rebase [--onto X] upstream branch: branch is moved
            hit = positional[1]
    elif sub == "branch":
        flags, values, positional, after = parse_options(args, {"-u", "--set-upstream-to", "--format", "--sort", "--contains", "--no-contains",
                                                                "--merged", "--no-merged", "--points-at"})
        positional += after
        listing = {"-l", "--list", "-a", "--all", "-r", "--remotes", "-v", "-vv", "--verbose", "--show-current", "--contains", "--merged",
                   "--no-merged", "--points-at", "--format", "--sort", "--no-contains"}
        if flags & {"-d", "-D", "--delete"}:
            hit = next((name for name in positional if is_protected(name)), None)
        elif flags & {"-m", "-M", "--move", "-c", "-C", "--copy"}:
            hit = next((name for name in positional[:2] if is_protected(name)), None)
            if len(positional) <= 1 and branch in names:
                hit = branch  # renaming or copying the current branch
        elif flags & {"-f", "--force"} or not flags & listing:
            hit = positional[0] if positional and is_protected(positional[0]) else None  # the new name; a start point is only read
    elif sub == "update-ref":
        flags, values, positional, after = parse_options(args, {"-m"})
        if "--stdin" in flags:
            hit = "the refs read from stdin"
        elif positional and (is_protected(positional[0]) or (positional[0] in {"HEAD", "@"} and branch in names and "--no-deref" not in flags)):
            hit = positional[0] if is_protected(positional[0]) else branch
    elif sub == "symbolic-ref":
        flags, values, positional, after = parse_options(args, {"-m"})
        if len(positional) > 1 and is_protected(positional[1]):
            hit = positional[1]
    elif sub in {"checkout", "switch"}:
        create_options = {"-b", "-B", "--orphan"} if sub == "checkout" else {"-c", "-C", "--create", "--force-create", "--orphan"}
        flags, values, positional, after = parse_options(args, create_options | {"--conflict", "--pathspec-from-file"})
        created = [name for key in create_options for name in values.get(key, [])]
        if created:
            hit = next((name for name in created if is_protected(name)), None)  # the new branch; a start point is only read
        elif "--detach" not in flags and not (sub == "switch" and "-d" in flags):  # a detached HEAD moves no branch
            if sub == "switch":
                target = (positional + after)[:1]
            else:
                target = positional[:1] if not after and len(positional) == 1 else []  # more words, or words after --, are paths
            hit = target[0] if target and is_protected(target[0]) else None
    elif sub in {"fetch", "pull"}:
        for refspec in [a for a in args if not a.startswith("-")]:
            if ":" not in refspec:
                continue
            destination = refspec.split(":", 1)[1]
            full = destination if destination.startswith("refs/") else f"refs/heads/{destination}"
            if any(fnmatch.fnmatchcase(f"refs/heads/{name}", full) for name in names):
                hit = refspec
    if not hit:
        return
    if only_ff_merge and not (ff_merge(sub, args) and branch == hit):
        raise Refuse(f"runs git {sub} on the protected branch {_branch_name(hit)} of the framework; a grant covers only "
                     "`git merge --ff-only <branch>` run on it, anything else is left to the user")
    if not (project and granted(project, "git", command)):
        where = f", or {GRANT_HINT.format(project=project, action='git')}" if project else ""
        raise Refuse(f"runs git {sub} on the protected branch {_branch_name(hit)}; only the user moves it{where}")


def discards(sub: str, args: list[str]) -> bool:
    """Git commands that delete files or throw away work."""
    positional = [a for a in args if not a.startswith("-")]
    flags = {a.split("=", 1)[0] for a in args if a.startswith("-")}
    if sub in {"clean", "restore", "rm"}:
        return True
    if sub == "reset":
        return bool(flags & {"--hard", "--merge", "--keep"})
    if sub == "checkout":
        return "--" in args or "." in positional or bool(flags & {"-f", "--force"})
    if sub == "switch":
        return bool(flags & {"-f", "--force", "--discard-changes"})
    if sub == "branch":
        return bool(flags & {"-d", "-D", "--delete"})
    if sub == "stash":
        return bool(positional) and positional[0] in {"drop", "clear"}
    if sub == "worktree":
        return bool(positional) and positional[0] == "remove" and bool(flags & {"-f", "--force"})
    return False


def protected(path: str, cwd: Path, config: dict) -> Path | None:
    """The protected root that contains `path` (resolved against cwd), if any."""
    if not path or path.startswith("-"):
        return None
    target = resolved(path, cwd)
    for root in config["protected_paths"] + config.get("home_protected", []):
        if target == root or root in target.parents:
            return root
    if "/.git/hooks/" in target.as_posix() + "/":  # rewriting a git hook bypasses it; no grant opens that (2026-12-06)
        return target
    return None


UNKNOWN = "$AGF_SUBSTITUTION"


BARE_WORD = re.compile(r"[A-Za-z]+(?![^\s;&|()<>])")
PLAIN_BRACE = re.compile(r"[!#]?(?:\w+|[@*?$!-])(?:\[[^]]*\])?:?[-=+?]")


class Unclosed(Exception):
    """A quote or a bracket that the text never closes."""


def _backtick(text: str, at: int) -> int:
    """The place of the backtick that ends what starts at `at`."""
    while at < len(text) and text[at] != "`":
        at += 2 if text[at] == "\\" else 1
    if at >= len(text):
        raise Unclosed
    return at


def _inner(text: str, at: int, bodies: list[str], quoted: bool) -> tuple[str, int]:
    """(what to keep, the place after it) for the $(...), ${...} or `...` at `at`. Inside double quotes a body with a quote, a
    backslash, a comment or a case in it goes to `bodies`, to be read on its own, and a variable that nobody knows takes its place."""
    if text[at] == "`":
        end = _backtick(text, at + 1)
        body, start, close = text[at + 1:end], "`", "`"
    elif text[at + 1] == "(":
        kept, end = _command(text, at + 2, ")", nested := [])
        body, start, close = text[at + 2:end], "$(", ")"
        if not quoted:
            bodies += nested
            return start + kept + close, end + 1
    else:
        kept, end = _brace(text, at + 2, bodies, quoted)
        return "${" + kept + "}", end + 1
    if not re.search(r"[\"'\\#]|\bcase\b", body):
        return start + body + close, end + 1
    bodies.append(re.sub(r"\\([\\`$\"])" if quoted else r"\\([\\`$])", r"\1", body) if start == "`" else body)
    return UNKNOWN, end + 1


def _double(text: str, at: int, bodies: list[str]) -> tuple[str, int]:
    """(the inside, the place of the closing quote) of the double quotes whose inside starts at `at`."""
    kept = []
    while at < len(text) and text[at] != '"':
        if text[at] == "\\":
            kept.append(text[at:at + 2])
            at += 2
        elif text[at] == "`" or text[at] == "$" and text[at + 1:at + 2] in ("(", "{"):
            piece, at = _inner(text, at, bodies, True)
            kept.append(piece)
        else:
            kept.append(text[at])
            at += 1
    if at >= len(text):
        raise Unclosed
    return "".join(kept), at


def _brace(text: str, at: int, bodies: list[str], quoted: bool) -> tuple[str, int]:
    """The same for ${...}. In double quotes an apostrophe in it is a letter after :- and the like, and a quote after # % / ^ and the comma."""
    kept, letter = [], quoted and bool(PLAIN_BRACE.match(text, at))
    while at < len(text) and text[at] != "}":
        if text[at] == "\\":
            kept.append(text[at:at + 2])
            at += 2
        elif text[at] == '"':
            inside, end = _double(text, at + 1, bodies)
            kept.append(inside if quoted else f'"{inside}"')
            at = end + 1
        elif text[at] == "'" and not letter:
            end = text.find("'", at + 1)
            if end < 0:
                raise Unclosed
            kept.append(" " * (end + 1 - at) if quoted else text[at:end + 1])
            at = end + 1
        elif text[at] == "`" or text[at] == "$" and text[at + 1:at + 2] in ("(", "{"):
            piece, at = _inner(text, at, bodies, quoted)
            kept.append(piece)
        else:
            kept.append(text[at])
            at += 1
    if at >= len(text):
        raise Unclosed
    return "".join(kept), at


def _command(text: str, at: int, close: str, bodies: list[str]) -> tuple[str, int]:
    """The same for commands up to `close`, or to the end of the text. At the top level what never closes is kept as it is."""
    kept, depth, cases, fresh, name = [], 0, [], True, True  # fresh: a word can start here; name: that word would be a command
    while at < len(text):
        char, start = text[at], at
        try:
            if char == close and not depth and not cases:
                return "".join(kept), at
            if char == "\\":
                kept.append(text[at:at + 2])
                at += 2
                fresh, name = (fresh, name) if text[start + 1:at] == "\n" else (False, False)
                continue
            if char == "#" and fresh:
                end = text.find("\n", at)
                at = len(text) if end < 0 else end
                continue
            if char == "'" or text.startswith("$'", at):
                end = at + 1 + (char == "$")
                while end < len(text) and text[end] != "'":
                    end += 2 if char == "$" and text[end] == "\\" else 1
                if end >= len(text):
                    raise Unclosed
                kept.append(re.sub(r"\\(.)", lambda match: "_" if match[1] == "'" else match[0], text[at:end + 1], flags=re.S) if char == "$" else text[at:end + 1])
                at = end + 1
            elif char == '"':
                inside, end = _double(text, at + 1, bodies)
                kept.append(f'"{inside}"')
                at = end + 1
            elif char == "`" or char == "$" and text[at + 1:at + 2] in ("(", "{"):
                piece, at = _inner(text, at, bodies, False)
                kept.append(piece)
            else:
                word = BARE_WORD.match(text, at) if fresh and name else None
                if word and word[0] in ("case", "esac"):
                    if word[0] == "case":
                        cases.append(depth)
                    elif cases:
                        cases.pop()
                if char == "(":
                    depth += 1
                elif char == ")" and not (cases and cases[-1] == depth):
                    depth -= 1
                kept.append(word[0] if word else char)
                at += len(kept[-1])
                if word:
                    fresh, name = False, word[0] in BEFORE_COMMAND
                elif char in " \t":
                    fresh = True
                else:
                    fresh = name = char in ";&|()\n"
                    if not fresh and word is None and char in "{!":
                        name = True
                continue
            fresh = name = False
        except Unclosed:
            if close:
                raise
            return "".join(kept) + text[start:], len(text)
    if close:
        raise Unclosed
    return "".join(kept), at


def plain_quotes(command: str) -> tuple[str, list[str]]:
    """(the command as a reader understands it who only knows '...', "..." and a backslash, the bodies taken out of it).

    Without this, `"$(grep '"' f)"` ended the outer quotes at the inner one, and an apostrophe in a comment opened a quote: a
    `git push` after either was read as quoted text and let through, and harmless text was read as a command (2026-12-23)."""
    bodies: list[str] = []
    text, _ = _command(command, 0, "", bodies)
    return text, bodies


def _all_plain(command: str) -> list[str]:
    """The command and every command in a substitution of it, at any depth, each as plain_quotes gives it."""
    text, taken = plain_quotes(command)
    return [text, *(inner for body in [*substitutions(text), *taken] for inner in _all_plain(body))]


def _argument(joined: str, piece: str) -> bool:
    """Whether `piece`, which runs up to the next $(, only continues an argument of the command in `joined`."""
    word = piece[:-1]
    if not joined or not re.fullmatch(r"[ \t]*[\w.:/,=@%+-]*", word):
        return False
    if word == word.lstrip() and ASSIGNMENT.fullmatch(joined.rsplit(None, 1)[-1]):
        return True  # NAME=$(a):$(b)
    name = next((token[0] for token in re.finditer(r"\S+", joined) if not ASSIGNMENT.fullmatch(token[0])), "")  # only the first: the line may be long
    return bool(name) and name not in BEFORE_COMMAND and bool(re.fullmatch(r"[\w./-]+", name))


def segments(command: str) -> list[str]:
    """Simple commands of a shell line: split at ; & | && || ( ) and newlines outside
    quotes, keeping redirections such as >| 2>&1 &> together, plus the bodies of
    $(...) and backticks.

    A command with a $(...) in it is also returned whole, with a variable that nobody knows in place of each
    substitution: cut at the brackets, `git -C $(pwd) push` showed no push. The text between two substitutions,
    as in `$(id -u):$(id -g)`, is left out when it is certainly part of an argument (2026-12-22)."""
    whole, taken = plain_quotes(command)
    command = without_arithmetic(whole)
    parts, current, quote, index = [], [], None, 0
    joined, outer = "", []  # this command so far, and the commands around it
    while index < len(command):
        char = command[index]
        before = "".join(current).rstrip()[-1:] if char in "|&" and not quote else ""
        after = command[index + 1:index + 2]
        if quote:
            if char == "\\" and quote == '"' and after:
                current.append(command[index:index + 2])
                index += 2
                continue
            if char == quote:
                quote = None
            current.append(char)
        elif char in "'\"":
            quote = char
            current.append(char)
        elif char == "\\" and after:
            current.append(command[index:index + 2])
            index += 2
            continue
        elif (char == "|" and before == ">") or (char == "&" and (before == ">" or after == ">")):
            current.append(char)  # >|, 2>&1, &>, &>>
        elif char in ";&|\n()":
            piece = "".join(current)
            substitution = char == "(" and piece.endswith("$") and command[index - 1] == "$"
            if not (substitution and _argument(joined, piece)):
                parts.append(piece)
            joined += piece[:-1] + UNKNOWN if substitution else piece
            if char == "(":
                outer.append(joined if substitution else "")
                joined = ""
            else:
                if UNKNOWN in joined:
                    parts.append(joined)
                joined = outer.pop() if char == ")" and outer else ""
            current = []
        else:
            current.append(char)
        index += 1
    parts.append("".join(current))
    parts += [text for text in [joined + "".join(current), *outer] if UNKNOWN in text]  # `outer`: the line ends inside its brackets
    return [part for part in parts + [s for body in [*substitutions(whole), *taken] for s in segments(body)] if part.strip()]


def _wrapped(text: str) -> bool:
    """Whether the first parenthesis closes at the very end."""
    depth = 0
    for place, char in enumerate(text):
        depth += {"(": 1, ")": -1}.get(char, 0)
        if depth == 0:
            return char == ")" and place == len(text) - 1
    return False


def _arithmetic(inner: str) -> bool:
    """Whether the inside of $(...) is the (...) of $((...)), which calculates and runs nothing but the substitutions in it.
    Two words side by side are not arithmetic, and neither is $((a); (b)): those stay commands. So does anything with a quote,
    a backslash, a comment or a second line, which can hide where the parentheses really close."""
    bare = re.sub(r"\$\([^()]*\)|`[^`]*`", "0", inner)
    return _wrapped(inner) and bool(re.fullmatch(r"[\w \t+*/%<>=!&|^~?:,()$\[\]{}-]*", bare)) and not re.search(r"(?<!\w)[^\WA-Za-z_]*[A-Za-z_]\w*[ \t]+[A-Za-z_/-]", bare)


def without_arithmetic(text: str) -> str:
    """The text with each $((...)) read as a number, so that its parentheses do not look like subshells."""
    start = text.find("$((")
    while start >= 0:
        depth, end = 0, start + 1
        while end < len(text):
            depth += {"(": 1, ")": -1}.get(text[end], 0)
            if depth == 0:
                break
            end += 1
        if _arithmetic(text[start + 2:end]):
            text = text[:start] + "0" + text[end + 1:]
        start = text.find("$((", start + 1)
    return text


def substitutions(text: str, quotes: bool = True) -> list[str]:
    """Bodies of $(...) and backticks that the shell would run.

    With quotes, text inside single quotes is skipped (it is never expanded) and
    double quotes are tracked, so the apostrophe in "it's" does not start a quote.
    A heredoc body is passed with quotes=False: quotes there are ordinary text."""
    bodies, index, quote = [], 0, None
    while index < len(text):
        char = text[index]
        if quote == "'":
            quote = None if char == "'" else quote
            index += 1
            continue
        if char == "\\":
            index += 2
            continue
        if quotes and char == "'" and quote is None:
            quote = "'"
        elif quotes and char == '"':
            quote = None if quote == '"' else '"'
        elif char == "$" and text[index + 1:index + 2] == "(":
            depth, end = 0, index + 1
            while end < len(text):
                depth += {"(": 1, ")": -1}.get(text[end], 0)
                if depth == 0:
                    break
                end += 1
            inner = text[index + 2:end]
            if _arithmetic(inner):
                bodies.extend(substitutions(inner[1:-1], quotes=False))
            else:
                bodies.append(inner)
            index = end
        elif char == "`":
            end = text.find("`", index + 1)
            end = len(text) if end < 0 else end
            bodies.append(text[index + 1:end])
            index = end
        index += 1
    return bodies


HEREDOC = re.compile(r"(?<![<\\])<<(?!<)(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|(\\?)([^\s;&|<>()'\"`]+))")
# Programs that run what they read on standard input as shell commands.
SHELL_READERS = SHELLS | {"eval", "source", ".", "ssh", "fish"}


# Words that can stand before a command without being its name.
BEFORE_COMMAND = {"if", "elif", "while", "until", "then", "do", "else", "time", "!", "builtin", "command", "exec", "coproc"}


def _sources(visible: str, name: str = "source") -> bool:
    """Whether "source" (or ".") is the command somewhere on this line. Both are ordinary words too: `agf read cite`,
    and the current folder in `cp notes.txt . && python3 - <<'E'`. A backtick starts a command too, or ends one."""
    for match in re.finditer(rf"(?<![^\s;&|(){{}}\\`]){re.escape(name)}(?![^\s;&|()<>`])", visible):
        before = re.split(r"[;&|(){}`]", re.sub(r"\d*[<>]+&?[ \t]*[^\s;&|()<>]*", " ", visible[:match.start()].rstrip("\\")))[-1]
        if all(word in BEFORE_COMMAND or word.startswith(("-", "$")) or "=" in word for word in before.split()):
            return True
    return False


def strip_heredocs(command: str) -> tuple[str, list[str]]:
    """(command without the heredoc bodies that are only data, unquoted bodies).

    A heredoc body is text on the program's standard input. When that program is
    a shell (`bash <<'EOF'`, `cat <<EOF | sh`, `eval "$(cat <<EOF ...)"`), the
    body is commands and stays in the command. Otherwise a body under a quoted
    delimiter (<<'EOF', <<"EOF", <<\\EOF) is never expanded and is dropped; an
    unquoted body is dropped too, but returned so that its $(...) and backticks,
    which do run, are checked. A heredoc without its closing line keeps the rest
    of the command, so nothing is skipped by mistake."""
    lines, kept, expanded, index = command.split("\n"), [], [], 0
    while index < len(lines):
        line = lines[index]
        kept.append(line)
        index += 1
        # Hide quoted text and arithmetic, except a quoted delimiter right after <<.
        visible = re.sub(r"(['\"])(source|\.)\1", r" \2 ", line)
        visible = re.sub(r"'[^']*'|\"[^\"]*\"", lambda m: m.group() if re.search(r"(?<!<)<<-?$", line[:m.start()].rstrip(" \t")[-4:]) else " " * len(m.group()), visible)
        visible = re.sub(r"\$\(\([^)]*\)\)", lambda m: " " * len(m.group()), visible)
        readers = {os.path.basename(word).lstrip("\\") for word in re.findall(r"[^\s;&|()<>`]+", visible)} & SHELL_READERS
        readers -= {name for name in ("source", ".") if name in readers and not _sources(visible, name)}
        for dash, single, double, backslash, bare in HEREDOC.findall(visible):
            delimiter, quoted = single or double or bare, bool(single or double or backslash)
            body, closed = [], False
            while index < len(lines):
                candidate = lines[index].lstrip("\t") if dash else lines[index]
                index += 1
                if candidate == delimiter:
                    closed = True
                    break
                body.append(lines[index - 1])
            if readers or not closed:
                kept.extend(body)
            elif not quoted:
                expanded.append("\n".join(body))
    return "\n".join(kept), expanded


def blank_quotes(segment: str) -> str:
    """The segment with quoted text replaced by spaces, so `echo "a > b"` has no redirection."""
    out, quote = [], None
    for char in segment:
        if quote:
            out.append(" ")
            if char == quote:
                quote = None
        elif char in "'\"":
            quote = char
            out.append(" ")
        else:
            out.append(char)
    return "".join(out)


def open_split_strings(command: str) -> str:
    """The command with the string of every `env -S` as plain words. Quotes and bars in it become spaces: none is left open, and env starts no pipe.
    An `env -S` that is only mentioned inside quotes is left alone: read as a real one, it took the text up to the next quote with it."""
    if "env" not in command:
        return command
    parts, at, bare = [], 0, blank_quotes(command)
    while (match := SPLIT_STRING.search(command, at)):
        name = command.index("env", match.start())
        if bare[name] == " ":
            parts.append(command[at:name + 3])
            at = name + 3
            continue
        parts.append(command[at:match.start()] + match[1] + "-S " + re.sub(r"['\"|]", " ", match[2]) + " ")
        at = match.end()
    return "".join(parts) + command[at:]


def words(segment: str) -> list[str]:
    try:
        return shlex.split(segment, posix=True)
    except ValueError:
        return segment.split()


VARIABLE = re.compile(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))")
ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)", re.S)
DECLARES = {"export", "declare", "typeset", "local", "readonly"}


def expand(word: str, variables: dict | None, cwd: Path) -> str | None:
    """The word with $NAME and ${NAME} filled in from assignments earlier on the same
    command line, $PWD from the tracked directory, else the hook's environment. None when
    something stays unknown: an unset name, $(...), backticks, ${X:-y}, $1 (2026-12-04:
    `R=<project>; rm $R/x` was not refused). variables=None leaves the word as it is."""
    if variables is None or ("$" not in word and "`" not in word):
        return word
    unknown = False

    def fill(match: re.Match) -> str:
        nonlocal unknown
        name = match.group(1) or match.group(2)
        value = variables[name] if name in variables else str(cwd) if name == "PWD" else os.environ.get(name)
        if value is None:
            unknown = True
            return ""
        return value
    result = VARIABLE.sub(fill, word)
    return None if unknown or "$" in result or "`" in result else result


def remember(assignments: list[str], variables: dict, cwd: Path) -> None:
    for item in assignments:
        if (match := ASSIGNMENT.fullmatch(item)):
            variables[match.group(1)] = expand(match.group(2), variables, cwd)


def inside_wsl(argv: list[str]) -> str | None:
    """The command line that `wsl.exe` hands to the other Linux, or None when it starts no command there."""
    while argv and (argv[0].startswith("-") or argv[0] == "~"):
        option, _, value = argv[0].partition("=")
        if option == "--unregister":
            raise Refuse(f"deletes a whole Linux installation with everything in it (wsl --unregister){NEVER}")
        if option in {"-u", "--user"} and (value or (argv[1] if len(argv) > 1 else "")) in {"root", "0"}:
            elevate()
        argv = argv[2:] if option in WSL_VALUES and not value else argv[1:]
        if option in {"--", "-e", "--exec"}:
            break
    if len(argv) == 1:
        return argv[0]
    # Windows keeps quotes only around words with spaces; the shell there reads all the others as they stand.
    return " ".join(shlex.quote(word) if re.search(r"\s", word) or not word else word for word in argv) or None


def agf_at(argv: list[str]) -> int | None:
    """Where agf stands among the first words: agf, agf.py, agf.sh or agf.ps1, by any path."""
    return next((index for index, word in enumerate(argv[:8]) if AGF_FILE.fullmatch(word) or word.endswith("agf.py")), None)


def agf_started(argv: list[str]) -> int | None:
    """Where agf stands when it is what this command starts, by itself or through Python or a shell; else None."""
    at = agf_at(argv)
    # What follows -c is a text to run, whatever it ends with; it is checked as a command line of its own (review 2026-12-25).
    powershell = at and re.match(r"(?:pwsh|powershell)", os.path.basename(argv[0].replace("\\", "/")), re.I)
    if at and any(re.fullmatch(r"(?i:-c[a-z]*|-e|-ec|-enc[a-z]*)" if powershell else r"-[A-Za-z]*c[A-Za-z]*", word) for word in argv[1:at]):
        return None
    if at is None or at and not AGF_STARTERS.fullmatch(os.path.basename(argv[0].replace("\\", "/"))) \
            or any(not word.startswith("-") and before.lower() not in ("-x", "-w", "-o", "-ep", "-ex", "-executionpolicy")
                   for before, word in zip(argv, argv[1:at])):
        return None
    return at


def agf_starts(argv: list[str]) -> list[str] | None:
    """The command that agf starts for the caller, or None. Without this, `agf run -- git push` was not seen (2026-12-24)."""
    at = agf_started(argv)
    if at is None:
        return None
    rest = list(itertools.dropwhile(lambda word: word.startswith("-"), argv[at + 1:]))
    kind = rest[0] if rest else ""
    if kind in ("limits", "check"):
        rest = list(itertools.dropwhile(lambda word: word.startswith("-"), rest[1:]))
    if kind == "bug" or kind == "check" and rest[:1] == ["bug"]:
        # Taken out of AGF on 2026-12-26, but an older copy in a project still runs what follows --, the text of --tests, and for --fixed
        # commands from a record. The last two are not looked up any more, so they are refused (review 2026-12-26).
        own, _, runs = (rest[:rest.index("--")], "--", rest[rest.index("--") + 1:]) if "--" in rest else (rest, "", None)
        if any(len(name) > 4 and "--tests".startswith(name) or len(name) > 2 and "--fixed".startswith(name) for name in (word.partition("=")[0] for word in own)):
            raise Refuse("this older command of AGF runs other commands that the hook does not see; run the program and the tests by themselves")
        return runs
    if kind not in AGF_RUNNERS or rest[:1] != ["run"]:
        return None
    rest = rest[1:]
    while rest and rest[0].startswith("-"):
        if rest[0] == "--":
            return rest[1:]
        rest = rest[2:] if len(rest[0]) > 2 and any(option.startswith(rest[0]) for option in AGF_RUNNERS[kind]) else rest[1:]
    return rest


def joined(segment: str) -> str:
    """The segment with every line that ends in a backslash joined to the next, as a shell reads it: `git \\` and `push` on two lines
    was no push for this hook (review 2026-12-26). Between single quotes the text stays; whoever runs it joins it there."""
    if "\\\n" not in segment:
        return segment
    out, quote, index = [], "", 0
    while index < len(segment):
        char, two = segment[index], segment[index:index + 2]
        if quote == "'":
            quote = "" if char == "'" else quote
        elif char == "\\" and len(two) == 2:
            if two != "\\\n" or quote == "$":
                out.append(two)
            index += 2
            continue
        elif quote == "$":
            quote = "" if char == "'" else quote
        elif char == '"':
            quote = "" if quote else char
        elif char == "'" and not quote:
            quote = "$" if index and segment[index - 1] == "$" else "'"
        out.append(char)
        index += 1
    return "".join(out)


def heavy(name: str, argv: list[str]) -> str | None:
    """Why this command can use up the memory of the computer, or None. Only a reminder: it never refuses."""
    name, given = name.lower().removesuffix(".exe"), argv[1:]
    if name in ("docker", "podman"):
        if given[:1] == ["build"] or given[:1] in (["buildx"], ["image"], ["compose"]) and "build" in given[1:3]:
            return "an image build has no memory limit of its own, and a compile inside it uses as many jobs as it asks for"
        if (given[1:2] if given[:1] == ["container"] else given[:1]) in (["run"], ["create"]) and not any(word in ("-m", "--memory") or word.startswith(("--memory=", "-m=")) for word in given):
            return "this container has no memory limit (--memory, --memory-swap, --cpus)"
        return None
    if name not in ("make", "gmake", "ninja", "cargo", "cmake") or name == "cargo" and given[:1] not in (["build"], ["test"], ["b"], ["t"]) or name == "cmake" and "--build" not in given:
        return None
    everything, jobs = os.cpu_count() or 1, None
    for index, word in enumerate(given):
        if match := re.fullmatch(r"(?:-j|--jobs|--parallel)(=?)(.*)", word):
            value = match[2] or (given[index + 1] if index + 1 < len(given) and not match[1] else "")
            jobs = int(value) if value.isdigit() else everything
    if jobs is None:
        jobs = everything if name in ("ninja", "cargo") else 1
    try:
        found = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(encoding="ascii"), re.M)
    except (OSError, ValueError):  # Windows, macOS
        return None
    room = int(found[1]) // 1024 if found else None
    if room is None or jobs <= max(1, room // JOB_MB):
        return None
    return f"{jobs} compile jobs can need {jobs * JOB_MB} MB in a large project, and {room} MB are available"


def unwrap(argv: list[str]) -> tuple[list[str], str | None]:
    """Remove keywords, assignments and wrappers; (argv, shell string to check) for
    `env -S` and `rtk run`, whose argument is itself a command line."""
    git_env: list[str] = []
    while argv:
        name = os.path.basename(argv[0])
        if name in ELEVATE:  # in command position only: `grep sudo notes` is not an attempt
            elevate()
        if argv[0] in KEYWORDS or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", argv[0]):
            skipper = re.fullmatch(r"(HUSKY|LEFTHOOK|PRE_COMMIT_ALLOW_NO_CONFIG|SKIP)=.*", argv[0])
            if skipper and (skipper.group(1) != "SKIP" or next((os.path.basename(word) for word in argv[1:] if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", word)), "") in ("git", "pre-commit")):
                raise Refuse(f"turns git hooks off with {skipper.group(1)}={NEVER}")
            assignment = re.fullmatch(r"(GIT_DIR|GIT_WORK_TREE)=(.*)", argv[0])
            if assignment:  # a literal GIT_DIR= in front of git points it at another repository (Phase 4 review, M6)
                git_env.append(("--git-dir=" if assignment.group(1) == "GIT_DIR" else "--work-tree=") + assignment.group(2))
            argv = argv[1:]
        elif name in WRAPPERS:
            if name == "command" and any(re.fullmatch(r"-p*[vV][pvV]*", word) for word in itertools.takewhile(lambda word: word.startswith("-") and word != "--", argv[1:])):
                break  # `command -v NAME` only says where NAME is; it runs nothing (2026-12-23)
            argv = argv[1:]
            while argv and argv[0].startswith("-") and argv[0] != "-":
                option = argv[0]
                split = re.fullmatch(r"(?:-[i0v]*S|--s[a-z-]*(?:[=\s]|$))(.*)", option, re.S) if name == "env" else None
                if split and (split[1] or len(argv) > 1):  # env reads the string as its own arguments, options too, then the words that follow it
                    string, rest = (split[1], argv[1:]) if split[1] else (argv[1], argv[2:])
                    return [], " ".join(["env", string.lstrip("="), *(shlex.quote(word) for word in rest)])
                takes_next = option in WRAPPERS[name] or name == "env" and re.fullmatch(r"-[i0v]+[uC]", option)
                argv = argv[2:] if takes_next else argv[1:]
            if name == "timeout" and argv and re.fullmatch(r"[0-9.]+[smhd]?", argv[0]):
                argv = argv[1:]
        elif name.lower() in WSL:
            return [], inside_wsl(argv[1:])
        elif name == "rtk":
            argv = argv[1:]
            while argv and argv[0].startswith("-"):
                argv = argv[1:]
            if argv and argv[0] == "run":
                return [], " ".join(argv[1:])
            if argv and argv[0] in RTK_WRAPPING:
                argv = argv[1:]
        elif (started := agf_starts(argv)) is not None:
            argv = started
        elif agf_started(argv) and not argv[at := agf_started(argv)].lower().endswith("agf.py"):
            argv = argv[at:]  # `sh scripts/agf.sh ...` is judged as agf, not as a shell with a script
        else:
            break
    while argv and argv[-1] in {"}", "fi", "done"}:
        argv = argv[:-1]
    if git_env and argv and os.path.basename(argv[0]) == "git":
        argv = [argv[0], *git_env, *argv[1:]]
    return argv, None


def git_parts(argv: list[str]) -> tuple[str | None, list[str], list[str]]:
    """(subcommand, its arguments, directories named by -C, --git-dir or --work-tree).

    `-C a -C b` runs in a/b, and --git-dir and --work-tree are read from the -C before
    them, as git does (Phase 4 review, M5)."""
    directories, index, here = [], 1, None

    def join(value: str) -> str:
        return value if here is None else str(Path(here) / Path(value).expanduser())

    while index < len(argv):
        token = argv[index]
        if token in GIT_OPTIONS_WITH_VALUE:
            if index + 1 < len(argv):
                if token == "-C":
                    here = join(argv[index + 1])
                elif token in {"--git-dir", "--work-tree"}:
                    directories.append(join(argv[index + 1]))
            index += 2
        elif token.startswith("--") and "=" in token:
            if token.startswith(("--git-dir=", "--work-tree=")):
                directories.append(join(token.split("=", 1)[1]))
            index += 1
        elif token.startswith("-"):
            index += 1
        else:
            return token, argv[index + 1:], ([here] if here is not None else []) + directories
    return None, [], ([here] if here is not None else []) + directories


def git_writes(sub: str, args: list[str]) -> bool:
    positional = [a for a in args if not a.startswith("-")]
    if sub == "branch":
        listing = {"-l", "--list", "-a", "--all", "-r", "--remotes", "-v", "-vv", "--verbose", "--show-current",
                   "--contains", "--no-contains", "--merged", "--no-merged", "--points-at", "--format", "--sort"}
        changing = {"-d", "-D", "--delete", "-m", "-M", "--move", "-c", "-C", "--copy", "-f", "--force", "-u",
                    "--set-upstream-to", "--unset-upstream", "--edit-description", "-t", "--track"}
        flags = {a.split("=", 1)[0] for a in args if a.startswith("-")}
        return bool(flags & changing) or (bool(positional) and not flags & listing)
    if sub == "tag":
        flags = {a.split("=", 1)[0] for a in args if a.startswith("-")}
        if flags & {"-a", "-s", "-u", "-d", "--delete", "-f", "--force", "-m", "-F", "--annotate", "--sign"}:
            return True
        return bool(positional) and not flags & {"-l", "--list", "-n", "--contains", "--points-at", "--merged"}
    if sub == "stash":
        return not positional or positional[0] not in {"list", "show"}
    if sub == "remote":
        return bool(positional) and positional[0] in {"add", "remove", "rm", "rename", "set-url", "set-head", "prune"}
    if sub == "config":
        return not any(a in {"--get", "--get-all", "--list", "-l", "--get-regexp"} for a in args)
    return sub in GIT_WRITES


def option_values(argv: list[str], names: set[str]) -> list[str]:
    """Values of the given options, in the `-o VALUE`, `-oVALUE`, bundled `-fsSLo VALUE` and `--name=VALUE` forms."""
    values = []
    for index, token in enumerate(argv):
        for name in names:
            if token == name and index + 1 < len(argv):
                values.append(argv[index + 1])
            elif name.startswith("--") and token.startswith(name + "="):
                values.append(token.split("=", 1)[1])
            elif len(name) == 2 and token[:1] == "-" and token[:2] != "--":
                at = token.find(name[1], 1)
                if at < 1 or (at > 1 and not token[1:at].isalnum()):
                    continue
                if at + 1 < len(token):
                    values.append(token[at + 1:])
                elif index + 1 < len(argv):
                    values.append(argv[index + 1])
    return values


def short_flags(argv: list[str]) -> str:
    return "".join(a[1:] for a in argv if a.startswith("-") and not a.startswith("--"))


def check_bash(command: str, cwd: Path, config: dict, depth: int = 0, variables: dict | None = None) -> None:
    if depth > BASH_MAX_DEPTH:
        raise Refuse(f"nests commands deeper than {BASH_MAX_DEPTH} levels, which the hook does not check")
    stack: list[Path] = []
    variables = {} if variables is None else dict(variables)
    if "*** Begin Patch" in command:  # Codex's apply_patch can also run through the shell (review 2026-12-05)
        check_patch(command, cwd, config)
    read = [command, *_all_plain(strip_heredocs(command)[0])]
    if any(SHELL_INPUT.search(blank_quotes(form).replace("\\\n", "")) for text in read for form in (text, open_split_strings(text))):  # a backslash at the end of a line joins it to the next
        raise Refuse("feeds commands to a shell through a pipe or a here-string; run the command directly so it can be checked")
    command, expanded = strip_heredocs(command)
    for body in expanded:
        for inner in substitutions(body, quotes=False):
            check_bash(inner, cwd, config, depth + 1, variables)
    for segment in map(joined, segments(command)):
        # Operators are found where nothing is quoted; the target is then read from
        # the original text, so `> "/protected/a"` is still seen.
        for match in re.finditer(r"(?<![0-9<>&])(\d?>>?\|?|&>>?)(?!&)", blank_quotes(segment)):
            rest = words(segment[match.end():])
            target = expand(rest[0], variables, cwd) if rest else None
            if rest and (root := protected(rest[0] if target is None else target, cwd, config)):
                raise Refuse(f"redirects output into the protected path {root}")
            if rest:
                refuse_switch(rest[0] if target is None else target, cwd, "redirects output into")
        for match in re.finditer(r"(?<![0-9<&])<(?![<(&])", blank_quotes(segment)):
            if (rest := words(segment[match.end():])) and (source := expand(rest[0], variables, cwd)):
                reads_from(place_of(source, cwd))
        # Redirections are not arguments: drop a bare operator with its target, and
        # an operator written together with its target (>file, 2>&1, <in).
        tokens, skip = [], False
        for token in words(segment):
            if skip:
                skip = False
            elif re.fullmatch(r"\d?(>>?\|?|<<?<?)|&>>?", token):
                skip = True
            elif not re.fullmatch(r"\d?(>>?\|?|<)\S+|&>>?\S+", token):
                tokens.append(token)
        if tokens and all(ASSIGNMENT.fullmatch(token) for token in tokens):
            remember(tokens, variables, cwd)  # `R=x a=b` alone; `R=x cmd $R` uses the old R, so it is not remembered
        elif tokens and tokens[0] in DECLARES:
            remember([token for token in tokens[1:] if not token.startswith("-")], variables, cwd)
        if any(re.match(r"GIT_CONFIG\w*=", token) for token in tokens):
            raise Refuse("sets git configuration through GIT_CONFIG_* variables; the hook cannot check what git then runs")
        # The whole command is searched last: done for every segment, a long command took seconds (2026-12-25).
        if any(re.match(r"(?:AGF_SESSION|XDG_STATE_HOME|XDG_DATA_HOME|HOME)=", token) for token in tokens) and SAFE_COMMAND.search(command):
            raise Refuse("sets a variable that moves where the safe commands keep the sudo count, the grant use log and the backups")
        argv, nested = unwrap(tokens)
        if nested is not None:
            check_bash(nested, cwd, config, depth + 1, variables)
        if not argv:
            continue
        if "$" in argv[0] or "`" in argv[0]:  # the command name itself comes from a variable
            resolved = expand(argv[0], variables, cwd)
            if resolved is None:
                raise Refuse(f"runs a command whose name the hook cannot tell ({argv[0]})")
            if len(words(resolved)) > 1:  # `g='git push'; $g`: check what the variable really runs (second review)
                check_bash(" ".join([resolved, *(shlex.quote(item) for item in argv[1:])]), cwd, config, depth + 1, variables)
                continue
            argv = [resolved, *argv[1:]]
            if os.path.basename(resolved) in ELEVATE:
                elevate()
        if os.path.basename(argv[0]).startswith("git-") and len(os.path.basename(argv[0])) > 4:
            argv = ["git", os.path.basename(argv[0])[4:], *argv[1:]]  # git-push and /usr/lib/git-core/git-push are git push
        name = os.path.basename(argv[0])
        if name == "cd":
            target = next((a for a in argv[1:] if not a.startswith("-")), "~")
            target = expand(target, variables, cwd) or target
            cwd = (cwd / Path(target).expanduser()).resolve()
            continue
        if name == "pushd":
            target = next((a for a in argv[1:] if not a.startswith(("-", "+"))), None)
            if target:
                target = expand(target, variables, cwd) or target
                stack.append(cwd)
                cwd = (cwd / Path(target).expanduser()).resolve()
            elif len(argv) == 1 and stack:  # bare pushd swaps with the top
                cwd, stack[-1] = stack[-1], cwd
            continue
        if name == "popd":
            if len(argv) == 1 and stack:
                cwd = stack.pop()
            continue
        if name in SHELLS or name == "eval":
            if name == "eval":
                check_bash(" ".join(argv[1:]), cwd, config, depth + 1, variables)
                continue
            for index, token in enumerate(argv[1:], 1):
                if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", token):
                    check_bash(argv[index + 1] if index + 1 < len(argv) else "", cwd, config, depth + 1, variables)
                    break
            else:
                agf_standard(argv, cwd)
                check_strict(name, argv, cwd, variables)
            continue
        if WINDOWS_SHELL.fullmatch(name):
            check_windows_shell(name, argv, cwd, config, depth, variables)
        if reason := heavy(name, argv):
            HEAVY.append(reason)
        check_simple(name, argv, cwd, config, variables)


WINDOWS_SHELL = re.compile(r"(?:pwsh|powershell|cmd)(?:\.exe)?", re.I)


# What changes files in PowerShell: which words after the cmdlet, or its short name, are files that change, and which are removed.
PS_FILES = {**dict.fromkeys(("remove-item", "ri", "rm", "del", "erase", "rd", "rmdir", "clear-content", "clc"), "removes"),
            **dict.fromkeys(("move-item", "mi", "mv", "move", "rename-item", "rni", "ren"), "moves"),
            **dict.fromkeys(("copy-item", "cpi", "cp", "copy"), "copies"),
            **dict.fromkeys(("set-content", "sc", "add-content", "ac", "out-file", "new-item", "ni", "tee-object", "tee"), "writes")}
PS_PATHS = ("-path", "-literalpath", "-filepath", "-pspath", "-lp")
PS_VALUES = ("-value", "-encoding", "-itemtype", "-type", "-filter", "-include", "-exclude", "-width", "-stream", "-erroraction", "-ea", "-inputobject", "-credential")
PS_LISTS = ("get-childitem", "gci", "ls", "dir", "get-item", "gi")
PS_GOES = ("set-location", "sl", "cd", "chdir", "push-location", "pushd")
PS_WORD = re.compile(r""""[^"]*"|'[^']*'|[^\s,"']+""")
PS_START = re.compile(r"\s*(?:git|gh|glab|agf|py|bash|sh|env|sudo|gsudo|wsl|rm|curl|npm|npx|node|docker|pwsh|powershell|cmd)(?![\w-]*-\w)|\s*[^\s$=]*[/\\][^\s$=]+\s", re.I)
# A here-string, a comment or a quoted text: nothing in them is a command. A quote that nothing closes stays an ordinary character.
PS_TEXT = re.compile(r"""@(?P<q>['"])[ \t]*\r?\n(?:.*?\n)?(?P=q)@|<\#.*?\#>|(?<![^\s;|&(){}])\#[^\n]*|'(?:[^']|'')*'|"(?:[^"`]|`.|"")*\"""", re.S)
PS_REDIRECT = re.compile(r"""("[^"]*"|'[^']*')|(?<![0-9*&>])[1-6*]?>{1,2}\s*("[^"]*"|'[^']*'|[^\s"']+)?""")


def _ps_text(found: re.Match) -> str:
    """The same text in a form that is easy to split: no comment, no here-string, no quote inside quotes."""
    text = found[0]
    if text[0] in "<#":
        return " "
    if text[0] == "@":
        return '"' + re.sub(r"""["'`$\r\n]""", " ", text[2:-2]) + '"'
    return text[0] + (text[1:-1].replace("''", " ") if text[0] == "'" else re.sub(r'`.|""', " ", text[1:-1], flags=re.S)) + text[0]


def _ps_join(found: re.Match) -> str:
    """Join-Path A B as the path it gives."""
    return '"' + "/".join(word for word in (item.strip("\"'") for item in PS_WORD.findall(found[1])) if not word.startswith("-")) + '"'


def _ps_words(piece: str, values: dict) -> list[str]:
    """The words without their quotes, with the variables whose value is known; `$file.FullName` is the file."""
    def value(found: re.Match) -> str:
        return values.get(found[1].lower(), found[0])
    return [re.sub(r"\$\{?([\w:]+)\}?(?:\.(?:FullName|PSPath|Path)\b)?", value, word.strip("\"'")) for word in PS_WORD.findall(piece)]


def _ps_operands(words: list[str]) -> tuple[list[str], list[str], str | None, str]:
    """(plain words, words after -Path, the target after -Destination or -NewName, the word after -Name)."""
    plain, named, target, name, index = [], [], None, "", 1
    while index < len(words):
        option, _, value = words[index].partition(":") if words[index].startswith("-") else ("", "", "")
        option = option.lower()
        to = len(option) > 1 and ("-destination".startswith(option) or "-newname".startswith(option))
        called = len(option) > 2 and "-name".startswith(option)
        if not option:
            plain.append(words[index])
        elif to or called or len(option) > 1 and any(item.startswith(option) for item in PS_PATHS):
            value, index = (value, index) if value else (words[index + 1] if index + 1 < len(words) else "", index + 1)
            if to:
                target = value
            elif called:
                name = value
            else:
                named.append(value)
        elif any(item.startswith(option) for item in PS_VALUES) and not value:
            index += 1
        index += 1
    return plain, named, target, name


def check_cmdlet(words: list[str], cwd: Path, config: dict, source: str | None = None) -> bool:
    """Judge a cmdlet that changes files as rm, mv, cp and a redirect are judged; False when the words are something else.
    `source` is what the pipeline hands over: `Get-ChildItem x | Remove-Item` removes in x."""
    does = PS_FILES.get(words[0].lower()) if words else None
    if does is None:
        return False
    plain, named, target, name = _ps_operands(words)
    if does in ("moves", "copies"):
        if target is None and plain and len(plain) + len(named) > (0 if source else 1):
            target = plain.pop()
        changed, removed = [target] if target else [], [*named, *plain] if does == "moves" else []
    elif does == "removes":
        changed, removed = [], [*named, *plain]
    else:
        changed, removed = named or plain[:1], []
        if name:  # New-Item -Path FOLDER -Name FILE
            changed = [f"{changed[0] if changed else '.'}/{name}"]
    if source and does in ("moves", "removes"):
        removed = [source if path.startswith("$") else path for path in removed] or [source]
    for path in filter(None, [*changed, *removed]):
        if (root := protected(path, cwd, config)):
            raise Refuse(f"changes {path} in the protected path {root} with {words[0]}")
        refuse_switch(path, cwd, "changes", path in removed)
        if path in removed and (root := inside(path, cwd, config["delete_protected_paths"], entry=True)):
            raise Refuse(f"deletes {path} in the target project {root} with {words[0]}; deletion there is left to the user, "
                         "or with a delete grant from the user use `agf safe delete PATH --apply`, which backs up first")
    return True


def check_powershell(text: str, cwd: Path, config: dict, depth: int, variables: dict) -> None:
    """The text that PowerShell runs, piece by piece: folders it goes to, variables that hold a path, what a pipeline hands over."""
    if depth > BASH_MAX_DEPTH:
        raise Refuse(f"nests commands deeper than {BASH_MAX_DEPTH} levels, which the hook does not check")
    text = PS_TEXT.sub(_ps_text, re.sub(r"`\r?\n", " ", text))  # the backtick joins two lines
    if re.search(r"\$env:(?:HUSKY|LEFTHOOK|PRE_COMMIT_ALLOW_NO_CONFIG|SKIP)\s*=", text, re.I) and re.search(r"\bgit\b", text):
        raise Refuse(f"turns git hooks off with an environment variable{NEVER}")
    for _ in range(3):  # one inside the other
        text = re.sub(r"\(\s*Join-Path\s+([^()\n;|]*)\)", _ps_join, text, flags=re.I)
    text = re.sub(r"\bJoin-Path\s+([^()\n;|]+)", _ps_join, text, flags=re.I)
    values = {"home": str(Path.home()), "env:userprofile": str(Path.home()), "pwd": str(cwd),
              **{f"env:{name.lower()}": os.environ[name] for name in ("APPDATA", "LOCALAPPDATA", "TEMP", "TMP") if os.environ.get(name)}}
    source, at, level, last = None, 0, 0, ""  # `at`: how deep in brackets the source of the pipeline stands
    for piece, mark in re.findall(r"""((?:"[^"]*"|'[^']*'|[^;|&\n(){}"'])+)|([;|&\n(){}])""", text):
        if mark:
            level += (mark in "({") - (mark in ")}")
            at = min(at, level)
            if mark in ";\n" and level <= at and last != "|":
                source = None
            last = last if mark == "\n" else mark
            continue
        if not piece.strip():
            continue
        last = ""
        for found in PS_REDIRECT.finditer(piece):
            path = (_ps_words(found[2], values) or [""])[0] if found[2] else ""
            if path and not path.startswith("$"):
                if (root := protected(path, cwd, config)):
                    raise Refuse(f"redirects output into the protected path {root}")
                refuse_switch(path, cwd, "redirects output into")
        piece = PS_REDIRECT.sub(lambda found: found[1] or " ", piece)
        given = re.match(r"\s*(?:return\b\s*|(?:\[[\w.\[\]]+\]\s*)?\$[\w:]+\s*(?:\+?=|in\b)\s*)*", piece)[0]
        piece = piece[len(given):]
        words = _ps_words(piece, values)
        if not words:
            continue
        first, known = words[0].lower(), None
        check_strict(first, words, cwd, variables)
        if first in PS_LISTS:
            plain, named, *_ = _ps_operands(words)
            known = str(resolved((named or plain or ["."])[0], cwd))
        elif len(words) == 1 and piece.strip()[0] in "\"'$" and not words[0].startswith("$"):
            known = words[0]
        for name in re.findall(r"\$([\w:]+)\s*(?:\+?=|in\b)", given):
            values.pop(name.lower(), None)
            if known:
                values[name.lower()] = known
        if known:
            source, at = known, level
        elif first in PS_GOES:
            plain, named, *_ = _ps_operands(words)
            cwd = resolved((named or plain or ["~"])[0], cwd)
            values["pwd"] = str(cwd)
        elif first in ("invoke-expression", "iex"):
            check_powershell(" ".join(words[1:]), cwd, config, depth + 1, variables)
        elif not check_cmdlet(words, cwd, config, source):
            if first in ("start-process", "saps"):
                if re.search(r"\s-verb[\s:]+[\"']?runas\b", piece, re.I):
                    elevate()
                piece = " ".join(word.strip("\"'") for word in PS_WORD.findall(piece)[1:] if not word.startswith("-"))
            check_windows_program(re.sub(r"\$(?:\{HOME\}|HOME\b|env:USERPROFILE\b)", lambda _: str(Path.home()), piece, flags=re.I), cwd, config, depth, variables)


def check_windows_program(piece: str, cwd: Path, config: dict, depth: int, variables: dict) -> None:
    """One command of PowerShell or cmd that starts like a program is judged as bash would run it. A backslash is part of a path there."""
    plain = re.sub(r"""^\s*(["'])([^"']*)\1""", lambda found: found[2].replace("\\", "/").rsplit("/", 1)[-1], piece)  # & "C:\Program Files\Git\cmd\git.exe" status
    if PS_START.match(plain):
        check_bash(re.sub(r"^\s*([\w-]+)\.exe\b", r"\1", plain.strip().replace("\\", "/")), cwd, config, depth + 1, variables)


def check_windows_text(text: str, cwd: Path, config: dict, depth: int, variables: dict, powershell: bool = True) -> None:
    """The text that PowerShell or cmd runs. Their syntax is not that of bash; in cmd each piece that starts like a program is looked at."""
    if powershell:
        return check_powershell(text, cwd, config, depth, variables)
    for piece in re.findall(r"""(?:"[^"]*"|'[^']*'|[^;|&\n(){}"'])+""", text):
        check_windows_program(piece, cwd, config, depth, variables)


def check_windows_shell(name: str, argv: list[str], cwd: Path, config: dict, depth: int, variables: dict) -> None:
    """PowerShell and cmd run every word after -Command or /c (review 2026-12-25)."""
    start = None
    for index, token in enumerate(argv[1:], 1):
        if name.lower().startswith("cmd"):
            if re.fullmatch(r"/[ck]", token, re.I):
                start = index + 1
                break
        elif re.fullmatch(r"[-/]e(?:c|n[a-z]*)?", token, re.I):
            raise Refuse("runs an encoded PowerShell command, which the hook cannot read")
        elif re.fullmatch(r"[-/]c(?:om[a-z]*)?", token, re.I):
            start = index + 1
            break
        elif re.fullmatch(r"[-/]f(?:i[a-z]*)?", token, re.I):
            return
        elif name.lower().startswith("powershell") and not token.startswith(("-", "/")) and not re.fullmatch(r"-(?:ex|ep)[a-z]*|-v[a-z]*|-w[a-z]*|-o[a-z]*|-i[a-z]*|-ps[a-z]*|-config[a-z]*", argv[index - 1], re.I):
            start = index  # Windows PowerShell takes its first plain word as the start of a command
            break
    if start:
        check_windows_text(" ".join(argv[start:]), cwd, config, depth, variables, not name.lower().startswith("cmd"))


def find_paths(argv: list[str]) -> list[str]:
    """The starting points of find: after -H, -L, -P, -D and -O, before the first expression word (review M8)."""
    index, paths = 1, []
    while index < len(argv) and argv[index] in {"-H", "-L", "-P"} | {"-D"} or index < len(argv) and argv[index].startswith("-O"):
        index += 2 if argv[index] == "-D" else 1
    while index < len(argv) and not argv[index].startswith("-") and argv[index] not in {"!", "(", ")", ","}:
        paths.append(argv[index])
        index += 1
    return paths or ["."]


def find_deletes(argv: list[str]) -> bool:
    """find -delete, or find -exec/-execdir/-ok running rm, rmdir, unlink, shred or truncate."""
    for index, token in enumerate(argv[1:], 1):
        if token == "-delete":
            return True
        if token in {"-exec", "-execdir", "-ok", "-okdir"} and index + 1 < len(argv) and os.path.basename(argv[index + 1]) in DELETES:
            return True
    return False


def _config_aliases(path: Path) -> tuple[dict, bool]:
    """({alias: value}, includes other files) read line by line, so a config that a strict parser rejects is
    still read (second review: configparser skipped a whole file with one odd line)."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}, False
    section, found, includes = None, {}, False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        header = re.match(r'^\[\s*([A-Za-z0-9.-]+)(?:\s+"[^"]*")?\s*\]\s*(.*)$', line)
        if header:
            section, line = header.group(1).lower(), header.group(2).strip()
            includes = includes or section in ("include", "includeif")
            if not line:
                continue
        if section == "alias" and "=" in line:
            key, value = line.split("=", 1)
            found[key.strip().lower()] = value.strip().strip('"')
    return found, includes


def git_alias(sub: str, directories: list[str], cwd: Path) -> str | None:
    """The alias definition git would use for `sub`, from the repository's and the user's git configuration."""
    files = [Path.home() / ".gitconfig", Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "git" / "config"]
    base = (cwd / Path(directories[0]).expanduser()).resolve() if directories else cwd
    found = repository(base)
    if found:
        files.insert(0, found[0] / "config")
    for file in files:
        aliases, includes = _config_aliases(file)
        if sub.lower() in aliases:
            return aliases[sub.lower()]
        if includes:
            raise Refuse(f"runs `git {sub}`, which may be an alias from a configuration file that includes others; the hook cannot check it")
    return None


def _long_option(token: str, name: str) -> bool:
    """argparse accepts any unambiguous prefix of a long option (--app for --apply)."""
    head = token.split("=", 1)[0]
    return len(head) >= 3 and name.startswith(head)


def agf_removal(argv: list[str], cwd: Path, config: dict, variables: dict | None) -> None:
    """agf install remove/uninstall --apply (until 2026-12-25 agf project ...) deletes managed files in the target: a delete
    grant, or the user runs it (round 4)."""
    at = agf_at(argv)
    family = next((word for word in argv[at + 1:] if word in ("project", "install")), None) if at is not None else None
    if not config["delete_protected_paths"] or not family:
        return
    rest = argv[argv.index(family, at + 1) + 1:]
    operation = next((token for token in rest if not token.startswith("-")), None)
    if operation not in ("remove", "uninstall") or not any(_long_option(token, "--apply") for token in rest):
        return
    targets = [token.split("=", 1)[1] if "=" in token else (rest[index + 1] if index + 1 < len(rest) else "")
               for index, token in enumerate(rest) if any(_long_option(token, name) for name in AGF_PLACE)]
    named = expand(targets[-1], variables, cwd) if targets else str(cwd)
    if named == "":  # --target= or --target "": argparse hands agf an empty path, which resolves to the cwd (Codex review 2026-12-19)
        named = str(cwd)
    if named is None:
        raise Refuse(f"runs agf install {operation} --apply in a project whose shell variables the hook cannot tell; write the path out, or the user runs it")
    root = inside(named, cwd, config["delete_protected_paths"])
    if root and not granted(root, "delete", " ".join(argv)):
        raise Refuse(f"runs agf install {operation} --apply, which deletes managed files in the target project {root}; the user runs it, or "
                     + GRANT_HINT.format(project=root, action="delete"))


def agf_guard_settings(argv: list[str], cwd: Path, config: dict) -> None:
    """agf install guard --remove takes this guard out of the settings: only the user does that. Putting it in changes the settings of
    the AI tools, so a protected settings file needs the user's grant, as with Edit (2026-12-26)."""
    at = agf_at(argv)
    rest = argv[at + 1:] if at is not None else []
    if "install" not in rest and "integration" not in rest:
        return
    rest = rest[next(index for index, word in enumerate(rest) if word in ("install", "integration")) + 1:]
    if "guard" in rest:
        if any(_long_option(word, "--remove") for word in rest):
            raise Refuse(f"runs agf install guard --remove, which takes the guard out of the settings of the AI tools{NEVER}")
        writes = any(_long_option(word, "--apply") for word in rest)
    else:
        writes = any(_long_option(word, "--guard") and len(word) > 3 for word in rest)
    if not writes:
        return
    for name in (".claude/settings.json", *GUARD_HOME[:3], ".config/opencode/plugin/agf-guard.js"):
        target = Path.home() / name
        project = target.parent.parent
        if protected(str(target), cwd, config) and not granted(project, "settings", " ".join(argv)):
            raise Refuse(f"runs agf install guard, which changes the protected settings file {target}; {GRANT_HINT.format(project=project, action='settings')}")


def check_simple(name: str, argv: list[str], cwd: Path, config: dict, variables: dict | None = None, alias_depth: int = 0) -> None:
    arguments = [a for a in argv[1:] if not a.startswith("-")]
    if name in RUNNERS and any(os.path.basename(token.split()[0]) in ELEVATE for token in argv[1:] if token.split()):
        elevate()
    if name == "ssh" and any(re.match(r"root@", token) for token in argv[1:]) or (name == "ssh" and "root" in option_values(argv, {"-l"})):
        elevate()
    if agf_at(argv) is not None and ({"safe-delete", "safe-git", "safe-remote"} & set(argv[1:])
                                     or any(first == "safe" and second in ("delete", "git", "push") for first, second in zip(argv, argv[1:]))):
        module = _grants()
        if module is None or module.locked(SESSION) or (SESSION is None and module.any_locked()):
            raise Refuse("runs agf safe delete, git or push, but this session may not use grants (three sudo attempts) "
                         "or the grant check is unavailable")
    never_granted(name, argv, variables)
    agf_standard(argv, cwd)
    check_strict(name, argv, cwd, variables)
    agf_removal(argv, cwd, config, variables)
    agf_guard_settings(argv, cwd, config)

    def where(word: str) -> str | None:
        return expand(word, variables, cwd)
    if name == "git":
        sub, args, directories = git_parts(argv)
        before = argv[1:len(argv) - len(args) - (1 if sub else 0)]
        risky = ("alias.", "include.", "includeif.")
        if any(item.startswith("--config-env") or (item == "-c" and index + 1 < len(before) and before[index + 1].lower().startswith(risky))
               or item.lower().startswith(tuple("-c" + key for key in risky)) for index, item in enumerate(before)):
            raise Refuse("defines a git alias or configuration on the command line; the hook cannot check what it runs")
        if variables and any(key.startswith("GIT_CONFIG") for key in variables):
            raise Refuse("sets git configuration through GIT_CONFIG_* variables; the hook cannot check what git then runs")
        if any("hookspath" in item.lower() for item in before) or (sub == "config" and any("hookspath" in item.lower() for item in args)
                                                                   and not any(item in ("--get", "--get-all", "--list", "-l") for item in args)):
            raise Refuse(f"points git at other hooks with core.hooksPath{NEVER}")
        if "--no-verify" in args or (sub == "commit" and "n" in short_flags(args)):
            raise Refuse(f"skips the git hooks with --no-verify{NEVER}")
        if variables and HOOK_SKIPPERS & set(variables):
            raise Refuse(f"turns git hooks off with {', '.join(sorted(HOOK_SKIPPERS & set(variables)))}{NEVER}")
        if sub in ("commit", "merge", "tag", "revert", "cherry-pick") and any(SKIP_CI.search(text) for text in option_values(args, {"-m", "--message"})):
            raise Refuse(f"writes a commit message that tells CI to skip the checks{NEVER}")
        if sub == "push" and any("ci.skip" in value or "ci-skip" in value for value in option_values(args, {"-o", "--push-option"})):
            raise Refuse(f"pushes with an option that tells CI to skip the checks{NEVER}")
        for key in ("GIT_WORK_TREE", "GIT_DIR"):
            if variables and key in variables:
                if variables[key] is None:
                    raise Refuse(f"points git elsewhere with {key}, whose value the hook cannot tell")
                directories = directories + [variables[key]]
        if sub == "config" and any(item in ("--global", "--system", "-f") or item.startswith("--file") for item in args) \
                and not any(item in ("--get", "--get-all", "--get-regexp", "--list", "-l", "--show-origin") for item in args):
            raise Refuse("changes the global git configuration; that is the user's global environment")
        if sub == "submodule" and "foreach" in args:
            raise Refuse("runs a command in every submodule; the hook cannot check it")
        if sub == "rebase" and any(item in ("-x", "--exec") or item.startswith("--exec=") or (re.fullmatch(r"-[A-Za-z]+", item) and "x" in item)
                                   for item in args):
            raise Refuse("runs git rebase --exec, which runs commands the hook cannot check")
        if sub and sub not in GIT_BUILTINS:
            alias = git_alias(sub, directories, cwd)
            if alias is not None:
                if alias.startswith("!"):
                    raise Refuse(f"runs the git alias {sub}, which runs a shell command the hook cannot check")
                if alias_depth >= 4:
                    raise Refuse("nests git aliases too deeply")
                check_simple(name, [argv[0], *before, *shlex.split(alias), *args], cwd, config, variables, alias_depth + 1)
                return
        for directory in directories or ["."]:
            named = where(directory)
            if named is None and sub and discards(sub, args) and config["delete_protected_paths"]:
                raise Refuse(f"runs git {sub}, which throws away work, in a directory whose shell variables the hook "
                             f"cannot tell ({directory}); write the path out, or the user runs it")
            directory = directory if named is None else named
            base = (cwd / Path(directory).expanduser()).resolve()
            found = repository(base) if sub else None
            pushing = sub in ("push", "send-pack", "http-push") or (sub == "subtree" and "push" in args) or (sub == "lfs" and args[:1] == ["push"])
            if pushing and config["block_push"]:
                # Every change to GitHub goes through agf safe push, which scans for secrets and backs up the remote
                # first (2026-12-06); a plain git push is never let through, grant or not.
                project = project_of(found) if found else base
                raise Refuse(f"runs git push directly; with the user's push grant use `agf safe push --repo {project} --apply -- git push ...`, "
                             f"which scans for secrets and backs up the remote first; without one, {GRANT_HINT.format(project=project, action='push')}")
            shared = bool(found) and any(found[0] == p or p in found[0].parents for p in config["protected_paths"])
            if sub and (root := protected(directory, cwd, config)):
                if sub == "worktree" and config["worktree_roots"]:
                    check_worktree(args, base, config)
                elif git_writes(sub, args) and not (ff_merge(sub, args) and found and found[1] in config["protected_branches"]):
                    raise Refuse(f"runs git {sub} in the protected repository {root}")
            elif sub == "worktree" and shared:
                check_worktree(args, base, config)  # from one of its worktrees: the same rules (Phase 4 review, H1)
            if shared or (found and inside(str(project_of(found)), cwd, config["main_protected_paths"])):
                check_branches(sub, args, found[1], config, project_of(found), " ".join(argv), only_ff_merge=shared)
            if sub and discards(sub, args) and (root := inside(directory, cwd, config["delete_protected_paths"])):
                raise Refuse(f"runs git {sub}, which deletes or throws away work, in the target project {root}; the user runs that, "
                             f"or with a git grant from the user use `agf safe git --repo {root} --apply -- {sub} ...`, which backs up first")
    if name in PULL_REQUESTS and config["block_pull_requests"]:
        tokens, reads = remote_command(argv)
        if tuple(tokens[:2]) in PULL_REQUESTS[name] and not reads:
            how = (f"with the user's push grant use `agf safe push --repo <project> --apply -- gh {' '.join(tokens[:2])} ...`, "
                   "which backs up the remote first" if name == "gh" else "glab is not supported by agf safe push")
            raise Refuse(f"runs {name} {' '.join(tokens[:2])} directly; {how}; otherwise pull requests and releases are left to the user")
        if not reads:
            raise Refuse(f"runs {name} {' '.join(tokens[:2])}, which is not known to only read; changes on the remote (and commands that "
                         "print the login) are left to the user")
    if config["block_pkill"]:
        if name == "killall" or (name == "pkill" and ("f" in short_flags(argv) or "--full" in argv)):
            raise Refuse(f"runs {name} with a pattern, which can also match the shell running it; stop processes by PID")
    if config["delete_protected_paths"]:
        removals = arguments if name in DELETES else []
        if name == "find" and find_deletes(argv):
            removals += find_paths(argv)
        for candidate in removals:
            named = where(candidate)
            if named is None:
                raise Refuse(f"runs {name}, which deletes, on a path whose shell variables the hook cannot tell "
                             f"({candidate}); write the path out, or the user runs it")
            if (root := inside(named, cwd, config["delete_protected_paths"], entry=True)):
                raise Refuse(f"runs {name}, which deletes, in the target project {root}; deletion there is left to the user, "
                             "or with a delete grant from the user use `agf safe delete PATH --apply`, which backs up first")
    candidates: list[str] = []
    if name in WRITES_ALL_ARGUMENTS:
        leading = (name in LEADING_MODE and len(arguments) > 1 and LEADING_MODE[name].fullmatch(arguments[0])
                   and all(MODE_OPTIONS.fullmatch(a) for a in argv[1:] if a.startswith("-")))
        candidates += arguments[1:] if leading else arguments
    if name in WRITES_LAST_ARGUMENT:
        candidates += option_values(argv, {"-t", "--target-directory"}) + arguments[-1:]
    if name in WRITES_LAST_ARGUMENT or name == "mv":  # into a folder: the file keeps its name there
        for folder in option_values(argv, {"-t", "--target-directory"}) or arguments[-1:]:
            for item in arguments:
                refuse_switch(f"{where(folder) or folder}/{os.path.basename(item.rstrip('/'))}", cwd, f"runs {name} on")
    if name == "sed" and ("i" in short_flags(argv) or any(a.startswith("--in-place") for a in argv)):
        candidates += arguments[1:]
    if name == "perl" and "i" in short_flags(argv):
        candidates += arguments
    if name == "dd":
        candidates += [a[3:] for a in argv[1:] if a.startswith("of=")]
    if name == "find" and any(a in {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint"} for a in argv[1:]):
        candidates += find_paths(argv)
    if name == "tar" and ("x" in short_flags(argv) or "--extract" in argv or (len(argv) > 1 and "x" in argv[1] and not argv[1].startswith("-"))):
        candidates += option_values(argv, {"-C", "--directory"}) or ["."]
    if name == "curl":
        candidates += option_values(argv, {"-o", "--output"})
        if "O" in short_flags(argv) or "--remote-name" in argv:
            candidates.append(".")
    if name == "wget":
        candidates += option_values(argv, {"-O", "--output-document", "-P", "--directory-prefix"}) or ["."]
    if name == "unzip":
        candidates += option_values(argv, {"-d"}) or ["."]
    for candidate in candidates:
        named = where(candidate)
        if (root := protected(candidate if named is None else named, cwd, config)):
            raise Refuse(f"runs {name} on the protected path {root}")
        if name not in ("mkdir", "touch"):  # neither changes a file that is there
            refuse_switch(candidate if named is None else named, cwd, f"runs {name} on", name in DELETES or name in ("mv", "find"))


def _word_list(name: str) -> list[str]:
    return [word.lower() for word in re.findall(r"[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])", name)]


def _words(name: str) -> set[str]:
    return set(_word_list(name))


def check_mcp_remote(tool: str, config: dict) -> None:
    """An MCP tool that pushes or changes GitHub, judged by its name: every tool of a code host that does not read, and
    the usual names for push, pull requests, releases and deleting a repository on any other server."""
    parts = tool.split("__")
    server, words = _words("__".join(parts[1:-1])), _word_list(parts[-1])
    name = "_".join(words)
    if config["block_push"] and (MCP_PUSH.search(name) or (name == "push" and "git" in server)):
        raise Refuse(f"pushes with the MCP tool {tool}; with the user's push grant use `agf safe push --repo <project> --apply -- git push ...`, "
                     "which scans for secrets and backs up the remote first")
    if not config["block_pull_requests"]:
        return
    own = [word for word in words if word not in CODE_HOSTS]
    host = bool(server & CODE_HOSTS) or len(own) < len(words)
    reads = bool(own) and (own[0] in MCP_READS or (own[-1] in MCP_READS and own[0] not in MCP_CHANGES))
    if MCP_REMOTE.search(name) or (host and not reads):
        raise Refuse(f"changes the remote with the MCP tool {tool}, or is not known to only read it; that is left to the user")


def _mcp_fields(value, depth: int = 0):
    """(key, value) pairs of an MCP tool input, including nested objects and lists of objects."""
    if depth > MCP_MAX_DEPTH:
        raise Refuse(f"nests MCP arguments deeper than {MCP_MAX_DEPTH} levels, which the hook does not check")
    if isinstance(value, dict):
        for key, item in value.items():
            yield str(key).lower(), item, value
            yield from _mcp_fields(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            yield from _mcp_fields(item, depth + 1)


def check_mcp(tool: str, data: dict, cwd: Path, config: dict) -> None:
    """An MCP tool (named mcp__<server>__<tool>) can run commands or write files that the
    Bash/Edit/Write checks never see, e.g. a remote `run` tool (S17). Arguments whose names
    say they hold a command are checked like a Bash command, at any depth and with a sibling
    args/argv list joined in; path arguments are checked like a file write when a word of the
    tool's own name says it changes something. The server may run on another machine, so a
    relative path is only judged against an absolute working directory given in the same
    call, never against this session's directory. Anything else passes: the hook cannot know
    what an unfamiliar tool does (S18 review)."""
    words = _words(tool.rsplit("__", 1)[-1])
    writes = bool(words & MCP_WRITES) or any(MCP_COMPOUND.fullmatch(word) for word in words)
    unknown = Path("/agf-guard-unknown-mcp-cwd")  # nothing is protected under it
    for key, value, holder in _mcp_fields(data):
        workdir = next((v for k, v in holder.items() if str(k).lower() in MCP_WORKDIR_KEYS and isinstance(v, str) and v), None)
        base = Path(workdir).expanduser() if workdir and Path(workdir).expanduser().is_absolute() else unknown
        if key in MCP_COMMAND_KEYS:
            commands = value if isinstance(value, list) and all(isinstance(item, str) for item in value) and key == "commands" else [value]
            for command in commands:
                if isinstance(command, list) and all(isinstance(item, str) for item in command):
                    command = shlex.join(command)  # argv form
                if not isinstance(command, str):
                    continue
                extra = next((v for k, v in holder.items() if str(k).lower() in MCP_ARGV_KEYS and isinstance(v, list)
                              and all(isinstance(item, str) for item in v)), None)
                check_bash(command + (" " + shlex.join(extra) if extra else ""), base, config)
        elif writes and key in MCP_PATH_KEYS:
            for path in ([value] if isinstance(value, str) else value if isinstance(value, list) else []):
                if not isinstance(path, str):
                    continue
                path = path[len("file://"):] if path.startswith("file://") else path
                if (root := protected(path, base, config)):
                    raise Refuse(f"uses the MCP tool {tool} on the protected path {root}")
                if base != unknown or Path(path).expanduser().is_absolute():
                    refuse_switch(path, base, f"uses the MCP tool {tool} on", bool(words & {"delete", "remove", "rm", "move", "mv"}))


# Strict projects (2026-12-27) ---------------------------------------------------------------------------------------
# `agf install --standard strict` writes into .agf/manifest.json who may see the files of a project and which sites may be reached from
# it. The rules of a project are words; this is what holds them for every AI tool alike. What a script reaches from inside itself is
# not seen here: only a sandbox of the system stops that (docs/setup.md says so).
READER = {"antigravity": "gemini"}
READER_NAMES = {"claude": "Claude", "codex": "Codex", "gemini": "Antigravity", "opencode": "OpenCode", "local": "a model on the company's own computers"}
LOCALHOST = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}
SEARCH = "search"  # the word that stands for searching the web in the list of sites
UNTOLD = ""  # a command that reaches a site which its words do not tell
CONVERSATION: list[str] = []  # folders of strict projects this conversation has read from before
ENDPOINT: list[str] = []  # the computer that the host's model runs on, when the host tells
RAW: list[str] = []  # the whole command of the call being judged
READS_BELOW = {"grep", "egrep", "rg", "ug", "ugrep", "ag", "ack", "tar", "cp", "rsync", "zip", "7z", "diff"}  # they go into the folders below
LISTS_BELOW = {"find", "fd", "fdfind", "tree"}  # and these show only names there
SITE = re.compile(r"(?:[a-z][a-z0-9+.-]*://)?(?:[^@/\s:]+@)?(\[[0-9a-f:]+\]|[^/:\s?#]+)", re.I)
ADDRESS = re.compile(r"\b(?:https?|ftp|wss?|ssh|git)://[^\s'\"<>()`\\]+", re.I)
CODE = re.compile(r"(?:python[\d.]*|node|deno|bun|ruby|perl|php|lua)(?:\.exe)?")
CODE_REACHES = re.compile(r"urlopen|urllib|requests\.|httpx|aiohttp|http\.client|socket\.|fetch\s*\(|https?\.(?:get|request)|Net::HTTP|LWP|file_get_contents\s*\(\s*['\"]http")
# What each program reaches when the words do not name it. A set of words: only with one of them does the program reach anything.
REACHES = {**dict.fromkeys(("pip", "pip3"), ({"install", "download", "search", "index", "wheel"}, "pypi.org")), "pipx": ({"install", "run", "upgrade", "upgrade-all"}, "pypi.org"),
           "uv": ({"pip", "sync", "add", "lock", "tool", "run", "python"}, "pypi.org"), "poetry": ({"install", "add", "update", "lock"}, "pypi.org"),
           **dict.fromkeys(("npm", "pnpm", "yarn"), ({"install", "i", "ci", "add", "update", "up", "outdated", "audit", "view", "info", "exec", "dlx", "create", "search"}, "registry.npmjs.org")),
           "bun": ({"install", "add", "update", "x"}, "registry.npmjs.org"), "cargo": ({"install", "fetch", "update", "search", "add"}, "crates.io"),
           "go": ({"get", "install", "mod"}, "proxy.golang.org"), "gem": ({"install", "update", "search", "fetch"}, "rubygems.org"),
           **dict.fromkeys(("docker", "podman"), ({"pull", "push", "login", "search"}, "docker.io")), "brew": ({"install", "update", "upgrade", "search"}, "formulae.brew.sh"),
           **dict.fromkeys(("npx", "bunx"), (None, "registry.npmjs.org")), "uvx": (None, "pypi.org"), "gh": (None, "github.com"), "glab": (None, "gitlab.com"),
           **dict.fromkeys(("conda", "mamba", "micromamba"), ({"install", "create", "update", "search"}, "conda.anaconda.org")), "rustup": ({"update", "install", "toolchain", "target", "component"}, "static.rust-lang.org"),
           **dict.fromkeys(("hf", "huggingface-cli"), (None, "huggingface.co")), "ollama": ({"pull", "push"}, "ollama.com"), "aws": (None, "amazonaws.com"), "az": (None, "azure.com"),
           **dict.fromkeys(("gcloud", "gsutil"), (None, "googleapis.com")), "rclone": (None, UNTOLD),
           **dict.fromkeys(("apt", "apt-get", "dnf", "yum", "zypper", "apk", "snap", "flatpak", "winget", "choco", "scoop"), ({"install", "update", "upgrade", "download", "search", "add", "refresh"}, UNTOLD))}
SEARCHERS = {"brave", "tavily", "exa", "serper", "serpapi", "duckduckgo", "ddg", "perplexity", "google", "bing", "kagi", "searxng", "firecrawl"}
DIALS = {"curl", "wget", "http", "https", "xh", "axel", "aria2c", "lynx", "w3m", "links", "ssh", "scp", "sftp", "telnet", "nc", "ncat", "ping", "dig", "nslookup", "host",
         "traceroute", "whois", "ftp", "mosh", "yt-dlp", "iwr", "irm", "invoke-webrequest", "invoke-restmethod", "start-bitstransfer"}  # programs whose words name a computer
DIAL_VALUES = {"-o", "-O", "-d", "-H", "-X", "-A", "-u", "-e", "-b", "-c", "-m", "-w", "-F", "-T", "-K", "-P", "-p", "-i", "-l", "-L", "-R", "-D", "-J", "--output", "--data", "--data-raw",
               "--data-binary", "--header", "--request", "--user-agent", "--user", "--max-time", "--connect-timeout", "--retry", "--write-out", "--form", "--config", "--output-document",
               "-outfile", "-method", "-headers", "-body", "-useragent", "-timeoutsec"}
GIT_REACHES = {"clone", "fetch", "pull", "push", "ls-remote", "submodule"}
KNOWN: dict[str, list[Path]] = {}  # "all": the strict projects of this computer, looked up once for one call
TREES: dict[Path, Path | None] = {}  # the main folder of each worktree that was looked at
PASSED: set[tuple] = set()  # what this call was already found to be allowed to read


STANDARDS: dict[Path, dict | None] = {}  # what this call has looked up already


def standard_of(folder: Path) -> dict | None:
    if folder not in STANDARDS:
        STANDARDS[folder] = _standard(folder)
    return STANDARDS[folder]


def _standard(folder: Path) -> dict | None:
    """What the manifest in this folder says, when the project is strict. One that is there and cannot be read is an error: main() refuses
    the call. A word that can be no path (`*.o` on Windows, a text of 300 letters) has no manifest."""
    file = folder / ".agf" / "manifest.json"
    try:
        text = file.read_text(encoding="utf-8", errors="replace")
    except PermissionError:
        try:
            there = os.path.isfile(file)
        except OSError:
            there = False
        if there:
            raise
        return None
    except (OSError, ValueError):
        return None
    if '"standard"' not in text or '"strict"' not in text:  # a damaged one that does not say strict stops nobody
        return None
    standard = json.loads(text).get("standard")
    return standard if isinstance(standard, dict) and standard.get("name") == "strict" else None


def main_tree(folder: Path) -> Path | None:
    """The main folder of the repository when `folder` is a worktree of it: Git copies no .agf into a worktree, but it is the same project."""
    if folder not in TREES:
        try:
            found = repository(folder) if (folder / ".git").is_file() else None
            main = project_of(found) if found else None
        except (OSError, ValueError):
            main = None
        TREES[folder] = main if main != folder else None
    return TREES[folder]


def strict_at(target: Path) -> list[tuple[Path, dict]]:
    """The strict projects that hold this place; one around a looser one still counts, and so does the project of a worktree."""
    found = []
    for folder in (target, *target.parents):
        standard = standard_of(folder)
        if not standard and (main := main_tree(folder)):
            standard = next((item for item in map(standard_of, (main, *main.parents)) if item), None)
        if standard:
            found.append((folder, standard))
    return found


def known() -> list[Path]:
    """The strict projects that agf install wrote down on this computer (agf/standards.py). Looking through the folders instead took
    eight seconds in a large one, and the guard then refused the call (review 2026-12-27)."""
    if "all" not in KNOWN:
        given = Path(os.environ.get("XDG_STATE_HOME") or "")
        try:
            listed = json.loads(((given if given.is_absolute() else Path.home() / ".local" / "state") / "agf" / "strict.json").read_text(encoding="utf-8"))
        except (OSError, ValueError, RuntimeError):
            listed = []
        KNOWN["all"] = [Path(item) for item in listed if isinstance(item, str)] if isinstance(listed, list) else []
    return KNOWN["all"]


def strict_below(folder: Path) -> list[tuple[Path, dict]]:
    return [(root, standard) for root in known() if folder in root.parents and (standard := standard_of(root))]


def strict_matching(word: str, cwd: Path, below: bool) -> list[tuple[Path, dict]]:
    """The strict projects that a pattern such as ../*/src/a.c reaches into."""
    if not known() or len(word) > 1024 or not re.search(r"[*?\[]", word):
        return []
    parts = Path(os.path.normpath(os.path.join(cwd, os.path.expanduser(word)))).parts
    deep = "**" in parts
    parts = parts[:parts.index("**")] if deep else parts
    return [(root, standard) for root in known() if (deep or below or len(parts) >= len(root.parts)) and all(fnmatch.fnmatch(own, part) for part, own in zip(parts, root.parts))
            and (standard := standard_of(root))]


def place_of(word: str, cwd: Path) -> Path | None:
    """The place that a word names, or None when it can be none: `~nobody/x`, a null byte, a text of many lines."""
    if not word or len(word) > 1024 or "\n" in word:
        return None
    try:
        return resolved(word, cwd)
    except (OSError, ValueError, RuntimeError):
        return None


def may_read(standard: dict, host: str) -> bool:
    readers, own = standard.get("readers") or [], [str(name).lower() for name in standard.get("model_hosts") or []]
    place = ENDPOINT[0] if ENDPOINT else ""
    if place:  # the tool talks to another computer than its maker's: then its name says nothing about who reads
        return "local" in readers and place in own
    return READER.get(host, host) in readers


def told_by_host(host: str, event: dict) -> str:
    """The computer that this tool's model runs on, when it is not the maker's own."""
    address = os.environ.get("ANTHROPIC_BASE_URL") if host == "claude" else event.get("model_address") if host == "opencode" else None
    found = SITE.match(address) if isinstance(address, str) and address else None
    name = found[1].lower().strip("[]") if found else ""
    return "" if host == "claude" and (name == "anthropic.com" or name.endswith(".anthropic.com")) else name


def readers_of(standard: dict) -> str:
    return " and ".join(READER_NAMES.get(name, str(name)) for name in standard.get("readers") or []) or "nobody"


def shows(found: list[tuple[Path, dict]], names: bool = False) -> None:
    """This call shows the AI something of these strict projects: refused when one does not let it, and remembered for the web. Of names
    alone nothing is remembered: a list of all projects would otherwise end every search of that conversation."""
    for root, standard in found:
        if not may_read(standard, HOST):
            own = f", and this model runs on {ENDPOINT[0]}" if ENDPOINT else ""
            raise Refuse(f"shows files of {root} to {READER_NAMES.get(READER.get(HOST, HOST), HOST)}. That project is strict: only {readers_of(standard)} may see them{own}. "
                         "Do not read them another way; only the user changes this, with agf install --standard")
        if not names and str(root) not in CONVERSATION:
            CONVERSATION.append(str(root))


def reads_from(target: Path | None, below: bool = False, names: bool = False) -> None:
    if target is not None and (given := (str(target), below, names)) not in PASSED:
        shows(strict_at(target))
        if below:
            shows(strict_below(target), names)
        PASSED.add(given)


def reads_word(word: str, cwd: Path, below: bool = False, names: bool = False) -> None:
    if (given := (word, str(cwd), below, names)) not in PASSED:
        shows(strict_matching(word, cwd, below), names)
        reads_from(place_of(word, cwd), below, names)
        PASSED.add(given)


def reaches(site: str, how: str) -> None:
    """This call reaches `site`; refused when a strict project that this conversation has read from does not allow it."""
    site = site.lower().strip("[]").rstrip(".")
    if site in LOCALHOST:
        return
    for place in CONVERSATION:
        standard = standard_of(Path(place))
        web = (standard or {}).get("web") or {}
        mode, sites = web.get("mode", "none"), [str(name).lower() for name in web.get("sites") or []]
        listed = any(site == name or site.endswith("." + name) for name in sites)
        if standard is None or mode == "all" or site in [str(name).lower() for name in standard.get("model_hosts") or []]:
            continue
        if mode == "except" and site != UNTOLD and not listed or mode == "only" and listed:
            continue
        what = "the web search" if site == SEARCH else f"the site {site}" if site else "a site that its words do not tell"
        rule = {"none": "nothing on the web", "only": f"only {', '.join(sites) or 'no site'}", "except": f"every site but {', '.join(sites)}"}.get(mode, "nothing on the web")
        raise Refuse(f"{how} {what}. This conversation has read from {place}, a strict project that allows {rule}. "
                     "Do not reach it another way; the user can change this with agf install --standard, or start a new conversation for other work")


def site_of(word: str) -> str:
    found = SITE.match(word)
    return found[1] if found else UNTOLD


def git_remote(directory: Path, args: list[str]) -> list[str]:
    """The computers that git fetch, pull or push reach: named in the words, or the addresses of the remotes."""
    named = [word for word in args if not word.startswith("-") and (ADDRESS.match(word) or re.match(r"[^/\s]+@[^/\s:]+:", word))]
    if named:
        return [site_of(word) for word in named]
    found = repository(directory)
    try:
        text = (Path(found[0]) / "config").read_text(encoding="utf-8", errors="replace") if found else ""
    except OSError:
        text = ""
    addresses = re.findall(r"^\s*url\s*=\s*(\S+)", text, re.M)
    return [site_of(address) for address in addresses if not address.startswith(("/", ".", "~"))] if addresses else [UNTOLD]


def check_strict(name: str, argv: list[str], cwd: Path, variables: dict | None) -> None:
    """One simple command: the files that it names or works beside, and then the sites that it reaches."""
    names = name in LISTS_BELOW and not any(word.startswith(("-exec", "-ok", "-x", "--exec")) for word in argv) or name == "ls"
    below = name in READS_BELOW or name in LISTS_BELOW or name == "ls" and "R" in short_flags(argv)
    reads_from(cwd, below and not any(not word.startswith("-") for word in argv[2:] or argv[1:]), names)
    for word in argv[1:]:
        word = word.split("=", 1)[1] if word.startswith("--") and "=" in word else word.split("=@", 1)[1] if "=@" in word else word.removeprefix("@")  # curl -d @file
        word = expand(word, variables, cwd) or ""
        if word and not word.startswith("-") and not ADDRESS.match(word):
            reads_word(word, cwd, below, names)
    if CONVERSATION:
        check_sites(name, argv, cwd, variables)


def check_sites(name: str, argv: list[str], cwd: Path, variables: dict | None) -> None:
    low = os.path.basename(name).lower().removesuffix(".exe")
    plain = [word for index, word in enumerate(argv[1:], 1) if not word.startswith("-") and argv[index - 1] not in DIAL_VALUES and argv[index - 1].lower() not in DIAL_VALUES]
    if CODE.fullmatch(low) and "-m" in argv[1:-1]:  # python3 -m pip install x
        at = argv.index("-m") + 1
        if argv[at] in REACHES or argv[at] in DIALS:
            return check_sites(argv[at], argv[at:], cwd, variables)
    if low in RUNNERS or low == "xargs":  # find . -exec curl ... ;
        for index, word in enumerate(argv[1:], 1):
            if (inner := os.path.basename(word).lower().removesuffix(".exe")) in DIALS or inner in REACHES or inner in ("git", "rsync"):
                return check_sites(inner, [item for item in argv[index:] if item not in (";", "+", "{}")], cwd, variables)
    if low in DIALS:
        if low == "scp":
            plain = [word for word in plain if ":" in word]
        for site in [site_of(expand(word, variables, cwd) or "") for word in (plain if low not in ("ssh", "telnet", "nc", "ncat", "mosh", "ftp", "sftp") else plain[:1])] or ([UNTOLD] if low != "scp" else []):
            reaches(site, f"uses {name} to reach")
    elif low == "rsync":
        for word in plain:
            if re.match(r"(?:[^/\s:]+@)?[^/\s:]+:|rsync://", word):
                reaches(site_of(word), "uses rsync to reach")
    elif low == "git":
        sub, args, directories = git_parts(argv)
        if sub in GIT_REACHES or sub == "remote" and {"update", "show", "prune"} & set(args):
            local = sub == "clone" and any(not word.startswith("-") and not ADDRESS.match(word) and not re.match(r"[^/\s]+@", word) and (at := place_of(word, cwd)) and at.exists() for word in args)
            for site in [] if local else git_remote(place_of(directories[-1], cwd) or cwd if directories else cwd, args):
                reaches(site, f"uses git {sub} to reach")
    elif low in REACHES:
        needs, site = REACHES[low]
        if needs is None or needs & set(plain) or low == "yarn" and not plain:  # yarn alone installs
            for place in [site_of(word) for word in argv[1:] if ADDRESS.match(word)] or [site]:
                reaches(place, f"uses {name} to reach")
    elif CODE.fullmatch(low) and RAW and CODE_REACHES.search(RAW[0]):
        for site in [site_of(address) for address in ADDRESS.findall(RAW[0])] or [UNTOLD]:
            reaches(site, "runs code that reaches")


def check_strict_tool(tool: str, data: dict, cwd: Path) -> None:
    """Tools other than the shell: reading, searching in files, fetching a page, searching the web, MCP."""
    low, said = tool.rsplit("__", 1)[-1].lower(), _words(tool)
    names = low in ("glob", "find_by_name", "list_dir") or bool(said & {"tree", "list"})
    below = names or low in ("grep", "grep_search", "codebase_search") or tool.startswith("mcp__") and bool(said & {"search", "find", "grep", "glob"})
    pathless = not any(key in data for key in ("path", "Path", "SearchPath", "SearchDirectory", "file_path"))
    reads_from(cwd, below and pathless and not tool.startswith("mcp__"), names)
    if re.search(r"web[_-]?search|search[_-]?(?:the_)?web", low) or tool.startswith("mcp__") and "search" in said and said & (SEARCHERS | {"web"}):
        reaches(SEARCH, "uses")
    for key, value, holder in _mcp_fields(data):
        for word in [value] if isinstance(value, str) else [item for item in value if isinstance(item, str)] if isinstance(value, list) else []:
            if key in MCP_PATH_KEYS or key in ("filepath", "notebook_path", "absolutepath", "searchpath", "searchdirectory", "directorypath"):
                reads_word(word.removeprefix("file://"), cwd, below, names)
            if key == "pattern" and low == "glob":
                base = place_of(holder["path"], cwd) if isinstance(holder.get("path"), str) else cwd
                shows(strict_matching(word, base or cwd, False), True)
            if key in ("url", "uri", "urls", "href", "address") and (ADDRESS.match(word) or "://" not in word and re.match(r"[\w-]+(?:\.[\w-]+)+(?:[:/?#]|$)", word)):
                reaches(site_of(word), f"uses {tool} to reach")


def conversation_file() -> Path | None:
    import hashlib
    return Path.home() / ".cache" / "agf" / "strict" / f"{hashlib.sha256(f'{HOST}:{SESSION}'.encode()).hexdigest()[:32]}.json" if SESSION else None


def conversation(write: bool = False) -> None:
    """A conversation that has read a strict project keeps that project's web rule, wherever it works afterwards: what it read can
    leave through any later search. Kept beside AGF's other caches for 30 days."""
    try:
        file = conversation_file()
        if file is None:
            return
        if not write:
            known = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else []
            CONVERSATION[:] = [item for item in known if isinstance(item, str)] if isinstance(known, list) else []
        elif CONVERSATION:
            text = json.dumps(CONVERSATION)
            if not file.is_file() or file.read_text(encoding="utf-8") != text:
                file.parent.mkdir(parents=True, exist_ok=True)
                for old in file.parent.glob("*.json"):
                    if old.stat().st_mtime < time.time() - 30 * 86400:
                        old.unlink()
                file.write_text(text, encoding="utf-8")
    except (OSError, ValueError, RuntimeError):
        return


def refuse_loosening(path: str, cwd: Path, how: str, removal: bool = False) -> None:
    """The manifest of a strict project says who may read it: no AI writes or removes it."""
    if path.startswith("-") or not path or len(path) > 1024:
        return
    if re.search(r"[*?\[]", path):  # .agf/* and .agf/*.json
        target = Path(os.path.normpath(os.path.join(cwd, os.path.expanduser(path))))
    elif (target := place_of(path, cwd)) is None:
        return
    folder = target.parent if target.parent.name == ".agf" and fnmatch.fnmatch("manifest.json", target.name) else target if removal and target.name == ".agf" else None
    if folder is not None and standard_of(folder.parent):
        raise Refuse(f"{how} {target}, which says that this project is strict; only the user changes that, with agf install --standard")


STANDARD_OPTIONS = ("--standard", "--readers", "--web", "--site", "--model-host")
INSTALLERS = {"install.sh", "install.ps1"}


def agf_standard(argv: list[str], cwd: Path) -> None:
    """An AI may make a loose project strict. Once it is strict, only the user changes it, takes AGF out of it, or goes back to before."""
    at = next((index for index, word in enumerate(argv[:8]) if word.replace("\\", "/").rsplit("/", 1)[-1] in INSTALLERS), None)
    rest = ["install", *argv[at + 1:]] if at is not None else argv[start + 1:] if (start := agf_at(argv)) is not None else []
    changes = {"install", "project"} & set(rest) and any(_long_option(word, name) for word in rest if word.startswith("--") for name in STANDARD_OPTIONS)
    undoes = {"rollback", "uninstall"} & set(rest) and any(_long_option(word, name) for word in rest if word.startswith("--") for name in ("--apply", "--yes"))
    places = [cwd, *(place_of(word, cwd) for word in [*option_values(argv, set(AGF_PLACE)), *(word for word in rest if not word.startswith("-"))])] if changes or undoes else []
    if argv and os.path.basename(argv[0]) == "git":
        sub, args, directories = git_parts(argv)
        flags = short_flags(["clean", *args]) if sub == "clean" else ""
        if set("xX") & set(flags) and ("f" in flags or "--force" in args) and not ("n" in flags or "--dry-run" in args):  # it takes the ignored .agf away
            places = [place_of(directories[-1], cwd) if directories else cwd]
    for place in filter(None, places):
        if (found := strict_at(place)):
            raise Refuse(f"changes the standard of {found[0][0]}, a strict project; only the user does that, in their own terminal")


def refused_prompt(event: dict, host: str) -> str | None:
    """A question in a strict project that this AI may not see: stopped before anything goes out. The user reads this, so it is in both languages."""
    STANDARDS.clear()
    KNOWN.clear()
    TREES.clear()
    PASSED.clear()
    place = told_by_host(host, event)
    ENDPOINT[:] = [place] if place else []
    places = [event.get("cwd"), *(event.get("workspacePaths") if isinstance(event.get("workspacePaths"), list) else [])]
    for place in places:
        for root, standard in strict_at(Path(place).resolve()) if isinstance(place, str) and place else []:
            if not may_read(standard, host):
                who = "、".join({"local": "公司自己的模型"}.get(name, READER_NAMES.get(name, str(name))) for name in standard.get("readers") or []) or "沒有人"
                runs = (f"；現在的模型在 {ENDPOINT[0]}，不算在內", f"; the model now runs on {ENDPOINT[0]}, which is not one of them") if ENDPOINT else ("", "")
                return (f"agf guard：這句話沒有送出去。{root} 設成「嚴」，只有{who}可以看{runs[0]}。要改，自己在終端機執行 agf install --standard strict --readers 名稱。\n"
                        f"This was not sent. {root} is a strict project that only {readers_of(standard)} may see{runs[1]}. To change that, run agf install --standard strict --readers NAME yourself.")
    return None


PATCH_FILE = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.+?)\s*$|^\*\*\* Move to: (.+?)\s*$", re.M)


def normalize(event: dict, host: str) -> tuple[str, dict, list[tuple[str, str]]]:
    """(tool, input, patch operations) in Claude Code's terms, so one set of rules serves every host (Phase 6, Z7).
    Codex: Bash and apply_patch. Gemini CLI: run_shell_command, write_file, replace. OpenCode: bash, write, edit
    (sent by templates/opencode-guard-plugin.js)."""
    if host == "antigravity":
        return normalize_antigravity(event)
    tool = event.get("tool_name") or event.get("tool") or ""
    data = event.get("tool_input") or event.get("args") or {}
    data = data if isinstance(data, dict) else {}
    tool = tool if isinstance(tool, str) else ""
    patch: list[tuple[str, str]] = []
    if host == "gemini":
        if tool == "run_shell_command":
            tool, data = "Bash", {"command": data.get("command", ""), "dir": data.get("dir_path") or data.get("directory")}
        elif tool in ("write_file", "replace"):
            tool, data = "Write", {"file_path": data.get("file_path", "")}
    elif host == "opencode":
        if tool.lower() in ("bash", "shell"):
            tool, data = "Bash", {"command": data.get("command", ""), "dir": data.get("workdir")}
        elif tool in ("write", "edit", "patch", "multiedit"):
            tool, data = "Write", {"file_path": data.get("filePath") or data.get("file_path") or ""}
    if tool == "apply_patch" or (host == "codex" and any(isinstance(v, str) and "*** Begin Patch" in v for v in data.values())):
        text = "\n".join(v for v in data.values() if isinstance(v, str))
        for match in PATCH_FILE.finditer(text):
            patch.append(("Delete" if match.group(1) == "Delete" else "Write", (match.group(2) or match.group(3)).strip()))
        tool = "apply_patch"
    return tool, data, patch


ANTIGRAVITY_READS = {"read_file", "list_dir", "view_file", "grep_search", "find_by_name", "codebase_search", "read_url_content",
                     "search_web", "view_file_outline", "view_code_item"}


def normalize_antigravity(event: dict) -> tuple[str, dict, list]:
    """Antigravity (agy 1.5.25, seen 2026-12-06): {"toolCall": {"name", "args"}} with run_command {CommandLine},
    write_file {Path, Content}, edit_file {Path, Target, Replacement}. Other tools are judged like MCP tools by their
    argument names (a command, or a path when the name says it changes something)."""
    call = event.get("toolCall") if isinstance(event.get("toolCall"), dict) else {}
    name = call.get("name") if isinstance(call.get("name"), str) else ""
    args = call.get("args") if isinstance(call.get("args"), dict) else {}
    if name == "run_command":
        return "Bash", {"command": args.get("CommandLine", ""), "dir": args.get("Cwd") or args.get("cwd")}, []
    if name == "write_file":
        return "Write", {"file_path": args.get("Path", ""), "content": args.get("Content")}, []
    if name == "edit_file":
        return "Edit", {"file_path": args.get("Path", ""), "old_string": args.get("Target"), "new_string": args.get("Replacement"),
                        "replace_all": bool(args.get("AllowMultiple"))}, []
    if name in ANTIGRAVITY_READS:
        return "Read", {}, []
    return f"mcp__antigravity__{name or 'unnamed'}", args, []


def check_tool_delete(tool: str, data: dict, cwd: Path, config: dict) -> None:
    """A non-shell tool whose name says it deletes: not in a target project (the shell's rm is checked elsewhere)."""
    if not _words(tool.rsplit("__", 1)[-1]) & {"delete", "remove", "rm", "unlink", "trash"}:
        return
    for key, value, _ in _mcp_fields(data):
        if key in MCP_PATH_KEYS:
            for path in ([value] if isinstance(value, str) else value if isinstance(value, list) else []):
                if isinstance(path, str) and (root := inside(path, cwd, config["delete_protected_paths"], entry=True)):
                    raise Refuse(f"deletes {path} in the target project {root} with {tool}; deletion there is left to the user, "
                                 "or with a delete grant from the user use `agf safe delete PATH --apply`, which backs up first")


def check_patch(text: str, cwd: Path, config: dict) -> None:
    """apply_patch: no file in a protected path, and no deletion in a target project."""
    for match in PATCH_FILE.finditer(text):
        operation, path = ("Delete" if match.group(1) == "Delete" else "Write"), (match.group(2) or match.group(3)).strip()
        if (root := protected(path, cwd, config)):
            raise Refuse(f"patches the protected path {root}")
        refuse_switch(path, cwd, "patches", operation == "Delete")
        if operation == "Delete" and (root := inside(path, cwd, config["delete_protected_paths"], entry=True)):
            raise Refuse(f"deletes {path} in the target project {root} through a patch; deletion there is left to the user, "
                         "or with a delete grant from the user use `agf safe delete PATH --apply`, which backs up first")


def decide(event: dict, config: dict, host: str = "claude") -> str | None:
    global SESSION, HOST
    session = event.get("conversationId") if host == "antigravity" else event.get("session_id")
    SESSION = session if isinstance(session, str) and session else None
    HOST = host
    HEAVY.clear()
    STANDARDS.clear()
    KNOWN.clear()
    TREES.clear()
    PASSED.clear()
    place = told_by_host(host, event)
    ENDPOINT[:] = [place] if place else []
    tool, data, patch = normalize(event, host)
    cwd_value = event.get("cwd")
    cwd = Path(cwd_value) if isinstance(cwd_value, str) and cwd_value else Path(os.getcwd())
    conversation()
    RAW[:] = [str(data.get("command", ""))] if tool in ("Bash", "PowerShell") else []
    try:
        if tool not in ("Bash", "PowerShell"):
            asked = event.get("toolCall") if isinstance(event.get("toolCall"), dict) else {}
            given = asked.get("args") or event.get("tool_input") or event.get("args") or {}
            check_strict_tool(str(asked.get("name") or event.get("tool_name") or event.get("tool") or ""), given if isinstance(given, dict) else {}, cwd)
            for _, path in patch:
                reads_from(place_of(path, cwd))
        if tool == "Bash":
            if isinstance(data.get("dir"), str) and data["dir"]:
                cwd = (cwd / data["dir"]).resolve()
            check_bash(str(data.get("command", "")), cwd, config)
        elif tool == "PowerShell":  # the first shell of Claude Code on Windows; until 2026-12-26 nothing looked at it
            check_windows_text(str(data.get("command", "")), cwd, config, 0, {})
        elif tool in {"Edit", "Write", "MultiEdit", "NotebookEdit"}:
            path = data.get("file_path") or data.get("notebook_path") or ""
            target = (cwd / Path(str(path)).expanduser()).resolve() if path else None
            refuse_loosening(str(path), cwd, "changes")
            if target is not None and settings_file(target):
                check_settings_edit(tool, data, target, config)
            elif (root := protected(str(path), cwd, config)):
                raise Refuse(f"uses {tool} on the protected path {root}")
        elif tool == "apply_patch":
            check_patch("\n".join(f"*** {'Delete' if op == 'Delete' else 'Update'} File: {path}" for op, path in patch), cwd, config)
        elif isinstance(tool, str) and tool.startswith("mcp__"):
            check_mcp_remote(tool, config)
            check_mcp(tool, data, cwd, config)
            check_tool_delete(tool, data, cwd, config)
    except Refuse as refusal:
        return str(refusal)
    finally:
        conversation(write=True)
    return None


def utf8_stdio() -> None:
    """Claude Code sends and reads hook JSON as UTF-8. Without this, Windows uses the
    locale's code page (cp1252, cp950, ...): printing Chinese failed, and a command with
    Chinese text could be misread as one the hook cannot parse, which it refuses (S15)."""
    # surrogateescape keeps bytes that are not UTF-8 instead of failing on them, so such
    # an event is still read and judged; backslashreplace never fails to print.
    for stream, errors in ((sys.stdin, "surrogateescape"), (sys.stdout, "backslashreplace"), (sys.stderr, "backslashreplace")):
        try:
            stream.reconfigure(encoding="utf-8", errors=errors)
        except (AttributeError, ValueError):
            pass


def remind(host: str, event: dict) -> None:
    """Say once per call that heavy work should be watched. Only Claude Code: how other hosts read this is not verified."""
    command = event.get("tool_input", {}).get("command") if isinstance(event.get("tool_input"), dict) else None
    if host != "claude" or not HEAVY or not isinstance(command, str) or re.search(r"\bagf(?:\.(?:py|sh|ps1))?[\"']?\s+limits\s+run\b", command):
        return
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext":
        f"agf guard, a reminder and not a refusal: {HEAVY[0]}. Too much heavy work has hung computers. Before going on, look at `agf limits`; "
        "start heavy work with `agf limits run --need SIZE -- COMMAND`, one at a time. A small build can go on."}}))


PROMPTS = {"UserPromptSubmit", "PreInvocation"}  # a question on its way to the model; Antigravity calls it for each call of the model


def answer(host: str, refusal: str | None, prompt: bool = False) -> int:
    """Claude Code, Codex, Gemini CLI and OpenCode read exit code 2 and stderr. Antigravity reads a JSON decision on
    stdout ({"decision": "deny", "reason": ...}, antigravity.google/docs/hooks), so it gets that as well (2026-12-06)."""
    if refusal:
        print(refusal, file=sys.stderr)
    if host == "antigravity":
        print(json.dumps(({"terminationBehavior": "terminate", "injectSteps": [{"errorMessage": {"userMessage": refusal}}]} if refusal else {}) if prompt
                         else {"decision": "deny", "reason": refusal} if refusal else {"decision": "allow"}))
        return 0
    return 2 if refusal else 0


TIME_LIMIT = 8.0  # seconds; the settings give the hook 10, and a hook that is stopped for being late refuses nothing
LONG = 4000  # characters; what is shorter is judged in this process, where no single search takes long and a timer is enough
LATE = "agf guard refused this call: it could not be checked within {:g} seconds. Put long text into a file with the Write tool and keep the command short."


def too_late(host: str) -> None:
    status = answer(host, LATE.format(TIME_LIMIT))
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(status)


def judge_apart(host: str, raw: str) -> int:
    """Judge a long call in a second process, because only a process can be stopped in the middle of a search: a timer in this one
    waited until the search was over, 13 seconds for a line of 60 KB (review 2026-12-25)."""
    import subprocess
    try:
        done = subprocess.run([sys.executable, "-B", os.path.abspath(__file__), "--apart", *sys.argv[1:]], input=raw.encode("utf-8", "surrogateescape"),
                              capture_output=True, timeout=TIME_LIMIT)
    except subprocess.TimeoutExpired:
        return answer(host, LATE.format(TIME_LIMIT))
    except OSError as error:
        return answer(host, f"agf guard could not check this long call ({type(error).__name__}); refusing it")
    if done.returncode not in (0, 2):
        return answer(host, f"agf guard could not check this long call (exit code {done.returncode}); refusing it")
    for stream, told in ((sys.stdout, done.stdout), (sys.stderr, done.stderr)):
        stream.write(told.decode("utf-8", "replace"))
    return done.returncode


def main() -> int:
    global COUNTING
    COUNTING = True
    utf8_stdio()
    arguments = sys.argv[1:]
    apart = arguments[:1] == ["--apart"]
    arguments = arguments[1:] if apart else arguments
    host = "claude"
    if arguments[:1] == ["--host"] and len(arguments) > 1:
        host, arguments = arguments[1], arguments[2:]
    try:
        raw = sys.stdin.read()
        event = json.loads(raw)
    except ValueError:  # every host sends JSON; anything else means the check did not happen
        return answer(host, "agf guard could not read this call (not JSON); refusing it")
    except Exception as error:  # e.g. RecursionError: exit code 1 would let the call through
        return answer(host, f"agf guard could not read this call ({type(error).__name__}); refusing it")
    if not isinstance(event, dict):
        return answer(host, "agf guard could not read this call (not an object); refusing it")
    if (event.get("hook_event_name") or event.get("hookEventName")) in PROMPTS:
        try:
            return answer(host, refused_prompt(event, host), prompt=True)
        except Exception as error:  # only a manifest that names a standard and cannot be read
            return answer(host, f"agf guard：讀不了這個專案的 .agf/manifest.json（{type(error).__name__}），不知道誰可以看，所以沒有送出。\n"
                                f"agf guard cannot read .agf/manifest.json here, so it cannot tell who may see this project; nothing was sent.", prompt=True)
    try:
        config = load_config(arguments[0] if arguments else None)
    except (OSError, ValueError, TypeError) as error:
        return answer(host, f"agf guard: cannot read the configuration ({error}); refusing every tool call until it is fixed")
    if len(raw) > LONG and not apart:
        return judge_apart(host, raw)
    watch = threading.Timer(TIME_LIMIT, too_late, [host])
    watch.daemon = True
    if not apart:
        watch.start()
    try:
        reason = decide(event, config, host)
    except Exception as error:  # a parsing bug must not let the call through unchecked
        return answer(host, f"agf guard could not check this call ({type(error).__name__}: {error}); refusing it")
    finally:
        watch.cancel()
    if not reason:
        remind(host, event)
    return answer(host, f"agf guard refused this call: it {reason}. Ask the user if this is really needed." if reason else None)


if __name__ == "__main__":
    raise SystemExit(main())

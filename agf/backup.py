"""Act under the user's grants only after a backup (Phase 6 and the six kinds of 2026-12-06; docs/details/delivery.md).

`agf safe delete PATH... --apply` (delete grant) copies the paths into BACKUPS/<project>/<time>/files/, checks the
copies, then deletes. `agf safe git --repo R --apply -- ARGS` (git grant) stores every ref in a git bundle, the
uncommitted changes as a patch and the untracked files, then runs `git ARGS`. `agf safe push --repo R --apply --
git push ...|gh pr create ...|gh pr merge ...|gh release create ...` (push grant) refuses options that skip hooks or
CI, scans the history with gitleaks before a push (a second time without any exception the project carries; what only an
exception lets pass needs the user's settings grant), copies the remote's branches and tags into a bundle, then runs the
command. The guard backs up a settings file with save_copy() before each edit. Without --apply the commands
only preview. `agf safe backups|restore|prune` manages the copies: kept 30 days, and prune asks first when they pass
5 GB. A restore never overwrites a path that exists again.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

from . import grants
from .common import AgfError

GRANT_DIR = grants.GRANT_DIR
OWNER_UID = 0
BACKUPS = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "agf" / "backups"
KEEP_DAYS = 30
ASK_BYTES = 5 * 1024 ** 3
PROTECTED_BRANCHES = ("main", "master")
# Subcommands that throw work away; anything else (push, fetch, config, update-ref, ...) is refused (review 2026-12-05).
DISCARDING = {"reset", "clean", "checkout", "restore", "switch", "branch", "stash", "rm"}  # no rebase: --exec runs commands (second review)


def _grant(path: Path, action: str) -> dict | None:
    return grants.active(path, action, session=os.environ.get("AGF_SESSION"), directory=GRANT_DIR, owner_uid=OWNER_UID)


def _grants(path: Path, action: str) -> list[dict]:
    return grants.matching(path, action, session=os.environ.get("AGF_SESSION"), directory=GRANT_DIR, owner_uid=OWNER_UID)


def _digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            sha.update(block)
    return sha.hexdigest()


def _digests(folder: Path) -> dict[str, str]:
    return {str(item.relative_to(folder)): _digest(item) for item in sorted(folder.rglob("*")) if item.is_file() and not item.is_symlink()}


def _names(folder: Path) -> set[str]:
    return {str(item.relative_to(folder)) for item in folder.rglob("*")}


def _copy(source: Path, target: Path) -> list[dict]:
    """Copy a file, folder or link. The source is hashed before the copy and compared with the copy, so a short
    copy or a source that changed during it stops everything (review 2026-12-05: hashing only the copy proved nothing)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_symlink():
        os.symlink(os.readlink(source), target)
        return [{"kind": "link", "to": os.readlink(source)}]
    if source.is_dir():
        before = _digests(source)
        shutil.copytree(source, target, symlinks=True)
        if _digests(target) != before:
            raise AgfError(f"The copy of {source} does not match its source; nothing was deleted.")
        return [{"kind": "file", "file": name, "sha256": digest} for name, digest in before.items()]
    before = _digest(source)
    shutil.copy2(source, target)
    if _digest(target) != before:
        raise AgfError(f"The copy of {source} does not match its source; nothing was deleted.")
    return [{"kind": "file", "sha256": before}]


def _destination(project: Path, now: float | None = None) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now or time.time()))
    destination = BACKUPS / project.name / stamp
    suffix = 1
    while destination.exists():
        suffix += 1
        destination = BACKUPS / project.name / f"{stamp}-{suffix}"
    return destination


def _still_named(project: Path, relative: list[str], most: int = 40) -> dict:
    """Where the files that stay name the ones that go: by path, by a file name no other file has, or as a Python module.
    Files that Git ignores and the insides of submodules are not searched. A deletion never fails because of this."""
    unknown = {"still_named_unknown": "The remaining files were not searched for the deleted names; search by hand."}
    try:
        listed = _git(project, "ls-files", "-z", "--cached", "--others", "--exclude-standard", check=False)
    except OSError:
        return unknown
    if listed.returncode != 0:
        return unknown
    every = [name for name in listed.stdout.decode(errors="surrogateescape").split("\0") if name]
    gone = {name for name in every if any(name == path or name.startswith(path + "/") for path in relative)}
    gone |= {path for path in relative if (project / path).is_symlink() or not (project / path).is_dir()}  # also one that Git ignores
    kept = {Path(name).name for name in every if name not in gone}
    words = gone | {path for path in relative if "/" in path}  # a folder called "build" alone would match every "build"
    for name in gone:
        path = Path(name)
        if path.name not in kept and len(path.name) > 5:
            words.add(path.name)
        if path.suffix == ".py":
            words |= {".".join(path.with_suffix("").parts)} | ({path.stem} if "_" in path.stem.strip("_") and path.name not in kept else set())
    asked = [word for word in words if "\n" not in word and len(word) > 2]
    if not asked:
        return {"still_named": [], "still_named_count": 0}
    try:
        grep = subprocess.run(["git", "-C", str(project), "grep", "--untracked", "-I", "-n", "-o", "-w", "-F", "-z", "-f", "-"],
                              input="\n".join(sorted(asked)).encode(errors="surrogateescape"), capture_output=True, timeout=10,
                              env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")})
    except subprocess.TimeoutExpired:
        return unknown
    if grep.returncode > 1:
        return unknown
    rows: dict[tuple[str, int], str] = {}
    for name, number, word in re.findall(r"([^\0]+)\0(\d+)\0([^\n]*)\n", grep.stdout.decode(errors="surrogateescape")):  # a file name may hold a line break
        if name not in gone and len(word) > len(rows.get((name, int(number)), "")):
            rows[name, int(number)] = word
    shown = [f"{name}:{number}: {word}".encode(errors="surrogateescape").decode(errors="replace") for (name, number), word in sorted(rows.items())[:most]]
    return {"still_named": shown, "still_named_count": len(rows)}


def safe_delete(paths, apply: bool = False) -> dict:
    targets = [Path(path).absolute() for path in paths]
    if not targets:
        raise AgfError("Name at least one path to delete.")
    missing = [str(path) for path in targets if not os.path.lexists(path)]
    if missing:
        raise AgfError(f"Not found: {', '.join(missing)}")
    found = [_grant(path.parent.resolve() / path.name, "delete") for path in targets]
    if not all(found) or len({grant["project"] for grant in found}) != 1:
        return {"status": "NO_GRANT", "paths": [str(path) for path in targets], "_exit_code": 5,
                "meaning": grants.meaning("Every path needs an active delete grant for one project; the user opens it with `sudo agf-grant add <project> delete <time>`.")}
    grant, project = found[0], Path(found[0]["project"])
    relative = [str((path.parent.resolve() / path.name).relative_to(project)) for path in targets]
    if "." in relative:
        return {"status": "REFUSED", "meaning": "The project folder itself is never deleted this way.", "_exit_code": 5}
    if not apply:
        return {"status": "PREVIEW", "project": str(project), "paths": relative, "grant": grant["id"], **_still_named(project, relative),
                "meaning": "Nothing was copied or deleted; add --apply."}
    named = _still_named(project, relative)
    destination = _destination(project)
    manifest = {"schema": 1, "command": "safe-delete", "project": str(project), "grant": grant["id"],
                "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "paths": []}
    for path, name in zip(targets, relative):
        copied = _copy(path, destination / "files" / name)
        manifest["paths"].append({"path": name, "kind": "dir" if path.is_dir() and not path.is_symlink() else copied[0]["kind"], "copied": copied})
    for path, name in zip(targets, relative):  # nothing may have been added since: only copied files are compared below
        if path.is_dir() and not path.is_symlink() and _names(path) != _names(destination / "files" / name):
            raise AgfError(f"{name} changed after it was copied; nothing was deleted. Backup: {destination}")
    for path, entry in zip(targets, manifest["paths"]):  # the source must still be what was copied
        for item in entry["copied"]:
            if item["kind"] == "file":
                source = path / item["file"] if "file" in item else path
                if not source.is_file() or _digest(source) != item["sha256"]:
                    raise AgfError(f"{entry['path']} changed after it was copied; nothing was deleted. Backup: {destination}")
    (destination / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for path in targets:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()
    grants.record_use(grant, tool="agf safe delete", command="safe-delete " + " ".join(relative), session=os.environ.get("AGF_SESSION"))
    return {"status": "DELETED", "project": str(project), "paths": relative, **named, "backup": str(destination),
            "restore": f"agf safe restore {destination} --apply"}


def _git(root: Path, *arguments: str, check: bool = True) -> subprocess.CompletedProcess:
    # GIT_DIR, GIT_WORK_TREE and GIT_CONFIG_* could point git at another repository or add aliases.
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, check=check, env=environment)


def safe_git(repo, arguments: list[str], apply: bool = False) -> dict:
    try:
        root = Path(_git(Path(repo), "rev-parse", "--show-toplevel").stdout.decode().strip()).resolve()
    except subprocess.CalledProcessError as error:
        raise AgfError(f"Not a Git work tree: {repo}") from error
    if not arguments:
        raise AgfError("Give the git arguments after --.")
    if arguments[0] not in DISCARDING or any(item in ("-C", "-c", "--exec", "-i", "--interactive", "--no-verify")
                                             or item.startswith(("--git-dir", "--work-tree", "--config-env", "--exec-path", "--exec="))
                                             for item in arguments):
        return {"status": "REFUSED", "_exit_code": 5,
                "meaning": f"safe-git runs only {', '.join(sorted(DISCARDING))} in the granted repository, with no -C, -c, --git-dir, "
                           "--work-tree or --no-verify; a push goes through agf safe push."}
    branch = _git(root, "branch", "--show-current", check=False).stdout.decode().strip()
    needed = ["git"]  # one kind covers all local git work since 2026-12-06 (it used to be delete, plus main on main)
    found = {action: _grant(root, action) for action in needed}
    if not all(found.values()):
        return {"status": "NO_GRANT", "needs": needed, "missing": [action for action, grant in found.items() if not grant], "_exit_code": 5,
                "meaning": grants.meaning("The user opens it with `sudo agf-grant add <project> git <time>`.")}
    if not apply:
        return {"status": "PREVIEW", "project": str(root), "git": arguments, "meaning": "Nothing was saved or run; add --apply."}
    destination = _destination(root)
    destination.mkdir(parents=True)
    try:
        _save_git_state(root, destination, arguments)
        untracked = _untracked(root, arguments)
    except subprocess.CalledProcessError as error:
        raise AgfError(f"Could not save the repository before running git ({error.stderr.decode(errors='replace').strip()[:300]}); "
                       "git was not run.") from error
    for name in untracked:
        _copy(root / name, destination / "untracked" / name)
    return _run_after_backup(root, destination, branch, arguments, found, untracked)


def _save_git_state(root: Path, destination: Path, arguments: list[str]) -> None:
    if _git(root, "rev-parse", "--verify", "HEAD", check=False).returncode == 0:
        _git(root, "bundle", "create", str(destination / "refs.bundle"), "--all")
        if _git(root, "bundle", "verify", str(destination / "refs.bundle"), check=False).returncode != 0:
            raise AgfError(f"The bundle in {destination} does not verify; git was not run.")
        diff = _git(root, "diff", "--binary", "HEAD", check=False)
        if diff.returncode != 0:
            raise AgfError(f"Could not save the uncommitted changes ({diff.stderr.decode(errors='replace').strip()}); git was not run.")
        (destination / "worktree.patch").write_bytes(diff.stdout)


def _untracked(root: Path, arguments: list[str]) -> list[str]:
    """Files git does not track that the command may take away; ignored ones only for `clean -x/-X` and `stash --all`."""
    letters = {"clean": "xX", "stash": "a"}.get(arguments[0], "")
    ignored = any(item.startswith("-") and not item.startswith("--") and set(letters) & set(item) for item in arguments[1:]) \
        or (arguments[0] == "stash" and "--all" in arguments)
    listings = [["ls-files", "--others", "-z", "--exclude-standard"]] + ([["ls-files", "--others", "-z", "--exclude-standard", "--ignored"]] if ignored else [])
    return sorted({name for listing in listings for name in _git(root, *listing).stdout.decode("utf-8", "replace").split("\0") if name})


def _run_after_backup(root: Path, destination: Path, branch: str, arguments: list[str], found: dict, untracked: list[str]) -> dict:
    manifest = {"schema": 1, "command": "safe-git", "project": str(root), "branch": branch, "git": arguments,
                "grants": {action: grant["id"] for action, grant in found.items()}, "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "untracked": untracked}
    (destination / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    process = _git(root, *arguments, check=False)
    for grant in found.values():
        grants.record_use(grant, tool="agf safe git", command="git " + " ".join(arguments), session=os.environ.get("AGF_SESSION"))
    return {"status": "DONE" if process.returncode == 0 else "GIT_FAILED", "project": str(root), "backup": str(destination),
            "git_exit_code": process.returncode, "stderr": process.stderr.decode("utf-8", "replace")[-2000:],
            "restore": f"git -C {root} fetch {destination / 'refs.bundle'} 'refs/*:refs/restored/*'; git apply {destination / 'worktree.patch'}",
            "_exit_code": 0 if process.returncode == 0 else 1}


def save_copy(path, label: str = "settings") -> Path:
    """Copy one file into BACKUPS/<label>/<time>/files/<its absolute path> with a manifest; the guard calls this before
    a settings file is edited (2026-12-06). Raises when the copy does not match."""
    source = Path(path).resolve()
    destination = _destination(Path(label))
    relative = Path(*source.parts[1:]) if source.is_absolute() else source
    copied = _copy(source, destination / "files" / relative)
    manifest = {"schema": 1, "command": "settings-edit", "project": str(source.parent), "file": str(source), "copied": copied,
                "created": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    (destination / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return destination


SKIP_CI = re.compile(r"\[(?:skip ci|ci skip|no ci|skip actions|actions skip)\]|\*\*\*NO_CI\*\*\*|skip-checks: *true", re.I)
GH_REMOTE = {("pr", "create"), ("pr", "merge"), ("release", "create")}


def _remote_refusal(command: list[str]) -> str | None:
    """Why safe-remote will not run this command, or None. Only git push and three gh commands, never the options that
    point elsewhere or skip hooks, CI or branch protection (no grant opens those)."""
    if command[:2] == ["git", "push"]:
        bad = [item for item in command[2:] if item in ("-C", "-c", "--no-verify", "-o", "--exec", "--receive-pack", "--repo")
               or item.startswith(("--git-dir", "--work-tree", "--config-env", "--push-option", "--exec=", "--receive-pack=", "--repo="))]
        positional = [item for item in command[2:] if not item.startswith("-")]
        if positional and ("/" in positional[0] or ":" in positional[0] or positional[0].startswith(".")):
            return f"the remote must be a configured remote name, not {positional[0]}"
        return f"{' '.join(bad)} is not allowed (it points git elsewhere or skips hooks or CI)" if bad else None
    if command[:1] == ["gh"] and tuple(command[1:3]) in GH_REMOTE:
        if any(item in ("-R", "--repo", "--admin", "--hostname") or item.startswith(("--repo=", "--hostname=")) for item in command[3:]):
            return "-R, --repo, --hostname and --admin are not allowed (the grant covers this repository, and --admin skips branch protection)"
        values = [command[index + 1] for index, item in enumerate(command[:-1]) if item in ("-t", "--title", "-b", "--body", "--subject")]
        if any(SKIP_CI.search(value) for value in values):
            return "the message tells CI to skip the checks"
        return None
    return "safe-remote runs only git push, gh pr create, gh pr merge and gh release create"


PUSH_OPTIONS = {"-f", "--force", "--force-if-includes", "--force-with-lease", "-u", "--set-upstream", "--atomic", "--progress",
                "-q", "--quiet", "-v", "--verbose", "--porcelain", "-n", "--dry-run"}


def _pushed(root: Path, command: list[str]) -> list[str] | None:
    """The commits `git push <remote> <ref>...` sends, or None when the command does not name them: no ref, --all, --tags,
    a pattern, a deletion, or anything this does not know. The caller then checks every local branch and tag."""
    options = [item for item in command[2:] if item.startswith("-")]
    refs = [item for item in command[2:] if not item.startswith("-")][1:]
    if not refs or "tag" in refs or any(item not in PUSH_OPTIONS and not item.startswith("--force-with-lease=") for item in options):
        return None
    found = []
    for ref in refs:
        source = ref.removeprefix("+").split(":", 1)[0]
        if not source or source.startswith(("^", "-")) or "*" in source:
            return None
        # A branch and a tag can share a name; take every commit the name can mean.
        commits = [_git(root, "rev-parse", "--verify", "--quiet", f"{prefix}{source}^{{commit}}", check=False).stdout.decode().strip()
                   for prefix in ("", "refs/heads/", "refs/tags/")]
        if not any(commits):
            return None
        found += [commit for commit in commits if commit and commit not in found]
    return list(dict.fromkeys(found))


def _remote_name(root: Path, command: list[str]) -> str:
    positional = [item for item in command[2:] if not item.startswith("-")] if command[0] == "git" else []
    if positional:
        return positional[0]
    if command[0] == "git":  # where git itself would send it: these two win over the upstream branch
        branch = _git(root, "branch", "--show-current", check=False).stdout.decode().strip()
        for key in (*([f"branch.{branch}.pushRemote"] if branch else []), "remote.pushDefault"):
            if (value := _git(root, "config", "--get", key, check=False).stdout.decode().strip()):
                return value
    upstream = _git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", check=False).stdout.decode().strip()
    return upstream.split("/", 1)[0] if "/" in upstream else "origin"


def _shown(url: str) -> str:
    return re.sub(r"(://)[^/@\s]+@", r"\1***@", url)  # a login inside the address is never printed or saved


def _urls(root: Path, remote: str, push: bool) -> list[str]:
    """The addresses git really uses, after pushurl and insteadOf."""
    return _git(root, "remote", "get-url", "--all", *(["--push"] if push else []), remote, check=False).stdout.decode().splitlines()


def _published(root: Path, listed: bytes) -> list[str]:
    """Commits the remote itself says it has (git ls-remote) and that are here too. The local refs/remotes can be rewritten
    by a model, so they do not count."""
    ids = [line.split()[0] for line in listed.decode("utf-8", "replace").splitlines()
           if re.match(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\trefs/(?:heads|tags)/", line)]
    if not ids:
        return []
    return _git(root, "rev-list", "--no-walk", "--ignore-missing", *dict.fromkeys(ids), check=False).stdout.decode().split()


def _scan_problem(scanned: dict) -> dict:
    """Where each finding is, never its value: only these fields are copied."""
    return {"findings": [{key: item.get(key) for key in ("rule", "path", "line", "commit")} for item in scanned.get("findings", [])],
            "not_run": [result.get("reason") or result.get("status") for result in scanned["tools"] if result.get("status") != "ran"]}


def _scan_push(root: Path, commits: list[str] | None, listed: bytes) -> tuple[dict | None, list[dict]]:
    """(why the push stops, or None; findings that only an exception of the project hides and the user's grant accepts)."""
    from . import gate
    for strict in (False, True):
        extra = {"strict": True, "published": _published(root, listed)} if strict else {}
        scanned = gate.scan(root, ["gitleaks"], history=True, commits=commits, **extra)
        if all(result.get("status") == "ran" for result in scanned["tools"]) and scanned["verdict"] in ("PASS", "INFO"):
            continue
        problem = _scan_problem(scanned)
        if not strict or problem["not_run"]:
            return {"status": "SCAN_FAILED", "_exit_code": 5, "verdict": scanned["verdict"], "summary": scanned["summary"], **problem,
                    "meaning": "gitleaks must run and find nothing before a push; nothing was pushed. Look at each finding; "
                               "the steps for a false positive are in the framework's docs/details/delivery.md."}, []
        if not _grant(root, "settings"):
            return {"status": "EXCEPTION_NEEDS_USER", "_exit_code": 5, "needs": ["settings"], "findings": problem["findings"],
                    "meaning": "These pass only because of an exception in the project (.gitleaksignore, .gitleaks.toml, a gitleaks:allow comment, or a "
                               "binary attribute), and the remote does not have them yet. A model can write such an exception, so nothing was pushed. "
                               "Show the user each finding; if they accept them, they open `sudo agf-grant add <project> settings 30m`."}, []
        return None, problem["findings"]
    return None, []


def safe_remote(repo, command: list[str], apply: bool = False) -> dict:
    """Run one command that changes the remote (GitHub) under the user's push grant, after a scan and a backup."""
    try:
        root = Path(_git(Path(repo), "rev-parse", "--show-toplevel").stdout.decode().strip()).resolve()
    except subprocess.CalledProcessError as error:
        raise AgfError(f"Not a Git work tree: {repo}") from error
    if not command:
        raise AgfError("Give the command after --, such as -- git push origin main.")
    if (reason := _remote_refusal(command)):
        return {"status": "REFUSED", "_exit_code": 5, "meaning": reason}
    remote = _remote_name(root, command)
    remotes = _git(root, "remote", check=False).stdout.decode().split()
    if remote not in remotes:
        return {"status": "REFUSED", "_exit_code": 5, "meaning": f"{remote} is not a configured remote of {root}"}
    found = _grants(root, "push")
    if not found:
        return {"status": "NO_GRANT", "needs": ["push"], "_exit_code": 5,
                "meaning": grants.meaning("The user opens it with `sudo agf-grant add <project> push <time>`.")}
    reads, writes = _urls(root, remote, False), _urls(root, remote, True)
    if len(writes) != 1 or writes != reads[:1]:
        return {"status": "REFUSED", "_exit_code": 5,
                "meaning": f"{remote} pushes to {', '.join(map(_shown, writes)) or 'nowhere'} but reads from {', '.join(map(_shown, reads)) or 'nowhere'}; "
                           "the backup would not be of what is changed. The user removes the extra address (pushurl, pushInsteadOf) first."}
    url = writes[0]
    # agf-grant before 2026-12-15 did not record the addresses; such a grant would allow any (Codex review), so it never counts.
    # Of the others, the newest one recorded for this remote and address counts; an older grant does not hide it.
    with_addresses = [item for item in found if isinstance(item.get("remotes"), dict)]
    if not with_addresses:
        return {"status": "REFUSED", "_exit_code": 5,
                "meaning": "This push grant does not say where pushes may go (it was opened with agf-grant from before 2026-12-15). "
                           "Nothing was pushed: the user has to reinstall agf-grant from the framework, then open a new push grant."}
    grant = next((item for item in with_addresses if item["remotes"].get(remote) == [_shown(url)]), None)
    if grant is None:
        opened = sorted({address for item in with_addresses for address in item["remotes"].get(remote) or ["nothing"]})
        return {"status": "REFUSED", "_exit_code": 5,
                "meaning": f"The push grant was opened for {remote} -> {', '.join(opened)}, but {remote} now pushes to "
                           f"{_shown(url)}. Nothing was pushed; the user checks the address and opens a new grant if it is right."}
    commits = _pushed(root, command) if command[0] == "git" else None
    outgoing = _git(root, "log", "--format=%B", *(commits or ["--branches", "--tags"]), "--not", f"--remotes={remote}",
                    check=False).stdout.decode("utf-8", "replace")
    if command[0] == "git" and SKIP_CI.search(outgoing):
        return {"status": "REFUSED", "_exit_code": 5, "meaning": "a commit to be pushed tells CI to skip the checks; reword it first"}
    if not apply:
        return {"status": "PREVIEW", "project": str(root), "remote": remote, "url": _shown(url), "command": command,
                "meaning": "Nothing was scanned, saved or run; check that the address is the right one, then add --apply."}
    listed = _git(root, "ls-remote", remote, check=False)
    if listed.returncode != 0:
        raise AgfError(f"Could not read {remote} before changing it ({_shown(listed.stderr.decode(errors='replace').strip())[:300]}); nothing was run.")
    accepted: list[dict] = []
    if command[0] == "git":
        stopped, accepted = _scan_push(root, commits, listed.stdout)
        if stopped:
            return stopped
    destination = _destination(root)
    destination.mkdir(parents=True)
    (destination / "remote-refs.txt").write_bytes(listed.stdout)
    if listed.stdout.strip():
        mirror = destination / "remote.git"
        _git(destination, "clone", "--mirror", "--quiet", url, str(mirror))
        _git(mirror, "bundle", "create", str(destination / "remote.bundle"), "--all")
        shutil.rmtree(mirror)
    _save_git_state(root, destination, ["push"])
    manifest = {"schema": 1, "command": "safe-remote", "project": str(root), "remote": remote, "url": _shown(url), "run": command,
                "grants": {"push": grant["id"]}, "exceptions_accepted": accepted, "created": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    (destination / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    environment = {key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "GH_REPO", "GH_HOST"))}
    # The scan and the backup take time: the address is checked again right before the push (Codex review, 2026-12-15).
    if _urls(root, remote, True) != [url] or _urls(root, remote, False)[:1] != [url]:
        return {"status": "REFUSED", "_exit_code": 5, "backup": str(destination),
                "meaning": f"The address of {remote} changed while the push was being prepared; nothing was pushed. The user checks it."}
    process = subprocess.run(command, cwd=root, capture_output=True, env=environment)
    grants.record_use(grant, tool="agf safe push", command=" ".join(command), session=os.environ.get("AGF_SESSION"))
    if accepted:
        grants.record_use(_grant(root, "settings") or {"action": "settings", "project": str(root)}, tool="agf safe push",
                          command=f"accepted {len(accepted)} scan exception(s)", session=os.environ.get("AGF_SESSION"))
    return {"status": "DONE" if process.returncode == 0 else "FAILED", "project": str(root), "remote": remote, "url": _shown(url),
            **({"exceptions_accepted": accepted} if accepted else {}), "backup": str(destination),
            "exit_code": process.returncode, "stdout": process.stdout.decode("utf-8", "replace")[-2000:],
            "stderr": process.stderr.decode("utf-8", "replace")[-2000:],
            "restore": f"the remote's branches and tags before the change are in {destination / 'remote.bundle'}; "
                       f"the user pushes them back with git push --force {remote} 'refs/heads/*:refs/heads/*' from a clone of that bundle",
            "_exit_code": 0 if process.returncode == 0 else 1}


def _size(path: Path) -> int:
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file() and not item.is_symlink())


def listing() -> dict:
    found = []
    for manifest in sorted(BACKUPS.glob("*/*/manifest.json")):
        data = json.loads(manifest.read_text(encoding="utf-8"))
        found.append({"backup": str(manifest.parent), "command": data.get("command"), "project": data.get("project"),
                      "created": data.get("created"), "bytes": _size(manifest.parent)})
    return {"status": "LISTED", "backups": found, "total_bytes": sum(item["bytes"] for item in found)}


def restore(backup_dir, apply: bool = False) -> dict:
    folder = Path(backup_dir)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    project = Path(manifest["project"])
    if manifest["command"] in ("safe-git", "safe-remote"):
        return {"status": "MANUAL", "meaning": "Git backups are restored with git itself.",
                "commands": [f"git -C {project} fetch {folder / 'refs.bundle'} 'refs/*:refs/restored/*'",
                             f"git -C {project} apply {folder / 'worktree.patch'}", f"copy back what you need from {folder / 'untracked'}"]
                            + ([f"the remote as it was: git clone {folder / 'remote.bundle'}"] if (folder / "remote.bundle").exists() else [])}
    if manifest["command"] == "settings-edit":
        source = folder / "files" / Path(*Path(manifest["file"]).parts[1:])
        return {"status": "MANUAL", "meaning": "A settings file is restored by copying it back (the guard may need a settings grant).",
                "commands": [f"cp -p {source} {manifest['file']}"]}
    if not project.is_absolute() or any(Path(entry["path"]).is_absolute() or ".." in Path(entry["path"]).parts or ".git" in Path(entry["path"]).parts
                                        for entry in manifest["paths"]):
        raise AgfError(f"{folder / 'manifest.json'} names a path outside its project or inside .git; nothing was restored.")
    if not _grant(project, "delete"):  # a forged manifest must not plant files anywhere (second review)
        return {"status": "NO_GRANT", "_exit_code": 5, "meaning": grants.meaning("Restoring needs an active delete grant for the project; copy files back by hand otherwise.")}
    conflicts = [entry["path"] for entry in manifest["paths"] if os.path.lexists(project / entry["path"])]
    pending = [entry["path"] for entry in manifest["paths"] if entry["path"] not in conflicts]
    if apply:
        for name in pending:
            _copy(folder / "files" / name, project / name)
    return {"status": "RESTORED" if apply else "PREVIEW", "restored" if apply else "would_restore": pending, "conflicts": conflicts}


def prune(apply: bool = False, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    old, total = [], 0
    for manifest in sorted(BACKUPS.glob("*/*/manifest.json")):
        size = _size(manifest.parent)
        total += size
        if now - manifest.stat().st_mtime > KEEP_DAYS * 86400:
            old.append(manifest.parent)
    if apply:
        for folder in old:
            shutil.rmtree(folder)
    result = {"status": "PRUNED" if apply else "PREVIEW", "removed" if apply else "would_remove": len(old),
              "folders": [str(folder) for folder in old], "total_bytes": total}
    if total > ASK_BYTES:
        result["warning"] = "Backups pass 5 GB; ask the user before deleting anything else."
    return result


def register(subparsers) -> None:
    item = subparsers.add_parser("safe-delete", help="Back up, then delete paths in a project that has a delete grant")
    item.add_argument("paths", nargs="+")
    item.add_argument("--apply", action="store_true")
    item.set_defaults(func=lambda args: safe_delete(args.paths, args.apply))
    item = subparsers.add_parser("safe-git", help="Bundle refs and save uncommitted work, then run a git command that discards work")
    item.add_argument("--repo", default=".")
    item.add_argument("--apply", action="store_true")
    item.add_argument("git", nargs=argparse.REMAINDER)
    item.set_defaults(func=lambda args: safe_git(args.repo, args.git[1:] if args.git[:1] == ["--"] else args.git, args.apply))
    item = subparsers.add_parser("safe-remote", help="Scan and back up the remote, then git push or gh pr create/merge or gh release create")
    item.add_argument("--repo", default=".")
    item.add_argument("--apply", action="store_true")
    item.add_argument("run", nargs=argparse.REMAINDER)
    item.set_defaults(func=lambda args: safe_remote(args.repo, args.run[1:] if args.run[:1] == ["--"] else args.run, args.apply))
    group = subparsers.add_parser("backup", help="List, restore or prune the backups made before granted actions")
    children = group.add_subparsers(dest="backup_action", required=True)
    children.add_parser("list").set_defaults(func=lambda args: listing())
    item = children.add_parser("restore")
    item.add_argument("backup")
    item.add_argument("--apply", action="store_true")
    item.set_defaults(func=lambda args: restore(args.backup, args.apply))
    item = children.add_parser("prune")
    item.add_argument("--apply", action="store_true")
    item.set_defaults(func=lambda args: prune(args.apply))

"""agf overview: every project in a folder at once, and what waits for the user.

Someone with several projects and several models at work loses track of small things: a branch nobody merged,
a public repository without a licence, a project that still has last month's rules. This reads them all from
disk. It never fetches, writes, merges or pushes; the merge commands are printed for the user to paste.
A push is reported as a number only: some branches must stay on this machine, and Git cannot know which.
"""

from __future__ import annotations

import datetime
import os
from pathlib import Path
import shlex

from . import grants, health, manage
from .common import AgfError
from .gittools import git

# Reading must not refresh the index or start a file watcher that the project configured.
READ = ("--no-optional-locks", "-c", "core.fsmonitor=false")


def _read(repo: Path, *arguments, accepted=(0,)) -> str | None:
    result = git(repo, *READ, *arguments, accepted=(0, 1, 128, 129), max_chars=1000000)
    return result["stdout"].strip("\n") if result["exit_code"] in accepted else None


def _count(repo: Path, span: str) -> int:
    return int(_read(repo, "rev-list", "--count", span, "--") or 0)


def _worktrees(repo: Path) -> list[dict]:
    """The main checkout first, as Git lists them."""
    found = []
    for block in (_read(repo, "worktree", "list", "--porcelain") or "").split("\n\n"):
        lines = dict(line.partition(" ")[::2] for line in block.splitlines())
        if "worktree" in lines and "bare" not in lines and Path(lines["worktree"]).is_dir():
            found.append({"path": Path(lines["worktree"]), "branch": lines.get("branch", "").removeprefix("refs/heads/") or None})
    return found


def repositories(folders) -> list[Path]:
    """The repositories in these folders: the folder itself, or the ones directly inside. A linked worktree leads to its main checkout."""
    found = []
    for folder in folders:
        folder = Path(folder).resolve()
        if not folder.is_dir():
            raise AgfError(f"Not a directory: {folder}")
        inside = [folder] if (folder / ".git").exists() else sorted(item for item in folder.iterdir() if (item / ".git").exists())
        for item in inside:
            trees = _worktrees(item)
            main = trees[0]["path"].resolve() if trees else item
            if main not in found:
                found.append(main)
    return found


def _rules_behind(repo: Path) -> int:
    """How many installed framework files differ from what this checkout would install; 0 when the framework is not there."""
    from .cli import parser
    try:
        if manage._manifest(repo) is None:
            return 0
        arguments = parser().parse_args(["project", "plan", "--target", str(repo)])
        plan = arguments.func(arguments)
    except (AgfError, OSError, ValueError):
        return 0
    return sum(1 for item in plan.get("operations", []) if item.get("action") != "keep")


def look(repo: Path) -> dict:
    """The state of one project, and the things in it that wait for a person."""
    trees = _worktrees(repo)
    into = trees[0]["branch"] if trees else None
    state = {"project": repo.name, "path": str(repo), "branch": into, "waiting": []}

    def wait(kind: str, what: str, command: str | None = None) -> None:
        state["waiting"].append({"kind": kind, "what": what, **({"command": command} if command else {})})

    if _read(repo, "rev-parse", "--verify", "--quiet", "HEAD") is None:
        state["empty"] = True
        return state
    for tree in trees:
        changed = len((_read(tree["path"], "status", "--porcelain") or "").splitlines())
        if changed:
            wait("uncommitted", f"changed or new paths not committed in {tree['path']}: {changed}")
    linked = {tree["branch"]: tree["path"] for tree in trees[1:] if tree["branch"]}
    others = []
    for branch in (_read(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads") or "").splitlines():
        if not into or branch == into:
            continue
        ahead, behind = _count(repo, f"refs/heads/{into}..refs/heads/{branch}"), _count(repo, f"refs/heads/{branch}..refs/heads/{into}")
        if ahead and not behind and branch in linked:
            wait("merge", f"{branch} has commits that {into} does not have: {ahead}", f"git -C {shlex.quote(str(repo)) if os.name == 'posix' else manage._quote(repo)} merge --ff-only {shlex.quote('refs/heads/' + branch)}")
        elif ahead:
            others.append(branch)
    if others:
        state["other_branches_with_own_commits"] = others
    remote = _read(repo, "rev-list", "--left-right", "--count", "HEAD...@{upstream}", "--")
    if remote:
        ahead, behind = (int(number) for number in remote.split())
        state["remote"] = {"ahead": ahead, "behind": behind}
        if ahead:
            wait("push", f"commits on {into} that are not on the remote: {ahead}; decide whether they may go there")
        if behind:
            wait("pull", f"commits on the remote that {into} does not have: {behind}")
    if stashes := len((_read(repo, "stash", "list") or "").splitlines()):
        state["stashes"] = stashes
    names = (_read(repo, "ls-tree", "--name-only", "HEAD") or "").splitlines()
    if (_read(repo, "remote") or "") and not any(name.lower().startswith(("license", "licence", "copying")) for name in names):
        wait("licence", "it has a remote but no licence file; if it is public, others may read it and nothing more")
    if behind := _rules_behind(repo):
        wait("rules", f"files of the installed framework that differ from this checkout: {behind}; look at `agf project plan --target` first")
    if message := health.long_start(repo):
        wait("long-start", message)
    open_grants = {}
    for kind in grants.ACTIONS:
        ends = [float(grant["expires_at"]) for grant in grants.matching(repo, kind)]
        if ends:
            open_grants[kind] = datetime.datetime.fromtimestamp(max(ends)).isoformat(sep=" ", timespec="minutes")
    if open_grants:
        state["grants_until"] = open_grants
    return state


def _view(value: dict) -> list[str]:
    """For a person: one line for each project, and under it what waits."""
    rows = []
    for project in value["projects"]:
        remote = project.get("remote")
        rows.append(f"{project['project']}  ({project['branch'] or 'no branch'}{'' if remote else ', no remote branch'}): "
                    + ("no commit yet" if project.get("empty") else f"{len(project['waiting'])} waiting" if project["waiting"] else "nothing waits"))
        for item in project["waiting"]:
            rows.append(f"    {item['kind']}: {item['what']}")
            if "command" in item:
                rows.append(f"        {item['command']}")
    return rows + [f"{folder}: {message}" for folder, message in value.get("long_start", {}).items()]


def overview(folders) -> dict:
    projects = [look(repo) for repo in repositories(folders)]
    waiting = sum(len(project["waiting"]) for project in projects)
    off = grants.why_off()
    around = {str(folder): message for folder in map(Path, folders) if not (folder / ".git").exists() and (message := health.long_start(folder))}
    return {"projects": projects, **({"long_start": around} if around else {}), **({"grants_off": off} if off else {}),
            "summary": f"{len(projects)} repositories, {waiting} things wait for a person." + (f" {off}" if off else ""),
            "meaning": "Read from this machine only: nothing was fetched or changed, so the numbers about the remote are those of the last fetch. "
                       "A branch counts as waiting for a merge when a linked worktree has it checked out and it goes straight on from the main checkout's branch."}


def register(subparsers) -> None:
    parser = subparsers.add_parser("overview", help="Every project in a folder at once, and what waits for the user (reads only)")
    parser.add_argument("folder", nargs="*", default=["."], help="Repositories, or folders that hold them (default: this folder)")
    parser.set_defaults(func=lambda args: overview(args.folder), terminal_view=_view)

"""agf ask review: a formal review by the Codex CLI, which reads a clean copy of the repository itself.

`agf ask` sends files; a formal review needs the whole repository and a way to run the code. The reviewer gets the commits
from --base to --head in a temporary folder: no older history, no other branch, no authors, no ignored files, no
uncommitted work, nothing it could change in the project. Its sandbox lets it write in that folder only and gives it no
network. It can still read other files of this computer, so the paths outside the copy that its commands named are
reported. An answer without a single command, a failed run or an empty answer is not a review, whatever the exit code of
the tool was.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import subprocess
import tempfile
import time

from . import ask, execution, standards
from .common import AgfError

NOTHING_SENT = "Private data is never sent; nothing was sent."
KEPT = ("HOME", "PATH", "LANG", "TERM", "CODEX_HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "SYSTEMROOT", "COMSPEC", "PATHEXT")
FRAME = """You are reviewing changes in this repository; someone else wrote them. This is a review, not a take-over: a hand-off check in AGENTS.md or a similar file is for whoever continues the work. This folder is a disposable copy. You may run the code and its tests here; read nothing outside this folder and do not repair anything.

See the changes with `git diff {base}..{head}`. The commits were copied without their authors, so their numbers are new; each message ends with the number it has in the project. What they are meant to do, and where to look:

{intent}

Report only real defects, each with an input that shows it, confirmed by running the code or by the lines that prove it: file and line, input, what happens, what should happen, severity (high, medium, low). For each point above, name the inputs you tried when you found nothing.
"""
ELSEWHERE = re.compile(r"(?<![\w.:/$}~-])((?:~|\$HOME|\$\{HOME\})/[^\s'\"`;|&)(<>]*|/[\w.-]+(?:/[^\s'\"`;|&)(<>]*)?|[A-Za-z]:\\[^\s'\"`;|&)(<>]+)")
UPWARDS = re.compile(r"(?<![\w./-])((?:[\w.-]+[/\\])*\.\.(?:[/\\][^\s'\"`;|&)(<>]*)?)(?=[\s'\"`;|&)(<>]|$)")
SYSTEM = {"bin", "sbin", "lib", "lib32", "lib64", "usr", "dev"}  # programs, not somebody's files


def _raw(root: Path, *arguments: str, text: str | None = None, **settings: str) -> bytes:
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")} | settings
    try:
        done = subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, env=environment, timeout=300,
                              **({"stdin": subprocess.DEVNULL} if text is None else {"input": text.encode("utf-8")}))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AgfError(f"git {arguments[0]}: {exc}") from exc
    if done.returncode != 0:
        raise AgfError(f"git {arguments[0]}: {done.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return done.stdout


def _git(root: Path, *arguments: str, text: str | None = None, **settings: str) -> str:
    return _raw(root, *arguments, text=text, **settings).decode("utf-8", "replace")


def _blobs(copy: Path, wanted: list[str]):
    """(blob, text) of each, a few hundred per process."""
    for start in range(0, len(wanted), 200):
        raw, at = _raw(copy, "cat-file", "--batch", text="".join(f"{blob}\n" for blob in wanted[start:start + 200])), 0
        while at < len(raw):
            line = raw.index(b"\n", at)
            blob, _, size = raw[at:line].decode("ascii").split(" ")
            at = line + 1 + int(size) + 1
            yield blob, raw[line + 1:at - 1].decode("utf-8", "replace")


def _versions(copy: Path, commit: str, whole: bool) -> list[tuple[str, str, str]]:
    """(mode, blob, name) of the files a commit adds or changes, against each parent, or of all its files."""
    if whole:
        rows = [entry.split("\t", 1) for entry in _git(copy, "ls-tree", "-r", "-z", commit).split("\0") if entry]
        return [(about.split(" ")[0], about.split(" ")[2], name) for about, name in rows]
    parts = _git(copy, "diff-tree", "-r", "-z", "-m", "--root", "--no-commit-id", "--no-renames", "--no-abbrev", commit).split("\0")
    rows = [(entry.lstrip(":").split(" "), name) for entry, name in zip(parts[::2], parts[1::2])]
    return [(about[1], about[3], name) for about, name in rows if about[4] != "D"]


def _parents(copy: Path, commits: list[str]) -> dict[str, list[str]]:
    return {commit: _git(copy, "show", "-s", "--format=%P", commit).split() for commit in commits}


def _inspect(copy: Path, commits: list[str], looked_at: list[str], unchanged_too: bool) -> tuple[list[dict], list[str]]:
    """(what must not go out, submodules that changed). `commits` is base and then the reviewed ones, oldest first; the
    reviewer can read every file of each, also one that a later commit deleted. A name is never waved through. Contents are:
    a changed file one by one, those that were there before all at once, because each was looked at when it changed."""
    found: dict[str, dict] = {}
    changed, before, submodules = {}, {}, set()
    for commit, parents in _parents(copy, commits).items():
        first = commit == commits[0]
        if not first and ask.looks_secret(_git(copy, "show", "-s", "--format=%B", commit)):
            found[f"message of {commit[:12]}"] = {"commit": commit[:12], "reason": "its message holds something that looks like a key or password"}
        entries = [] if first else [(changed, entry) for entry in _versions(copy, commit, whole=False)]
        if first or not set(parents) <= set(commits):  # nothing in the copy says what it started from
            entries += [(before, entry) for entry in _versions(copy, commit, whole=True)]
        for group, (mode, blob, name) in entries:
            if ask.PRIVATE_NAME.search("/" + name):
                found.setdefault(name, {"file": name, "commit": commit[:12], "reason": "its name marks it as a key, credential or environment file"})
            elif mode == "160000":
                submodules |= {name} if group is changed else set()
            elif name not in looked_at:
                group.setdefault(blob, []).append((name, commit))
    if unchanged_too:
        before = {}
    for blob, text in _blobs(copy, list(changed | before)):
        why = ask.scan_text(text)
        for name, commit in changed.get(blob) or before[blob] if why else []:
            lines = sorted({number for number, line in enumerate(text.splitlines(), 1) if ask.scan_text(line)} | set(ask.secret_lines(text)))
            found.setdefault(name, {"file": name, "commit": commit[:12], "lines": lines[:20], "reason": f"{why}; when you looked and it is not real, add "
                                    + (f"--looked-at {name}" if blob in changed else "--looked-at-unchanged, which covers every file these commits did not change")})
    return list(found.values()), sorted(submodules)


def _without_authors(copy: Path, commits: list[str]) -> dict[str, str]:
    """The same commits, by the same trees, with nobody's name and address: {old: new}. The first one starts the history."""
    made: dict[str, str] = {}
    for commit, parents in _parents(copy, commits).items():
        stamp, _, message = _git(copy, "show", "-s", "--format=%ct%n%B", commit).partition("\n")
        message = ask.EMAIL.sub("someone@example.invalid", re.sub(r"[^:<\n]*<[^<>\s]+@[^<>\s]+>", " someone", message))
        message = f"{message.strip()}\n\nNumber in the project: {commit[:12]}\n"
        who = {f"GIT_{role}_{part}": value for role in ("AUTHOR", "COMMITTER") for part, value in
               (("NAME", "someone"), ("EMAIL", "someone@example.invalid"), ("DATE", f"@{stamp} +0000"))}
        made[commit] = _git(copy, "commit-tree", f"{commit}^{{tree}}", *(part for parent in parents if parent in made for part in ("-p", made[parent])),
                            text=message, **who).strip()
    return made


def _events(raw: str) -> dict:
    """What the JSON lines of `codex exec --json` say: the last message, the commands, the tokens, the problems."""
    found: dict = {"text": "", "commands": [], "outputs": [], "tokens": {}, "problems": [], "completed": False}
    for line in raw.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        kind, item = event.get("type"), event.get("item") or {}
        if kind == "turn.completed":
            found["tokens"], found["completed"] = event.get("usage") or {}, True
        elif kind in ("turn.failed", "error"):  # an error alone may be a lost connection that it took up again
            found["completed"] = found["completed"] and kind == "error"
            error = event.get("error")
            reason = str(event.get("message") or (error.get("message") if isinstance(error, dict) else error) or event)[:300]
            found["problems"] += [] if reason in found["problems"] else [reason]
        elif kind == "item.completed" and item.get("type") == "agent_message":
            found["text"] = (item.get("text") or "").strip() or found["text"]
        elif kind == "item.completed" and item.get("type") == "command_execution":
            found["commands"].append(str(item.get("command") or ""))
            found["outputs"].append(str(item.get("aggregated_output") or ""))
    return found


def _run(argv: list[str], prompt: str, folder: Path, environment: dict, timeout: int) -> tuple[int | None, str, str]:
    """Exit code (None when the time ran out), stdout and stderr; the whole process group ends with the time."""
    options = {"start_new_session": True} if os.name != "nt" else {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    try:
        process = subprocess.Popen(argv, cwd=folder, env=environment, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options)
    except OSError as exc:
        raise AgfError(f"Cannot start the Codex CLI: {exc}") from exc
    code: int | None
    try:
        out, err = process.communicate(prompt.encode("utf-8"), timeout=timeout)
        code = process.returncode
    except subprocess.TimeoutExpired:
        execution._terminate(process)
        out, err = process.communicate()
        code = None
    return code, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


def _failures(code: int | None, err: str, problems: list[str], timeout: int) -> list[str]:
    """Why the run failed, what Codex itself says first: a used-up quota stood behind a cut-off line about settings and was missed (2026-12-23)."""
    if code is None:
        return [f"the time of {timeout} s ran out", *problems]
    tail = "" if problems else ": " + " / ".join(line.strip() for line in err.strip().splitlines()[-3:])[:300]
    return problems + ([f"codex ended with exit code {code}{tail}"] if code else [])


def _elsewhere(commands: list[str], own: tuple) -> list[str]:
    """Paths outside the copy that the commands name, as far as they lead into a folder of this computer, and relative ones
    that leave it when read from its top folder."""
    found = {path for command in commands for path in UPWARDS.findall(command) if posixpath.normpath(path.replace("\\", "/")).startswith("..")}
    for path in (path for command in commands for path in ELSEWHERE.findall(command)):
        top = path.split("/")[1] if path.startswith("/") else ""
        if not path.startswith(own) and (not top or (top not in SYSTEM and Path("/" + top).exists())):
            found.add(path)
    return sorted(found)


def review(args) -> dict:
    root = Path(_git(Path(args.repo).expanduser(), "rev-parse", "--show-toplevel").strip()).resolve()
    standard = standards.of(root)
    if standards.strict(standard) and "codex" not in standard["readers"]:
        return {"status": "BLOCKED", "_exit_code": 5, "meaning": f"{root.name} is a strict project, and Codex (OpenAI) is not among those who may see it. Only the user changes that: agf install --standard strict --readers codex, with the others."}
    if not standards.strict(standard) and ask.mode_of(root) != "personal":
        return {"status": "BLOCKED", "_exit_code": 5, "meaning": f"The data mode of this project is {ask.mode_of(root)}; its files go to Codex (OpenAI) only in personal mode (the user turns it on: agf install --add other-models --data-mode personal)."}
    try:
        intent = Path(args.intent_file).expanduser().read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError) as exc:
        raise AgfError(f"Cannot read {args.intent_file}: {exc}") from exc
    if len(intent) < 40:
        raise AgfError("--intent-file says what the change is meant to do and where to look; a few words are not enough for a review")
    base, head = (_git(root, "rev-parse", "--verify", "--end-of-options", f"{name}^{{commit}}").strip() for name in (args.base, args.head))
    commits = _git(root, "log", "--format=%h %s", f"{base}..{head}").splitlines()
    if not commits or _git(root, "merge-base", base, head).strip() != base:
        raise AgfError(f"{args.base} must be an earlier commit in the history of {args.head}")
    why = ask.scan_text(intent)
    if why:
        return {"status": "BLOCKED", "blocked": [{"file": args.intent_file, "reason": why}], "_exit_code": 5, "meaning": NOTHING_SENT}
    report = {"project": str(root), "base": base[:12], "head": head[:12], "commits": commits[:30], "looked_at": args.looked_at, "looked_at_unchanged": args.looked_at_unchanged,
              "uncommitted_not_reviewed": len(_git(root, "status", "--porcelain").splitlines())}
    kind = "sha256" if len(head) == 64 else "sha1"
    with tempfile.TemporaryDirectory(prefix="agf-review-", ignore_cleanup_errors=True) as work, \
            tempfile.TemporaryDirectory(prefix="agf-review-source-", ignore_cleanup_errors=True) as source:
        copy, scratch, taken = Path(work).resolve() / "repository", Path(work).resolve() / "tmp", Path(source).resolve()
        for folder in (copy, scratch):
            folder.mkdir()
        for folder in (copy, taken):
            _git(folder, "init", "--quiet", f"--object-format={kind}")
        # Deep enough for the parents of every commit under review; what older commits held and later removed stays here.
        _git(taken, "fetch", "--quiet", "--no-tags", "--depth", str(len(commits) + 1), str(root), head)
        chosen = [base, *_git(taken, "rev-list", "--reverse", "--topo-order", f"{base}..{head}").split()]
        blocked, report["submodules_not_reviewed"] = _inspect(taken, chosen, args.looked_at, args.looked_at_unchanged)
        if blocked:
            return {"status": "BLOCKED", "blocked": blocked, "_exit_code": 5, "meaning": NOTHING_SENT}
        made = _without_authors(taken, chosen)
        prompt = FRAME.format(base=made[base][:12], head=made[head][:12], intent=intent)
        if args.dry_run:
            return {"status": "DRY_RUN", **report, "prompt": prompt, "meaning": "Nothing was sent."}
        cli, problem = ask.codex_cli()
        if not cli:
            return {"status": "UNAVAILABLE", "detail": problem, "_exit_code": 3}
        _git(taken, "update-ref", "refs/heads/review", made[head])
        _git(copy, "fetch", "--quiet", "--no-tags", str(taken), "refs/heads/review")
        _git(copy, "checkout", "--quiet", "--detach", made[head])
        shutil.rmtree(taken, ignore_errors=True)  # the reviewer sees its own copy only
        environment = {name: os.environ[name] for name in KEPT if name in os.environ} | {name: str(scratch) for name in ("TMPDIR", "TEMP", "TMP")}
        argv = [cli, "exec", "--json", "--ephemeral", "--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=false",
                "-c", "sandbox_workspace_write.exclude_slash_tmp=true", "-c", 'web_search="disabled"', "-c", f'model_reasoning_effort="{args.effort}"',
                *(["-m", args.model] if args.model else []), "-C", str(copy), "-"]
        started = time.monotonic()
        code, out, err = _run(argv, prompt, copy, environment, args.timeout)
        report["seconds"] = round(time.monotonic() - started)
        seen = _events(out)
        outside = _elsewhere(seen["commands"], (work, str(Path(work).resolve())))
    reasons = _failures(code, err, seen["problems"], args.timeout) + ([] if seen["completed"] else ["its turn did not complete"]) + ([] if seen["commands"] else ["it ran no command, so it opened nothing"]) + ([] if seen["text"] else ["it wrote no answer"])
    report.update(commands=len(seen["commands"]), tokens=seen["tokens"], outside=outside[:20], text=seen["text"])
    if args.out and seen["text"]:
        Path(args.out).expanduser().write_text(seen["text"] + "\n", encoding="utf-8")
        report["paths"] = {"answer": str(Path(args.out).expanduser().resolve())}
    # A failed command inside the review is the reviewer's business; a failed turn, no command or no answer is not a review.
    failed = code != 0 or not seen["completed"] or not seen["commands"] or not seen["text"]
    return {"status": "NOT_A_REVIEW" if failed else "REVIEWED", **report, "problems": reasons, "_exit_code": 1 if failed else 0,
            "meaning": "Nobody reviewed the change; do not write that it was reviewed." if failed else
            "Findings of another model: reproduce each before changing anything, try close variants when one does not reproduce, and write down which you declined and why."}


def register(subparsers) -> None:
    parser = subparsers.add_parser("review", help="A formal review of commits by the Codex CLI, which reads and runs a clean copy of the repository")
    parser.add_argument("--repo", default=".", help="The Git repository (default: this folder)")
    parser.add_argument("--base", required=True, help="The last commit that was already reviewed; the changes after it are reviewed")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--intent-file", required=True, help="What the change is meant to do, point by point, and where to look")
    parser.add_argument("--looked-at", action="append", default=[], metavar="FILE", help="A changed file that looks as if it held a key and does not (repeatable)")
    parser.add_argument("--looked-at-unchanged", action="store_true", help="The same for all files these commits did not change; look at the list once per project")
    parser.add_argument("--model", help="A model of the Codex CLI (default: the account's default)")
    parser.add_argument("--effort", choices=["low", "medium", "high"], default="high")
    parser.add_argument("--timeout", type=int, default=1500, help="Seconds for the whole review (default 1500)")
    parser.add_argument("--out", help="Also write the answer to this file")
    parser.add_argument("--dry-run", action="store_true", help="Check everything and show the prompt; nothing is copied or sent")
    parser.set_defaults(func=review)

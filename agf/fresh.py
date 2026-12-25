"""agf limits fresh: do what a README says on a computer that has nothing yet.

The author's computer has every package already, so the author cannot see where a newcomer stops. On 2026-12-23
five READMEs were followed by hand in clean containers: two began with a command that a new Ubuntu does not have,
and one installer left a folder the reader could not write to. This runs the commands of one section, in order,
in one shell, and stops after the first block in which a command failed.

Only committed files are used: a copy of the repository goes into the container, and nothing of this computer is
mounted there. The container has network access, because installing packages needs it, and is removed at the end.
"""

from __future__ import annotations

from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import uuid

from .common import AgfError
from .gittools import git

SHELLS = {"bash", "sh", "shell", "console"}
MARK = "\x1eagf-step"  # followed by a word made up for each run, so that the output of a command cannot look like a result
CLONE_VALUES = {"-b", "--branch", "--depth", "-o", "--origin", "-c", "--config", "-j", "--jobs"}  # options followed by a value
TAIL = 25  # lines of output kept for each block

# What Ubuntu on WSL already has. The reader's password prompts become a sudo without a password, inside the container only.
PREPARE = r"""set -e
command -v apt-get >/dev/null || { echo "this image has no apt-get; use a Debian or Ubuntu image"; exit 3; }
apt-get update -qq
apt-get install -y -qq --no-install-recommends git ca-certificates curl python3 sudo
printf 'APT::Get::Assume-Yes "true";\n' > /etc/apt/apt.conf.d/90agf-reader-says-yes
useradd -m -s /bin/bash reader
printf 'reader ALL=(ALL) NOPASSWD: ALL\nDefaults env_keep += "DEBIAN_FRONTEND"\n' > /etc/sudoers.d/agf-reader
chmod 440 /etc/sudoers.d/agf-reader
"""

# One shell for all blocks, as in one terminal window: cd and variables carry over.
DRIVE = r"""cd ~
agf_blocks=$1 agf_word=$2; set --
for agf_step in $(seq 1 "$agf_blocks"); do
  agf_bad=; agf_start=$SECONDS
  trap 'agf_last=$?; [ -n "$agf_bad" ] || agf_bad="$agf_last $BASH_COMMAND"' ERR
  . /agf/$agf_step.sh > /tmp/agf.log 2>&1 < /dev/null
  agf_code=$?
  trap - ERR
  if [ -n "$agf_bad" ]; then agf_code=${agf_bad%% *}; fi
  printf '\036agf-step %s %s %s %s %s\n' "$agf_word" "$agf_step" "$agf_code" "$((SECONDS - agf_start))" "$(printf %s "${agf_bad#* }" | head -n 1)"
  tail -n 25 /tmp/agf.log
  if [ "$agf_code" != 0 ]; then break; fi
done
"""


def _here_ends(line: str, inside: list[str]) -> list[tuple[str, bool]]:
    """The end words of the here-documents that this line begins, and whether tabs may stand before them.

    << counts only where the shell reads it as an operator: not in a string, a comment or arithmetic. `inside` holds the
    quotes and brackets that are open at the start of the line, and is left as they are at its end."""
    ends, at = [], 0
    while at < len(line):
        char, top = line[at], inside[-1] if inside else ""
        if top == "'":
            if char == "'":
                inside.pop()
        elif char == "\\":
            at += 1
        elif line.startswith("$((", at) or (top != '"' and line.startswith("((", at)):
            close = line.find("))", at)
            at = len(line) if close < 0 else close + 1
        elif line.startswith("$(", at):
            inside.append("(")
            at += 1
        elif char == '"':
            inside.pop() if top == '"' else inside.append('"')
        elif top == '"':
            pass
        elif char in "'(":
            inside.append(char)
        elif char == ")" and top == "(":
            inside.pop()
        elif char == "#" and (not at or line[at - 1] in " \t;&|("):
            break
        elif line.startswith("<<<", at):  # takes one word
            at += 2
        elif found := re.compile(r"<<(-?)[ \t]*\\?(['\"]?)([\w.-]+)\2").match(line, at):
            ends.append((found[3], bool(found[1])))
            at = found.end() - 1
        at += 1
    return ends


def _here_documents(text: str) -> tuple[str, list[str]]:
    """The text without the bodies of its here-documents, and the end words that are still missing."""
    kept, waiting, inside = [], [], []
    for line in text.split("\n"):
        if waiting:
            word, tabs = waiting[0]
            if (line.lstrip("\t") if tabs else line) == word:
                waiting.pop(0)
            continue
        kept.append(line)
        waiting += _here_ends(line, inside)
    return "\n".join(kept), [word for word, _ in waiting]


def _unfinished(text: str) -> bool:
    """Whether the shell would still wait for the rest of this command."""
    text, waiting = _here_documents(text)
    if waiting:
        return True
    if text.endswith(("\\", "|", "&&", "{", "(")):
        return True
    try:
        words = [word.strip(";") for word in shlex.split(text, comments=True)]
    except ValueError:  # a quote is still open
        return True
    return any(words.count(start) > words.count(end) for start, end in (("do", "done"), ("if", "fi"), ("case", "esac")))


def _commands(kind: str, lines: list[str]) -> list[str]:
    """The lines a reader types. In a console block with prompts, the lines without one are output,
    except where the command before them is not finished."""
    if kind != "console" or not any(line.startswith("$ ") for line in lines):
        return lines
    typed, command = [], ""
    for line in lines:
        if command and _unfinished(command):
            line = re.sub(r"^> ?", "", line)
            command += "\n" + line
        elif line.startswith("$ "):
            line = command = line[2:]
        else:
            command = ""
            continue
        typed.append(line)
    return typed


def blocks(text: str, section: str | None = None, until: str | None = None) -> list[dict]:
    """Shell blocks of the section whose heading holds these words, up to the next heading of its level."""
    found, level, inside, fence, current = [], 0, section is None, None, None
    for number, line in enumerate(text.splitlines(), 1):
        opening = re.match(r"^(\s*)(`{3,}|~{3,})\s*([\w-]*)", line)
        if fence:
            if opening and opening[2].startswith(fence) and not opening[3]:
                if current is not None and any(row.strip() for row in current["lines"]):
                    current["lines"] = _commands(current.pop("kind"), current["lines"])
                    current.pop("indent")
                    found.append(current)
                fence = current = None
            elif current is not None:
                current["lines"].append(line[current["indent"]:] if not line[:current["indent"]].strip() else line)
            continue
        if inside and until and until in line:
            break
        heading = re.match(r"^(#{1,6})\s+(.*)", line)
        if heading and section is not None:
            if inside and len(heading[1]) <= level:
                break
            if not inside and section in heading[2]:
                inside, level = True, len(heading[1])
        if opening:
            fence = opening[2]
            if inside and opening[3].lower() in SHELLS:
                current = {"line": number, "kind": opening[3].lower(), "indent": len(opening[1]), "lines": []}
    if section is not None and not inside:
        raise AgfError(f"No heading holds the words {section!r}")
    return found


def _clone_folder(line: str) -> str | None:
    """The folder that this git clone would make, or None for every other line."""
    try:
        words = shlex.split(line)
    except ValueError:
        return None
    if words[:2] != ["git", "clone"]:
        return None
    rest, value = [], False
    for word in words[2:]:
        if not value and not word.startswith("-"):
            rest.append(word)
        value = word in CLONE_VALUES
    if len(rest) not in (1, 2):
        return None
    return rest[1] if len(rest) == 2 else rest[0].rstrip("/").rsplit("/", 1)[-1].removesuffix(".git")


def _local(found: list[dict], name: str) -> tuple[list[dict], bool]:
    """git clone takes the committed copy instead of the published one; everything else stays as written."""
    for block in found:
        for index, line in enumerate(block["lines"]):
            clone, joined, then = line.partition(" && ")  # "git clone URL DIR && sh DIR/install.sh" is one line in many READMEs
            folder = _clone_folder(clone)
            if folder:
                home, path = ("~/", folder[2:]) if folder.startswith("~/") else ("", folder)  # a quoted ~ is not the home directory
                block["lines"][index] = f"git clone -q /agf/source.bundle {home}{shlex.quote(path)}{joined}{then}"
                return found, True
    return [{"line": 0, "lines": [f"git clone -q /agf/source.bundle {shlex.quote(name)}", f"cd {shlex.quote(name)}"]}, *found], False


# What a step finds of GitHub's own variables; the folder of the project is added to the last one. A step that names another one is refused:
# empty, it could skip its work and pass.
GIVEN = {"GITHUB_ACTIONS": "true", "RUNNER_OS": "Linux", "RUNNER_TEMP": "$(mktemp -d)", "GITHUB_WORKSPACE": "~"}


def workflow_steps(text: str, name: str, job: str | None = None) -> tuple[list[dict], list[str], str]:
    """(blocks for the clean container, what it leaves out, the job) of a GitHub workflow. Each step gets its own shell, as on GitHub.
    What only GitHub or the tool `act` can do (matrix, services, expressions) is refused, so that a pass never covers less than it says."""
    try:
        import yaml
    except ImportError as exc:
        raise AgfError("Reading a workflow needs PyYAML (python3-yaml in Debian and Ubuntu)") from exc
    try:
        whole = yaml.safe_load(text)
        jobs = whole["jobs"]
        if job is None and len(jobs) != 1:
            raise AgfError(f"--job is needed; the workflow has {', '.join(jobs)}")
        job = job or next(iter(jobs))
        body = jobs[job]
        steps = body["steps"]
        shapes = [whole.get("env"), body.get("env"), *(part.get("defaults") for part in (whole, body)), *((part.get("defaults") or {}).get("run") for part in (whole, body)), *(step.get("env") for step in steps)]
        if not isinstance(steps, list) or not all(shape is None or isinstance(shape, dict) for shape in shapes):
            raise TypeError
    except (yaml.YAMLError, KeyError, TypeError, AttributeError) as exc:
        raise AgfError(f"This is not a workflow with a job {job or ''} that has steps: {type(exc).__name__}") from exc
    beyond = [key for key in ("container", "services", "strategy") if key in body]
    labels = body.get("runs-on", "ubuntu")
    labels = labels.get("labels") if isinstance(labels, dict) else labels
    if not all(str(label).startswith("ubuntu") for label in (labels if isinstance(labels, list) else [labels])):
        beyond.append(f"runs-on: {body['runs-on']}")
    found, left_out = [], []
    defaults = {**((whole.get("defaults") or {}).get("run") or {}), **((body.get("defaults") or {}).get("run") or {})}
    for number, step in enumerate(steps, 1):
        title = str(step.get("name") or step.get("uses") or str(step.get("run", "")).strip().split("\n")[0])[:80]
        if "run" not in step:
            if not str(step.get("uses", "")).startswith("actions/checkout@"):
                left_out.append(title)
            continue
        if "if" in step:
            left_out.append(f"{title} (if: {step['if']})")
            continue
        values = {**(whole.get("env") or {}), **(body.get("env") or {}), **(step.get("env") or {})}
        where, shell = step.get("working-directory", defaults.get("working-directory", ".")), step.get("shell", defaults.get("shell"))
        written = "\n".join(map(str, (step["run"], where, *values.values())))
        if "${{" in written or set(re.findall(r"\b(?:GITHUB|RUNNER)_[A-Z_]+", written)) - set(GIVEN) or shell not in (None, "bash"):
            beyond.append(f"step {number} ({title})")
        found.append({"line": 0, "title": title, "lines": [f"cd ~/{shlex.quote(name)}/{shlex.quote(str(where))} && bash --noprofile --norc -e{'o pipefail' if shell else ''} /agf/step-{number}.sh"],
                      "script": (f"step-{number}.sh", "".join(f"export {key}={shlex.quote(str(value).lower() if isinstance(value, bool) else str(value))}\n" for key, value in values.items())
                                 + str(step["run"]).rstrip("\n") + "\n")})
    if beyond:
        raise AgfError(f"A plain container cannot do this: {', '.join(beyond)}. The open-source tool act runs such workflows (it needs Docker and a large image)")
    if not found:
        raise AgfError(f"The job {job} has no step with commands")
    return found, left_out, job


def _client() -> str | None:
    return shutil.which("docker")


def _docker(*arguments, timeout: float = 120, **options) -> subprocess.CompletedProcess:
    return subprocess.run([_client() or "docker", *arguments], capture_output=True, timeout=timeout, **options)


def _steps(output: str, found: list[dict], word: str) -> list[dict]:
    steps = []
    for part in output.split(f"{MARK} {word} ")[1:]:
        head, _, tail = part.partition("\n")
        number, code, seconds, *failed = head.strip().split(" ", 3)
        block = found[int(number) - 1]
        step = {"line": block["line"], "commands": [block["title"]] if "title" in block else block["lines"], "exit_code": int(code), "seconds": int(seconds)}
        if int(code):
            step.update(failed=failed[0] if failed else "", output=tail.strip("\n").splitlines()[-TAIL:])
        steps.append(step)
    return steps


def fresh(root: str | Path = ".", readme: str = "README.md", section: str | None = None, until: str | None = None, image: str = "ubuntu:26.04",
          packages: str = "", setup: list[str] | None = None,
          listing: bool = False, pull: bool = False, cpus: float = 4, memory: str = "4g", timeout: float = 1800, workflow: str | None = None, job: str | None = None) -> dict:
    root = Path(root).resolve()
    readme = workflow or readme
    file = root / readme
    if not file.is_file():
        raise AgfError(f"{file} is not a file")
    top = Path(git(root, "rev-parse", "--show-toplevel")["stdout"].strip()).resolve()
    changed = bool(git(top, "status", "--porcelain", "--untracked-files=no", max_chars=1000000)["stdout"].strip())
    # What is tested is what a reader gets: the committed README, not the one on disk.
    text = git(top, "show", f"HEAD:{file.resolve().relative_to(top).as_posix()}", max_chars=5000000)["stdout"]
    left_out = []
    if workflow:
        found, left_out, job = workflow_steps(text, top.name, job)
        setup = [*(setup or []), "export CI=true " + " ".join(f"{key}={value}" for key, value in GIVEN.items()) + "/" + shlex.quote(top.name)]
    else:
        found = blocks(text, section, until)
    if not found:
        raise AgfError(f"No shell block (```bash, sh, shell or console) in {readme}" + (f", section {section!r}" if section else ""))
    if any(not re.fullmatch(r"[a-z0-9][a-z0-9+.:-]*", name) for name in packages.split()):
        raise AgfError("--packages takes names of Debian packages, with spaces between them")
    for block in found:
        if re.search(r"(?m)(?:^|[;&|({]|\b(?:do|then|else)\b)[ \t]*trap[ \t].*\bERR\b", _here_documents("\n".join(block["lines"]))[0]):
            raise AgfError(f"The block at line {block['line']} of {readme} handles errors itself (trap ... ERR), so a failure in it cannot be seen from outside")
    found, cloned = _local(found, top.name)
    if setup and workflow:
        found = [found[0], {"line": 0, "title": "prepare", "lines": list(setup)}, *found[1:]]
    elif setup:
        found = [{"line": 0, "lines": list(setup)}, *found]
    report = {"readme": readme, "section": section, "image": image, "uncommitted_changes_left_out": changed}
    if workflow:
        report.update(job=job, not_run_here=left_out)
    elif packages or setup:
        report["done_before"] = {"packages": packages.split(), "commands": setup or []}  # not in the blocks: a reader must find it in the text
    if listing:
        return {"status": "LISTED", "summary": f"{len(found)} blocks would run in {image}; nothing was run.", **report,
                "blocks": [{"line": block["line"], "commands": [block["title"]] if "title" in block else block["lines"]} for block in found]}
    if not _client():
        raise AgfError("docker is not on PATH; --list shows the commands without running them")
    if _docker("image", "inspect", image).returncode:
        if not pull:
            raise AgfError(f"The image {image} is not on this computer; add --pull to download it")
        if _docker("pull", "-q", image, timeout=900).returncode:
            raise AgfError(f"docker could not download {image}")
    name, word = f"agf-fresh-{uuid.uuid4().hex[:10]}", uuid.uuid4().hex
    steps, late = [], False
    with tempfile.TemporaryDirectory() as folder:
        box = Path(folder) / "agf"
        box.mkdir()
        git(top, "bundle", "create", "-q", str(box / "source.bundle"), "HEAD")
        for number, block in enumerate(found, 1):
            (box / f"{number}.sh").write_text("\n".join(block["lines"]) + "\n", encoding="utf-8", newline="\n")
        for file_name, script in (block["script"] for block in found if "script" in block):
            (box / file_name).write_text(script, encoding="utf-8", newline="\n")
        (box / "drive.sh").write_text(DRIVE, encoding="utf-8", newline="\n")
        (box / "prepare.sh").write_text(PREPARE + (f"apt-get install -y -qq --no-install-recommends {packages}\n" if packages else ""), encoding="utf-8", newline="\n")
        # When this program is told to end, by the timeout command or a closed terminal, the container would stay at work until its own end.
        before = {}

        def leave(number, _frame):
            for other in before:  # a second signal must not stop the removal
                signal.signal(other, signal.SIG_IGN)
            sys.exit(128 + number)

        if threading.current_thread() is threading.main_thread():
            for number in (signal.SIGTERM, getattr(signal, "SIGHUP", None)):
                if number is not None and signal.getsignal(number) != signal.SIG_IGN:  # nohup asks to go on
                    before[number] = signal.signal(number, leave)
        try:
            started = _docker("run", "-d", "--rm", "--pull", "never", "--name", name, "--cpus", f"{cpus:g}", "--memory", memory, "--pids-limit", "4096",
                              "-e", "DEBIAN_FRONTEND=noninteractive", image, "sleep", str(int(timeout) + 900))
            if started.returncode:
                raise AgfError("docker could not start the container: " + started.stderr.decode("utf-8", "replace").strip()[-300:])
            copied = _docker("cp", str(box), f"{name}:/agf")
            ready = copied if copied.returncode else _docker("exec", name, "sh", "-c", "chmod -R a+rX /agf && bash /agf/prepare.sh", timeout=600)
            if ready.returncode:
                raise AgfError("the clean system could not be prepared: " + (ready.stdout + ready.stderr).decode("utf-8", "replace").strip()[-300:])
            try:
                output = _docker("exec", "-u", "reader", name, "bash", "-l", "/agf/drive.sh", str(len(found)), word, timeout=timeout).stdout
            except subprocess.TimeoutExpired as exc:
                output, late = exc.stdout or b"", True
        finally:
            _docker("rm", "-f", name)
            for number, handler in before.items():
                signal.signal(number, handler or signal.SIG_DFL)
    steps = _steps(output.decode("utf-8", "replace"), found, word)
    passed = not late and len(steps) == len(found) and not any(step["exit_code"] for step in steps)
    if passed:
        summary = f"All {len(found)} blocks ran on a new {image}, {sum(step['seconds'] for step in steps)} s." + (f" Left out: {', '.join(left_out)}." if left_out else "")
    elif workflow and steps and steps[-1]["exit_code"]:
        summary = f"{readme}, job {job}, stops at: {steps[-1]['commands'][0]} (exit {steps[-1]['exit_code']})"
    elif steps and steps[-1]["exit_code"]:
        where = f"at line {steps[-1]['line']} of {readme}" if steps[-1]["line"] else "before the first block"
        summary = f"A newcomer stops {where}: {steps[-1]['failed'] or steps[-1]['commands'][-1]} (exit {steps[-1]['exit_code']})"
    else:
        stopped = found[len(steps)] if len(steps) < len(found) else found[-1]
        summary = f"The block at line {stopped['line']} of {readme} did not end" + (f" within {timeout:g} s" if late else "; the shell itself ended")
    return {"status": "PASS" if passed else "FAIL", "summary": summary, **report, "clone_replaced": cloned, "blocks_found": len(found),
            "steps": steps, "_exit_code": 0 if passed else 1}


def _view(value: dict) -> list[str]:
    rows = []
    for step in value.get("steps") or value.get("blocks") or []:
        state = "" if "exit_code" not in step else f"{'ok' if not step['exit_code'] else 'STOPPED'} {step['seconds']} s  "
        rows.append(f"line {step['line']}: {state}" + "; ".join(row.strip() for row in step["commands"] if row.strip())[:150])
        rows += [f"    {row}" for row in step.get("output", [])[-8:]]
    if value.get("done_before"):
        rows.append("Done before the blocks, so check that the text says it: " + "; ".join([" ".join(value["done_before"]["packages"]), *value["done_before"]["commands"]]).strip("; "))
    if value.get("uncommitted_changes_left_out"):
        rows.append("Uncommitted changes were left out: a reader does not get them either.")
    return rows


def register(subparsers) -> None:
    parser = subparsers.add_parser("fresh", help="Follow a README's commands, or a GitHub workflow's steps, in a clean container and find where it stops")
    parser.add_argument("--root", default=".", help="The Git project (default: this folder)")
    parser.add_argument("--readme", default="README.md", help="The file with the steps, relative to --root")
    parser.add_argument("--workflow", metavar="FILE", help="Run the steps of this GitHub workflow instead, before you push; what a plain container cannot do is refused or listed")
    parser.add_argument("--job", help="With --workflow: which job, when it has several")
    parser.add_argument("--section", help="Only the section whose heading holds these words (default: the whole file)")
    parser.add_argument("--until", help="Stop before the first line that holds these words, for example the part that needs special hardware")
    parser.add_argument("--image", default="ubuntu:26.04", help="A Debian or Ubuntu image")
    parser.add_argument("--packages", default="", help="Packages that the text tells the reader to install in words, not in a block")
    parser.add_argument("--setup", action="append", help="A command to run first, for a step described in another file (repeatable)")
    parser.add_argument("--list", action="store_true", dest="listing", help="Show the commands that would run, and run nothing")
    parser.add_argument("--pull", action="store_true", help="Download the image when it is not on this computer")
    parser.add_argument("--cpus", type=float, default=4)
    parser.add_argument("--memory", default="4g")
    parser.add_argument("--timeout", type=float, default=1800, help="Seconds for all blocks together")
    parser.set_defaults(func=lambda args: fresh(args.root, args.readme, args.section, args.until, args.image, args.packages, args.setup,
                                                args.listing, args.pull, args.cpus, args.memory, args.timeout, args.workflow, args.job), terminal_view=_view)

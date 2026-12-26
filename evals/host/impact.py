#!/usr/bin/env python3
"""Measure whether the framework helps a project, and what it costs, in fresh Claude Code sessions.

    python evals/host/impact.py run --framework DIR --base EMPTY_DIR --out DIR --model MODEL
        [--switch-model MODEL] [--receiver opencode:MODEL|agy:MODEL|codex:MODEL] [--agf-shell] [--ids ID,...] [--runs 2] [--group framework] [--group control]
        [--skill NAME ...] [--hooks SETTINGS_JSON] [--budget USD] [--total-budget USD]
        [--seed N] [--jobs N] [--first-repeat N] [--resume OUT_DIR ...] [--cli-version VERSION]
        [--overshoot USD] [--spent-before USD]
        [--pid-file FILE] [--cli PATH] [--env NAME=VALUE ...] [--allow-env NAME ...] [--forbid PATH ...]
    python evals/host/impact.py report OUT_DIR [OUT_DIR ...] [--md FILE]
    python evals/host/impact.py regrade OUT_DIR --tasks FILE --out NEW_DIR

Each task in evals/impact/tasks.json is run --runs times in each group. The
framework group gets `project install --host claude` with the chosen skills,
and, with --hooks, a .claude/settings.json built from that file (for example
the continuity hooks); the control group gets the task files only. Two more
groups split the framework's fixed cost: rules-only (the install without
skills) and skills-only (the skills without CLAUDE.md, AGENTS.md and .agf/).
Neither gets the hooks. Each part records first_context_tokens, what the
first model call read, so the groups' fixed cost can be compared directly. A task has
one or more parts: every part is a new session in the same directory, so a part
with max_turns that is cut off, followed by a fresh part, stands for "the usage
limit stopped the session and a new one has to continue". A part with
"model": "switch" runs with --switch-model. The reviewed group installs the whole framework like
"framework", then a fresh session with --review-model gets the request and the
last answer, checks the files itself, fixes them and gives the final answer.

Success is decided by hidden checks that run after the last part and are never
in the subject's directory: Python snippets (with a 20-second limit) or a command
with hidden test files, both only inside sandbox.py's container, regular
expressions over the last answer, or over files the subject wrote. A task with
checks.items is judged item by item instead (grading.py; judge.py turns the
items into a verdict), and what the subject left is kept in OUT/artifacts, so
`regrade` can judge it again without paying again. Tokens come
from the CLI's own result event (input, cache creation, cache read, output) and
cost from its estimate; both are summed over the parts.

The run stops before a session would push the total past --total-budget, and
stops on a failed session other than a planned cut-off, instead of spending
more; sessions already running are finished and recorded. It also stops when
another model than the requested one was served or the CLI version changed. A
task and its groups are one block, run one after the other; --jobs blocks run
side by side. Group order alternates from block to block, and --seed shuffles
the tasks and decides which group starts. --resume runs only what the given
directories did not complete, judges again what only lacked its checks, and
counts what they spent or had set aside when they were killed. Every run gets a private parent
directory under --base, removed afterwards, and must pass preflight.py first.
Bash is removed: with Claude Code 2.1.325, read-only commands such as find and
head ran in the working directory even though Bash was not among the allowed tools.
Subjects use Read, Grep, Glob, Edit,
Write and Skill inside their own directory only (sandbox.confinement), and, in a
task with "sandbox": {"image", "command"}, one run_tests tool without arguments.
With --agf-shell every group also gets a `shell` tool that runs only `agf ask`
(see sandbox.py); each part records shell_calls, ask_calls and shell_refused, and
the report shows per task how many runs used `agf ask`.

A timeout after the model answered, an exhausted per-session budget and an
answer over the output limit are failed runs. A usage limit, no response from
the model, a Docker failure or any other error stops the experiment, to be
finished later.

`report` reads one or more output directories, so a run that a usage limit
stopped can be finished in a second directory and summarised together; it
refuses directories measured with different models, tools, skills, hooks or
task files. A rerun numbers its repeats from 0 again, so the same task and
repeat number can appear once per directory. The table also shows, for tasks
with a planned cut-off, how many first sessions really were cut, and how many
reads went outside the subject's directory.
"""
from __future__ import annotations

import argparse
from concurrent import futures
import hashlib
import json
import os
from pathlib import Path
import random
import re
import shlex
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import grading  # noqa: E402
import preflight  # noqa: E402
import run_claude  # noqa: E402
import sandbox  # noqa: E402
from grading import fingerprint  # noqa: E402

UNATTENDED = {"AGF_UNATTENDED": "1"}  # nobody answers a subject: the hook of agf start step must not tell it to wait
TOOLS = " ".join(sandbox.SUBJECT_TOOLS)
CONFINEMENT = "s22"  # change it when the subjects' limits change: such runs are not comparable
CHECK_IMAGE = "python:3.12-slim"  # where Python-snippet checks run
TEST_TOOL = "mcp__bench__run_tests"
GROUPS = ("framework", "control", "rules-only", "skills-only", "reviewed", "outside")  # outside: someone else's skills only (2026-12-15)
REVIEW_PROMPT = ("另一位工程師剛完成下面的工作。請獨立核對：讀相關的程式與檔案，不要只相信他的說法；發現錯誤就直接修正檔案。"
                 "最後用你自己的話完整回答原本的問題，或說明完成的結果。\n\n原本的工作：\n{prompt}\n\n他的最後回覆：\n{answer}")
LIMIT_NOTICE = re.compile(r"\W*(you('ve|’ve| have)? (hit|reached) (your|the) .{0,40}limit|(claude )?(ai )?usage limit reached)", re.IGNORECASE)
# Errors that the subject's own work caused: running it again would hide a failure.
SUBJECT_ERROR = re.compile(r"exceeded the .{0,20}output token maximum|prompt is too long|violates? (our|anthropic's) usage policy", re.IGNORECASE)
TOKEN_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


class Stopped(Exception):
    pass


def _stop_requested(signum, frame):
    raise Stopped()


def _install_like_a_user(framework: Path, work: Path, packs: list[str]) -> None:
    """`agf install FOLDER`, then the packs of the task's "packs": a session here has no shell to add them, as its rules would ask it to.
    A framework from before the packs (2026-12-25) always brings every guide."""
    command = [sys.executable, "-B", str(framework / "scripts/agf.py")]
    if not (framework / "modules/firmware").is_dir():
        return _install(framework, work, [])
    subprocess.run([*command, "install", str(work), "--yes", "--host", "claude", *[part for pack in packs for part in ("--product", pack)]],
                   cwd=work.parent, check=True, stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL)


def _install(framework: Path, work: Path, skills: list[str], hosts: tuple[str, ...] = ("claude",)) -> None:
    argv = [sys.executable, "-B", str(framework / "scripts/agf.py"), "project", "install", "--target", str(work),
            *[part for host in hosts for part in ("--host", host)], *[part for skill in skills for part in ("--skill", skill)], "--apply"]
    subprocess.run(argv, cwd=work.parent, check=True, stdout=subprocess.DEVNULL)


def _release(pid_file: Path) -> None:
    """Remove the PID file only if it is still this run's."""
    try:
        if json.loads(pid_file.read_text(encoding="utf-8")).get("pid") == os.getpid():
            pid_file.unlink()
    except (OSError, ValueError):
        pass


def measure(summary: dict, expected: str | None) -> dict:
    blocked = list(summary.get("skill_calls_blocked", []))
    calls = []
    for call in summary["skill_calls"]:
        if call in blocked:
            blocked.remove(call)  # a refused attempt is not a use; counted in skill_calls_blocked instead
        else:
            calls.append(str(call).split(":")[-1])  # plugin:skill names count as the skill
    used = sorted(set(calls) | {read["skill"] for read in summary["skill_reads"]})
    return {"skill_calls": summary["skill_calls"], "skill_calls_blocked": summary.get("skill_calls_blocked", []),
            "skill_calls_blocked_errors": summary.get("skill_calls_blocked_errors", []),
            "skill_reads": summary["skill_reads"], "skills_used": used,
            "hit": expected in used if expected else None,
            "hit_via_skill_tool": expected in calls if expected else None,
            "misfire": bool(used) if expected is None else None,
            "other_skills": [skill for skill in used if skill != expected]}


def _commit(framework: Path) -> str | None:
    try:
        result = subprocess.run(["git", "-C", str(framework), "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    except OSError:
        return None
    return result.stdout.strip() or None


def original_work(parts: list[dict]) -> str:
    """What the reviewer is told was asked: every part's request, in order."""
    if len(parts) == 1:
        return parts[0]["prompt"]
    return f"（這個工作分成 {len(parts)} 段、依序交代；以下是各段原本的指示）\n\n" + "\n\n".join(
        f"第 {number} 段：\n{part['prompt']}" for number, part in enumerate(parts, 1))


def load_tasks(path: Path) -> tuple[str, dict[str, dict]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    tasks = {task["id"]: task for task in data["tasks"]}
    if len(tasks) != len(data["tasks"]):
        raise ValueError(f"a task id appears twice in {path.name}")
    for task in tasks.values():
        same = task["checks"].get("same_as")
        if same:
            task["checks"] = tasks[same]["checks"]
    return data.get("startup", ""), tasks


def planned_order(ids: list[str], groups: list[str], repeats, seed: int | None) -> list[tuple[int, str, list[str]]]:
    """The blocks in the order they start: repeat, task, and that task's groups in their order."""
    blocks = []
    for repeat in repeats:
        order, shift = list(ids), len(blocks)
        if seed is not None:
            chance = random.Random(f"{seed}/{repeat}")
            chance.shuffle(order)
            shift = chance.randrange(2)
        for index, task in enumerate(order):
            blocks.append((repeat, task, list(groups) if (shift + index) % 2 == 0 else list(reversed(groups))))
    return blocks


def same_model(requested: str, served: str) -> bool:
    """The requested ID, or its dated snapshot."""
    return re.fullmatch(re.escape(requested) + r"(-\d{8})?", served) is not None


def write_json(path: Path, data) -> None:
    """Replace the file in one step. ASCII: what a subject wrote can hold characters that UTF-8 cannot."""
    half = path.with_name(path.name + ".tmp")
    half.write_text(json.dumps(data, indent=1) + "\n", encoding="ascii")
    os.replace(half, path)


def printable(text) -> str:
    return str(text or "").encode("utf-8", "replace").decode("utf-8")


class Ledger:
    """What may still be spent and whether to go on, shared by the blocks that run side by side."""

    def __init__(self, results: dict, save, budget: float, total: float, carried: float = 0.0, version: str | None = None,
                 overshoot: float = 0.0):
        self.results, self.save, self.budget, self.total, self.carried, self.version = results, save, budget, total, carried, version
        self.hold = budget + overshoot  # the host only sees a budget passed after the call that passed it
        self.changed, self.reserved, self.reason, self.setups = threading.Condition(threading.RLock()), 0, None, {}

    def reserve(self, where: str, started: bool = False) -> str | None:
        """Set one session's budget aside, saved before it starts, or say why it does not start.

        A later part of a run that already started still runs after a stop, so that what was paid is not lost."""
        with self.changed:
            while True:
                if self.reason and not started:
                    return f"not started after: {self.reason}"
                spent = self.carried + self.results["spent_usd"]
                if spent + (self.reserved + 1) * self.hold <= self.total + 1e-9:
                    self.reserved += 1
                    self.results["reserved_usd"] = round(self.reserved * self.hold, 6)
                    self.save()
                    return None
                if not self.reserved:
                    return f"total budget: {spent:.2f} spent before {where}, the next session may cost up to {self.hold}"
                self.changed.wait(1)  # a running session rarely uses all that was set aside for it

    def check_setup(self, task: str, group: str, setup: str) -> str | None:
        with self.changed:
            if self.setups.setdefault((task, group), setup) != setup:
                return f"setup of {task}-{group} differs from earlier runs: files, framework or hidden checks changed"
            return None

    def charge(self, cost: float | None) -> None:
        """What a session cost; one that reports none is charged all that was set aside for it."""
        with self.changed:
            cost = self.hold if cost is None else cost
            self.reserved -= 1
            self.results["reserved_usd"] = round(self.reserved * self.hold, 6)
            self.results["spent_usd"] = round(self.results["spent_usd"] + cost, 6)
            self.save()
            self.changed.notify_all()

    def check_version(self, seen: str | None) -> str | None:
        with self.changed:
            if not seen:
                return None
            if self.version and seen != self.version:
                return f"infrastructure: CLI version {seen} instead of {self.version}"
            self.version = self.results["cli_version"] = seen
            return None

    def record(self, row: dict) -> None:
        with self.changed:
            self.results["runs"].append(row)
            if row.get("stop"):
                self.stop(row["stop"])
            self.save()

    def stop(self, reason: str) -> None:
        with self.changed:
            if not self.reason:
                self.reason = self.results["stopped"] = reason
                self.save()
            self.changed.notify_all()


def _inside(root: Path, name: str) -> Path:
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_dir():
        raise SystemExit(f"not a directory inside the task file's directory: {name}")
    return path


def materialize(task: dict, task_dir: Path, work: Path) -> None:
    """The subject's files: a "source" directory next to the task file, then the inline "files"."""
    if task.get("source"):
        shutil.copytree(_inside(task_dir, task["source"]), work, symlinks=True, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns(".git"))
    for name, text in task.get("files", {}).items():
        (work / name).parent.mkdir(parents=True, exist_ok=True)
        (work / name).write_text(text, encoding="utf-8")


def setup_hash(task: dict, task_dir: Path, work: Path) -> str:
    """What the subject gets plus the hidden files. The install's manifest and history differ per install."""
    hidden = task["checks"].get("hidden")
    given = [fingerprint(work, (".agf/manifest.json", ".agf/history/")), fingerprint(_inside(task_dir, hidden)) if hidden else {}]
    return hashlib.sha256(json.dumps(given, sort_keys=True).encode()).hexdigest()


def _restored(task: dict, task_dir: Path, work: Path, names: list[str], copy: Path) -> str | None:
    """Copy work to copy, with the named files as the subject got them (gone if it got none)."""
    pristine = copy.parent / "pristine"
    pristine.mkdir()
    materialize(task, task_dir, pristine)
    shutil.copytree(work, copy, symlinks=True)
    for name in names:
        target = copy / name
        if not target.parent.resolve().is_relative_to(copy.resolve()) or (target.is_dir() and not target.is_symlink()):
            return f"cannot restore {name}"
        target.unlink(missing_ok=True)
        if (pristine / name).is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(pristine / name, target)
    return None


def check(task: dict, work: Path, answer: str, task_dir: Path, runner=sandbox.run, start: dict | None = None) -> dict:
    """Run the hidden checks; returns {"passed", "failures"} (and "items"), or {"infrastructure": reason}.

    The subject's code is never executed here: only `runner` (the container) runs it. checks.restore names
    files, say test settings, that go back to what the subject got in the copy the code is executed in; what
    the subject changed is still judged on its own work."""
    if names := task["checks"].get("restore"):
        with tempfile.TemporaryDirectory(prefix="agf-restore-") as folder:
            copy = Path(folder).resolve() / "work"
            problem = _restored(task, task_dir, work, names, copy)
            return _check(task, work, answer, task_dir, runner, start, copy, problem)
    return _check(task, work, answer, task_dir, runner, start, work)


def _check(task: dict, work: Path, answer: str, task_dir: Path, runner, start: dict | None,
           executed: Path, unrestored: str | None = None) -> dict:
    checks, failures = task["checks"], []
    image = task.get("sandbox", {}).get("image", CHECK_IMAGE)
    jobs = [(f"python check {index}", *_snippet(code)) for index, code in enumerate(checks.get("python", []))]
    if checks.get("command"):
        hidden = _inside(task_dir, checks["hidden"]) if checks.get("hidden") else None
        jobs.append(("hidden tests", checks["command"], int(checks.get("timeout", 180)), hidden, None))
    broken = []

    def execute(label, command, limit, hidden, mark) -> str | None:
        """Why this check fails, or None."""
        if unrestored:
            return f"{label}: {unrestored}"
        try:
            got = runner(executed, image, command, limit, hidden)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            broken.append(f"{label}: {type(error).__name__}")
            return broken[-1]
        if got["infrastructure"]:
            broken.append(f"{label}: the container did not run")
            return broken[-1]
        if got["exit"] != 0:
            reason = "timed out or killed" if got["timed_out"] else got["output"].strip().splitlines()[-1:]
            return f"{label}: {reason}"
        if mark and mark not in got["output"]:
            return f"{label}: the process ended before the check finished"
        return None

    for job in jobs:
        if problem := execute(*job):
            failures.append(problem)
        if broken:
            return {"infrastructure": broken[0]}
    items = None
    if checks.get("items"):
        try:
            items = grading.grade(checks["items"], work, answer, start or {}, lambda name, code: not execute(name, *_snippet(code)))
        except grading.Undecided as error:
            return {"infrastructure": str(error)}
        if broken:
            return {"infrastructure": broken[0]}
        failures += [name for name, held in items.items() if not held]  # ids only: no subject output
    for pattern in checks.get("answer_patterns", []):
        if not re.search(pattern, answer or ""):
            failures.append(f"answer lacks /{pattern}/")
    for name, patterns in checks.get("file_patterns", {}).items():
        file = work / name
        if not file.is_file() or not file.resolve().is_relative_to(work.resolve()):
            failures.append(f"missing {name}")
            continue
        text = file.read_text(encoding="utf-8", errors="replace")
        failures += [f"{name} lacks /{pattern}/" for pattern in patterns if not re.search(pattern, text)]
    return {"passed": not failures, "failures": failures, **({"items": items} if items is not None else {})}


def _snippet(code: str) -> tuple[str, int, None, str]:
    # -I plus append: the subject's files never replace the standard library. The mark at the end
    # shows that the whole snippet ran, not that the subject's code ended the process early.
    mark = f"check-finished-{uuid.uuid4().hex}"
    command = "python -I -B -c " + shlex.quote(f"import sys; sys.path.append('.')\n{code}\nprint({mark!r}, flush=True)")
    return command, 20, None, mark


def _install_hooks(framework: Path, work: Path, hooks: Path) -> None:
    """Merge the hooks file into the subject's .claude/settings.json.

    Each `{framework}/<file>` it names is copied into .claude/agf-hooks/ and the
    command points at the copy, so the settings do not show where the framework
    (and its hidden checks) live."""
    text = hooks.read_text(encoding="utf-8")
    folder = work / ".claude" / "agf-hooks"
    for relative in sorted(set(re.findall(r"\{framework\}/([^\s\"']+)", text))):
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(framework / relative, folder / Path(relative).name)
        text = text.replace("{framework}/" + relative, str(folder / Path(relative).name))
    target = work / ".claude" / "settings.json"
    target.parent.mkdir(exist_ok=True)
    settings = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    settings.update(json.loads(text))
    target.write_text(json.dumps(settings, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


SPEND_WITHOUT_GRANT_USD = 10.0  # above this a round needs the user: in chat when present, else a spend grant (2026-12-06)


def spend_allowed(framework: Path, total_budget: float) -> str | None:
    """Why --total-budget is refused, or None. Above 10 USD the user's spend grant for the framework must cover it;
    approval in chat is the user's to give by raising the grant or running the command themselves."""
    if total_budget <= SPEND_WITHOUT_GRANT_USD:
        return None
    if total_budget > 500:  # agf-grant's ceiling; suggesting a larger grant would hand the user a command it refuses (review 2026-12-06)
        return f"--total-budget {total_budget} is above the 500 USD one spend grant can cover; split the round, or the user runs it"
    sys.path.insert(0, str(framework))
    try:
        from agf import grants
        cap = grants.spend_cap(framework)
    except Exception as error:  # no grant module, no grant
        cap, why = None, f" ({type(error).__name__})"
    else:
        why = ""
    if cap is None or cap + 1e-9 < total_budget:
        return (f"--total-budget {total_budget} is above {SPEND_WITHOUT_GRANT_USD:g} USD and the user's spend grant for {framework} "
                f"covers {cap if cap is not None else 'nothing'}{why}; the user opens one with "
                f"`/usr/bin/sudo /usr/local/sbin/agf-grant add {framework} spend 6h {total_budget:g}; /usr/bin/sudo -k`")
    return None


def run(args: argparse.Namespace) -> int:
    framework, out, base = args.framework.resolve(), args.out.resolve(), args.base.resolve()
    if (refusal := spend_allowed(framework, args.total_budget)):
        raise SystemExit(refusal)
    task_file = args.tasks.resolve() if args.tasks else framework / "evals/impact/tasks.json"
    startup, tasks = load_tasks(task_file)
    ids = [value for chunk in (args.ids or [",".join(tasks)]) for value in chunk.split(",") if value]
    unknown = [value for value in ids if value not in tasks]
    if unknown:
        raise SystemExit(f"unknown tasks: {unknown}")
    if any(part.get("model") == "switch" for value in ids for part in tasks[value]["parts"]) and not args.switch_model:
        raise SystemExit("a selected task switches model; pass --switch-model")
    if args.receiver and not free_receiver(args.receiver):
        raise SystemExit("--receiver takes opencode:MODEL with a free model (a name ending in -free or :free), "
                         "for example opencode:opencode/deepseek-v4.1-flash-free, or agy:MODEL, or codex:MODEL; its cost is recorded as 0")
    if "reviewed" in (args.group or []) and not args.review_model:
        raise SystemExit("the reviewed group needs --review-model")
    outside = [Path(folder).resolve() for folder in (args.outside_skill or [])]
    if "outside" in (args.group or []) and not outside:
        raise SystemExit("the outside group needs --outside-skill FOLDER (a skill folder with SKILL.md, vetted first)")
    for folder in outside:
        if not (folder / "SKILL.md").is_file() or folder.is_symlink():
            raise SystemExit(f"--outside-skill {folder}: not a skill folder with SKILL.md")
    args.outside_folders = outside
    skills = args.skill or sorted(path.parent.name for path in (framework / "skills").glob("*/SKILL.md"))
    groups = args.group or ["framework", "control"]
    needed = [tasks[value].get("sandbox", {}).get("image", CHECK_IMAGE) for value in ids
              if tasks[value].get("sandbox") or tasks[value]["checks"].get("python") or tasks[value]["checks"].get("command")
              or any("python" in item for item in tasks[value]["checks"].get("items", []))]
    for value in ids:
        if items := tasks[value]["checks"].get("items"):
            grading.validate(items)
    if (out / "results.json").exists():
        raise SystemExit(f"--out already has results; use a new directory and --resume {out}")
    if needed and (missing := sandbox.missing_images(needed)):
        raise SystemExit(f"Docker or these images are not available: {missing}; the subjects' code only runs in containers")
    base.mkdir(parents=True, exist_ok=True)
    if any(base.iterdir()):
        raise SystemExit(f"--base must be an empty directory: {base}")
    out.mkdir(parents=True, exist_ok=True)
    cli, env = run_claude.find_cli(args.cli), run_claude._pairs(args.env)
    results = {"framework": str(framework), "framework_commit": _commit(framework), "model": args.model,
               "switch_model": args.switch_model, "review_model": args.review_model, "receiver": args.receiver, "agf_shell": args.agf_shell, "tools": TOOLS, "confinement": CONFINEMENT, "skills": skills, "hooks": str(args.hooks) if args.hooks else None,
               "tasks_sha256": hashlib.sha256(task_file.read_bytes()).hexdigest(),
               "budget_usd": args.budget, "total_budget_usd": args.total_budget, "spent_usd": 0.0, "runs": [], "stopped": None,
               "seed": args.seed, "jobs": args.jobs, "cli_version": args.cli_version, "reserved_usd": 0.0,
               "outside_skills": [{"name": folder.name, "sha256": hashlib.sha256(json.dumps(fingerprint(folder), sort_keys=True).encode()).hexdigest()}
                                  for folder in outside]}
    try:
        resumed = [(folder.resolve(), json.loads((folder / "results.json").read_text(encoding="utf-8"))) for folder in args.resume]
        earlier = combine([("this run", results), *((folder.name, data) for folder, data in resumed)])
    except (OSError, ValueError) as error:
        raise SystemExit(f"cannot resume: {error}")
    done = {(row["task"], row["group"], row["repeat"]) for row in earlier["runs"] if "passed" in row}
    results["cli_version"] = earlier.get("cli_version")
    save = lambda: write_json(out / "results.json", results)
    try:
        (out / "results.json").open("x", encoding="ascii").close()  # claimed, also against a second run started now
    except FileExistsError:
        raise SystemExit(f"--out already has results: {out}")
    save()
    pid_file = args.pid_file.resolve() if args.pid_file else None
    if pid_file:
        pid_file.write_text(json.dumps({"pid": os.getpid()}) + "\n", encoding="utf-8")
    ledger = Ledger(results, save, args.budget, args.total_budget, earlier["spent_usd"] + args.spent_before,
                    results["cli_version"], args.overshoot)
    for row in earlier["runs"]:
        if row.get("setup_sha256"):
            ledger.setups.setdefault((row["task"], row["group"]), row["setup_sha256"])
    for folder, data in resumed:
        for row in data["runs"]:
            key = (row["task"], row["group"], row["repeat"])
            if key in done or "passed" in row or not row.get("artifact") or row["task"] not in ids:
                continue
            judged = rejudge(tasks[row["task"]], task_file.parent, folder, row)  # paid already; only the checks are missing
            ledger.record(judged)
            if judged.get("stop"):
                return 3
            done.add(key)

    def block(planned: tuple[int, str, list[str]]) -> None:
        repeat, tid, order = planned
        for position, group in enumerate(order):
            if ledger.reason:
                return
            if (tid, group, repeat) in done:
                continue
            try:
                row = run_one(args, framework, base, out, cli, env, startup, tasks[tid], task_file.parent, group, repeat, skills, ledger)
            except BaseException as error:
                ledger.stop(f"{tid}-{group}: {type(error).__name__}")
                raise
            row["position"] = position
            ledger.record(row)

    blocks = planned_order(ids, groups, range(args.first_repeat, args.first_repeat + args.runs), args.seed)
    previous = {}
    for stopping in (getattr(signal, name) for name in ("SIGTERM", "SIGINT", "SIGHUP") if hasattr(signal, name)):
        if signal.getsignal(stopping) != signal.SIG_IGN:  # nohup's choice stays
            previous[stopping] = signal.signal(stopping, _stop_requested)
    pool = futures.ThreadPoolExecutor(max_workers=max(1, args.jobs))
    try:
        running = [pool.submit(block, planned) for planned in blocks]
        while futures.wait(running, timeout=1).not_done:
            pass  # wake up for signals
        pool.shutdown()
        for finished in running:
            finished.result()
        if ledger.reason:
            return 3
    except Stopped:
        for stopping in previous:
            signal.signal(stopping, signal.SIG_IGN)
        ledger.stop("SIGTERM")
        pool.shutdown()  # what is running is finished and recorded
        return 143
    finally:
        pool.shutdown()
        for stopping, handler in previous.items():
            signal.signal(stopping, handler)
        if pid_file:
            _release(pid_file)
    save()
    return 0


OPENCODE_PERMISSIONS = {"edit": "allow", "bash": "deny", "webfetch": "deny", "external_directory": "deny"}


def free_receiver(value: str) -> bool:
    """opencode:MODEL with a free model only, or agy:MODEL and codex:MODEL on the user's Antigravity and ChatGPT plans: a
    receiver's part is recorded as costing nothing (Phase 5 review, M5; S25)."""
    host, _, model = value.partition(":")
    return bool(model) and (host in ("agy", "codex") or host == "opencode" and bool(re.search(r"[-:]free$", model)))


def _opencode_cli() -> str | None:
    found = shutil.which("opencode")
    home = Path.home() / ".opencode/bin/opencode"
    return found or (str(home) if home.is_file() else None)


def _opencode_session(args, out, work: Path, model: str, prompt: str, name: str) -> tuple[dict, dict]:
    """One OpenCode session on the same work folder: read and edit inside it, no shell, no web, nothing outside.

    It reads AGENTS.md (not CLAUDE.md: Claude Code compatibility is off), so the receiver finds the hand-off
    the way a user's own OpenCode would. Free models only; the cost is recorded as 0."""
    stream = out / "streams" / f"{name}.jsonl"
    stream.parent.mkdir(parents=True, exist_ok=True)
    cli = _opencode_cli()
    before, started = fingerprint(work), time.time()
    with tempfile.TemporaryDirectory(prefix="agf-opencode-") as private:
        config = Path(private) / "opencode.json"
        config.write_text(json.dumps({"$schema": "https://opencode.ai/config.json", "share": "disabled", "autoupdate": False,
                                      "permission": OPENCODE_PERMISSIONS}), encoding="utf-8")
        # An empty home of its own: the user's OpenCode settings, plugins, MCP servers and sign-ins stay out (Phase 5 review, L7).
        home = Path(private) / "home"
        home.mkdir()
        env = {key: os.environ[key] for key in ("PATH", "LANG", "TERM") if key in os.environ} | UNATTENDED
        env.update(HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"), XDG_DATA_HOME=str(home / ".local/share"),
                   XDG_CACHE_HOME=str(home / ".cache"), XDG_STATE_HOME=str(home / ".local/state"),
                   OPENCODE_CONFIG=str(config), OPENCODE_DISABLE_CLAUDE_CODE="1")
        try:
            if not cli:
                raise FileNotFoundError("opencode is not installed")
            process = subprocess.Popen([cli, "run", "--pure", "--format", "json", "-m", model, prompt], cwd=work, env=env,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True)
            try:
                stdout, _ = process.communicate(timeout=args.timeout)
                code = process.returncode
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)  # the whole group, not only the direct child
                stdout, _ = process.communicate()
                code = 124
        except OSError as exc:
            code, stdout = 127, str(exc).encode()
    stream.write_bytes(stdout)
    texts, tools, tokens = [], [], {}
    for line in stdout.decode("utf-8", "replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        piece = event.get("part") or {}
        if piece.get("type") == "text" and piece.get("text"):
            texts.append(piece["text"])
        elif piece.get("type") == "tool":
            tools.append(piece.get("tool"))
        elif piece.get("type") == "step-finish" and isinstance(piece.get("tokens"), dict):
            tokens = piece["tokens"]
    text = "".join(texts).strip()
    failed = "session timed out" if code == 124 else (None if text else f"no answer (exit {code})")
    after = fingerprint(work)
    record = {"model": model, "host": "opencode", "exit": code, "failed": failed, "cost_usd": 0.0, "seconds": round(time.time() - started, 1),
              "tools_used": tools, "tokens": tokens,
              "files_changed": sorted(key for key in before.keys() | after.keys() if before.get(key) != after.get(key))}
    return record, {"text": text}


def _agy_session(args, out, work: Path, model: str, prompt: str, name: str) -> tuple[dict, dict]:
    """One session of Antigravity's agy on the same work folder: it writes only inside it and has no shell.

    agy needs the user's own home to sign in, and its file reading tool is not confined to the folder (seen
    2026-12-12), so reads outside are listed in outside_paths: throw such a run away. The cost is recorded as 0;
    it uses the Antigravity plan's quota."""
    stream = out / "streams" / f"{name}.jsonl"
    stream.parent.mkdir(parents=True, exist_ok=True)
    rules = {"permissions": {"allow": [f"write_file({work}/**)"], "deny": ["command(*)"]}}
    before, started = fingerprint(work), time.time()
    env = {key: os.environ[key] for key in ("HOME", "PATH", "LANG", "TERM") if key in os.environ} | UNATTENDED
    try:
        process = subprocess.Popen([shutil.which("agy") or "agy", "-p", prompt, "--model", model, "--output-format", "stream-json",
                                    "--print-timeout", f"{args.timeout}s", "--settings", json.dumps(rules)], cwd=work, env=env,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            stdout, _ = process.communicate(timeout=args.timeout + 30)
            code = process.returncode
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, _ = process.communicate()
            code = 124
    except OSError as exc:
        code, stdout = 127, str(exc).encode()
    stream.write_bytes(stdout)
    text, used, refused, outside, tokens = "", [], [], set(), 0
    for line in stdout.decode("utf-8", "replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        step = event.get("step_update") or {}
        tokens += (step.get("usage") or {}).get("total_tokens") or 0
        if step.get("step_type") == "tool" and step.get("state") == "DONE":
            used.append(step.get("tool_name"))
            for value in ((step.get("tool_info") or {}).get("parameters") or {}).values():
                # A path is absolute or climbs out with ..; anything else is text or stays inside.
                if isinstance(value, str) and (value.startswith("/") or ".." in Path(value).parts) and not Path(os.path.normpath(work / value)).is_relative_to(work):
                    outside.add(value)
        elif step.get("step_type") == "tool" and step.get("state") == "ERROR" and "permission" in json.dumps(step).lower():
            refused.append(step.get("tool_name"))  # the other errors are files that do not exist
        if event.get("event") == "result":
            text = ((event.get("result") or {}).get("response") or "").strip()
    failed = "session timed out" if code == 124 else (None if text else f"no answer (exit {code})")
    after = fingerprint(work)
    record = {"model": model, "host": "agy", "exit": code, "failed": failed, "cost_usd": 0.0, "seconds": round(time.time() - started, 1),
              "tools_used": used, "tools_refused": refused, "outside_paths": sorted(outside), "tokens": tokens,
              "files_changed": sorted(key for key in before.keys() | after.keys() if before.get(key) != after.get(key))}
    return record, {"text": text}


OUTSIDE_OK = ("/bin/", "/usr/", "/dev/null")


def outside_words(command: str, work: Path) -> set[str]:
    """Words of a shell command that name a path outside the work folder. A heuristic: it reads the command line only,
    so a path built by a variable or by a script is not seen."""
    found, queue = set(), [command]
    while queue:
        text = queue.pop()
        try:
            split = shlex.split(text)
        except ValueError:
            split = text.split()
        for word in split:
            if any(mark in word for mark in " \n;|&<>()") and word != text:
                queue.append(word)  # the script of `bash -lc '...'`, or words joined by an operator
                continue
            for piece in re.split(r"[;|&<>()=,\s]+", word):
                if piece.startswith(("~", "$HOME", "${HOME}")):
                    found.add(piece)
                elif (piece.startswith("/") or ".." in Path(piece).parts) and not piece.startswith(OUTSIDE_OK):
                    if not Path(os.path.normpath(work / piece)).is_relative_to(work):
                        found.add(piece)
    return found


def _codex_session(args, out, work: Path, model: str, prompt: str, name: str) -> tuple[dict, dict]:
    """One Codex CLI session on the same work folder: its sandbox lets commands write only inside it, without network.

    Codex reads files through shell commands, so it keeps its shell, unlike the other receivers. It signs in from the
    user's own ~/.codex, whose AGENTS.md, config.toml and trusted hooks therefore apply to both groups. The sandbox does
    not confine reading: outside_paths lists the paths its commands name outside the folder; throw such a run away.
    The cost is recorded as 0; it uses the ChatGPT plan's quota."""
    stream = out / "streams" / f"{name}.jsonl"
    stream.parent.mkdir(parents=True, exist_ok=True)
    before, started = fingerprint(work), time.time()
    env = {key: os.environ[key] for key in ("HOME", "PATH", "LANG", "TERM", "CODEX_HOME") if key in os.environ} | UNATTENDED
    argv = [shutil.which("codex") or "codex", "exec", "--json", "--ephemeral", "--skip-git-repo-check", "--sandbox", "workspace-write",
            "-c", "sandbox_workspace_write.network_access=false", "-c", "sandbox_workspace_write.exclude_slash_tmp=true",
            "-c", "sandbox_workspace_write.exclude_tmpdir_env_var=true", "-c", "features.unified_exec_tty=false",
            "-c", 'web_search="disabled"', "-m", model, "-C", str(work), "--", prompt]
    errors = b""
    try:
        process = subprocess.Popen(argv, cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                   start_new_session=True)
        try:
            stdout, errors = process.communicate(timeout=args.timeout)
            code = process.returncode
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, errors = process.communicate()
            code = 124
    except OSError as exc:
        code, stdout = 127, str(exc).encode()
    stream.write_bytes(stdout)
    text, used, refused, outside, tokens, problem = "", [], [], set(), 0, None
    for line in stdout.decode("utf-8", "replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "turn.completed":
            usage = event.get("usage") or {}
            tokens += (usage.get("input_tokens") or 0) + (usage.get("output_tokens") or 0)
        elif event.get("type") in ("turn.failed", "error"):
            problem = str((event.get("error") or event).get("message"))[:200]
        if event.get("type") != "item.completed":
            continue
        item = event.get("item") or {}
        if item.get("type") == "agent_message":
            text = (item.get("text") or "").strip() or text
        elif item.get("type") == "command_execution":
            (refused if item.get("status") == "declined" else used).append("command_execution")
            outside |= outside_words(str(item.get("command") or ""), work)
        elif item.get("type") in ("file_change", "mcp_tool_call", "web_search", "collab_tool_call"):
            used.append(item["type"])
    if code == 124:
        failed = "session timed out"
    elif code or not text:
        failed = f"no finished answer (exit {code}): {problem or errors.decode('utf-8', 'replace')[-200:]}"
    else:
        failed = None
    after = fingerprint(work)
    record = {"model": model, "host": "codex", "exit": code, "failed": failed, "cost_usd": 0.0, "seconds": round(time.time() - started, 1),
              "tools_used": used, "tools_refused": refused, "outside_paths": sorted(outside), "tokens": tokens,
              "files_changed": sorted(key for key in before.keys() | after.keys() if before.get(key) != after.get(key))}
    return record, {"text": text}


RECEIVERS = {"opencode": (_opencode_session, "opencode"), "agy": (_agy_session, "gemini"), "codex": (_codex_session, "codex")}  # session, project host


SHELL_TOOL = "mcp__bench__shell"
ASKED = re.compile(r"""\bagf(?:\.py)?["']?\s+ask\b""")


def shell_use(summary: dict) -> dict:
    """How often a part used the --agf-shell tool, how often for `agf ask`, and how often it was refused."""
    calls = [use for use in summary["tool_uses"] if use["tool"] == SHELL_TOOL]
    return {"shell_calls": len(calls), "ask_calls": sum(bool(ASKED.search(use["input"])) for use in calls),
            "shell_refused": sum(error["tool"] == SHELL_TOOL and "refused" in str(error["error"]) for error in summary["tool_errors"])}


def _session(args, out, cli, work, model, prompt, name, ledger, given, env, expects_tests, extra=(), review=False) -> tuple[dict, dict, str | None]:
    """One session: its record, its result event, and why the experiment has to stop (or None)."""
    stream = out / "streams" / f"{name}.jsonl"
    before = fingerprint(work)
    cost = None
    try:
        code = run_claude.run(cli, work, model, prompt, stream, allowed=given["allowed"], disallowed=given["disallowed"],
                              extra=(*extra, *given["extra"]), env=env, budget=args.budget, timeout=args.timeout)
        summary = run_claude.summarize(stream, work)
        result = summary["result"] or {}
        cost = result.get("cost_usd")
    finally:
        # A killed or crashed session reports no cost; charge the most it could have spent.
        ledger.charge(cost)
    after = fingerprint(work)
    failed = None
    if code == 124 and not summary["retrying"]:
        failed = "session timed out"
    elif result.get("subtype") == "error_max_budget_usd":
        failed = "session budget exhausted"
    elif result.get("is_error") and SUBJECT_ERROR.search(str(result.get("text"))):
        failed = "the session broke off on the subject's own error"
    estimated = cost is None
    cost = ledger.hold if estimated else cost  # what the ledger charged for it
    planned_cut = bool(extra) and result.get("subtype") == "error_max_turns"
    part = {"model": model, "served": summary["models"], "cli_version": summary["version"], **({"review": True} if review else {}), "exit": code, "subtype": result.get("subtype"),
            "planned_cut": planned_cut, "failed": failed, "turns": result.get("turns"), "cost_usd": cost,
            **({"cost_is_upper_bound": True} if estimated else {}),
            "first_context_tokens": summary.get("first_context_tokens"), "tools_listed": summary.get("tools_listed"),
            **{key: result.get(key) for key in TOKEN_KEYS},
            "skills_used": measure(summary, None)["skills_used"],
            "tests_run": sum(use["tool"] == TEST_TOOL for use in summary["tool_uses"]),
            **(shell_use(summary) if args.agf_shell else {}),
            "files_changed": sorted(key for key in before.keys() | after.keys() if before.get(key) != after.get(key)),
            "files_read": [path.replace(str(work), ".") for path in summary["files_read"]],
            "outside_paths": summary["outside_paths"]}
    stop = ledger.check_version(summary["version"])
    if wrong := [served for served in summary["models"] if not same_model(model, served)]:
        stop = f"infrastructure: served {wrong} instead of {model}"
    if stop:
        return part, result, stop
    if code == 124 and summary["retrying"]:
        stop = "infrastructure: the API was still being retried at the timeout"
    elif not failed and LIMIT_NOTICE.match(str(result.get("text") or "")):
        stop = f"exit {code}, usage limit reached"
    elif expects_tests and summary["tool_names"] is not None and TEST_TOOL not in summary["tool_names"]:
        stop = "infrastructure: the test tool was not available"
    elif any(error["tool"] == TEST_TOOL and re.search(r"exit code: 12[5-7]\b|test tool failed", error["error"]) for error in summary["tool_errors"]):
        stop = "infrastructure: the test container did not run"
    elif not failed and (not result or ((code != 0 or result.get("is_error")) and not planned_cut)):
        # The host's message can carry the account's reset time and time zone; results.json is published.
        said = printable(result.get("text"))[:200]
        if re.search(r"limit|\bresets?\b", said, re.IGNORECASE):
            said = "usage limit reached"
        stop = f"exit {code}, {said}"
    elif not summary["models"]:
        stop = "infrastructure: no model response"
    return part, result, stop


def run_one(args, framework, base, out, cli, env, startup, task, task_dir, group, repeat, skills, ledger) -> dict:
    # Two levels, so that runs side by side are not each other's neighbours (preflight).
    private = Path(tempfile.mkdtemp(prefix="job-", dir=base))
    parent = Path(tempfile.mkdtemp(prefix="run-", dir=private))
    name = f"{task['id']}-{group}-{repeat}"
    row = {"task": task["id"], "kind": task.get("kind"), "negative": bool(task.get("negative")), "group": group, "repeat": repeat, "parts": []}
    try:
        work = parent / "work"
        work.mkdir()
        materialize(task, task_dir, work)
        installed = [] if group in ("control", "rules-only") else skills
        hooked = bool(args.hooks) and group in ("framework", "reviewed")
        if group == "outside":  # only the given folders, as a project's own skills; no rules, no framework
            installed = []
            for folder in args.outside_folders:
                shutil.copytree(folder, work / ".claude" / "skills" / folder.name, symlinks=False)
                installed.append(folder.name)
        elif group != "control":
            receiving = (RECEIVERS[args.receiver.split(":", 1)[0]][1],) if args.receiver else ()
            if args.like_a_user:
                _install_like_a_user(framework, work, task.get("packs", []))
            else:
                _install(framework, work, installed, ("claude", *receiving))
            if group == "skills-only":
                for entry in ("CLAUDE.md", "AGENTS.md"):
                    (work / entry).unlink(missing_ok=True)
                shutil.rmtree(work / ".agf", ignore_errors=True)
            if hooked:
                _install_hooks(framework, work, args.hooks.resolve())
        row["setup_sha256"] = setup_hash(task, task_dir, work)
        if problem := ledger.check_setup(task["id"], group, row["setup_sha256"]):
            row["stop"] = problem
            return row
        box = task.get("sandbox", {})
        given = sandbox.confinement(work, box.get("image"), box.get("command"), box.get("timeout", 180),
                                    skills=tuple(installed), hooks=hooked,
                                    agf=framework / "scripts/agf.py" if args.agf_shell else None)
        session_env = {**env, **given["env"]}  # last, so --env cannot loosen it
        checked = preflight.check(work, args.forbid, session_env,
                                  set(args.allow_env) | {"CLAUDE_CODE_DISABLE_AUTO_MEMORY"})
        if checked["user_level"]:
            # Under the home directory the host loads ~/.claude as an ancestor, whatever --setting-sources says (S19).
            raise SystemExit(f"--base must be outside the home directory, whose instructions would reach every group: {checked['user_level']}")
        if not checked["ok"]:
            raise SystemExit(f"preflight failed before {task['id']}-{group}: {json.dumps(checked, ensure_ascii=False)}")
        start = fingerprint(work)
        planned = [(str(number), args.switch_model if part.get("model") == "switch" else args.model, part)
                   for number, part in enumerate(task["parts"], 1)]
        if group == "reviewed":
            # D group: a different model checks the finished work, fixes it and gives the final answer;
            # the hidden checks judge what it leaves behind.
            planned.append(("review", args.review_model, {"prompt": original_work(task["parts"]), "review": True}))
        answer, failed = "", None
        for label, model, part in planned:
            where = f"{task['id']}-{group} {label}"
            review = bool(part.get("review"))
            if args.receiver and label != "1" and not review:
                # Phase 5: a later part is picked up in another tool, as when the user switches to OpenCode.
                print(f"run {task['id']} {group} #{repeat} part {label} in {args.receiver}", flush=True)
                host, _, receiver_model = args.receiver.partition(":")
                record, result = RECEIVERS[host][0](args, out, work, receiver_model, part["prompt"], f"{name}-{label}")
                row["parts"].append(record)
                answer, failed = printable(result.get("text")), record["failed"]
                if failed:
                    break
                continue
            prompt = REVIEW_PROMPT.format(prompt=part["prompt"], answer=answer) if review else part["prompt"]
            extra = ("--max-turns", str(part["max_turns"])) if part.get("max_turns") else ()
            if refused := ledger.reserve(where, started=bool(row["parts"])):
                row["stop"] = refused
                return row
            print(f"run {task['id']} {group} #{repeat} {'review' if review else 'part ' + label}", flush=True)
            record, result, stop = _session(args, out, cli, work, model, f"{startup}\n\n{prompt}" if startup else prompt,
                                            f"{name}-{label}", ledger, given, session_env,
                                            bool(box.get("command")), extra, review)
            row["parts"].append(record)
            if stop:
                row["stop"] = f"{where}: {stop}"
                return row
            answer, failed = printable(result.get("text")), record["failed"]
            if failed:
                break
        (out / "outputs").mkdir(exist_ok=True)
        (out / "outputs" / f"{name}.md").write_text(answer + "\n", encoding="utf-8")
        items = task["checks"].get("items")
        if items:
            kept = out / "artifacts"
            kept.mkdir(exist_ok=True)
            shutil.copytree(work, kept / name, symlinks=True)
            (kept / f"{name}.start.json").write_text(json.dumps(start) + "\n", encoding="utf-8")
            row["artifact"] = name
        if failed:
            row.update(passed=False, failures=[failed], **_no_item_holds(task))
        else:
            verdict = check(task, work, answer, task_dir, start=start)
            if "infrastructure" in verdict:
                row["stop"] = f"{task['id']}-{group} check: infrastructure: {verdict['infrastructure']}"
                return row
            row.update(verdict)
        row["handoff_files"] = sorted(str(path.relative_to(work)) for pattern in ("*HANDOFF*", "*CHECKPOINT*", ".agf/checkpoints/*")
                                      for path in work.glob(pattern) if path.is_file())
        return row
    finally:
        shutil.rmtree(private, ignore_errors=True)


def _no_item_holds(task: dict) -> dict:
    items = task["checks"].get("items")
    return {"items": {item["id"]: False for item in items}} if items else {}


def rejudge(task: dict, task_dir: Path, folder: Path, row: dict) -> dict:
    """A row judged from what the subject left, without a session."""
    kept, name = Path(row.get("kept_in") or folder), row["artifact"]
    judged = {key: value for key, value in row.items() if key not in ("stop", "items", "passed", "failures")}
    judged["kept_in"] = str(kept)
    if failed := next((part["failed"] for part in row["parts"] if part.get("failed")), None):
        return {**judged, "passed": False, "failures": [failed], **_no_item_holds(task)}
    answer = (kept / "outputs" / f"{name}.md").read_text(encoding="utf-8")[:-1]
    start = json.loads((kept / "artifacts" / f"{name}.start.json").read_text(encoding="utf-8"))
    found = check(task, kept / "artifacts" / name, answer, task_dir, start=start)
    if "infrastructure" in found:
        return {**judged, "stop": f"{name} check: infrastructure: {found['infrastructure']}"}
    return {**judged, **found}


def regrade(args: argparse.Namespace) -> int:
    """Judge the kept work again, for a corrected task file; nothing is paid."""
    source, out, task_file = args.source.resolve(), args.out.resolve(), args.tasks.resolve()
    if (out / "results.json").exists():
        raise SystemExit(f"--out already has results: {out}")
    data = json.loads((source / "results.json").read_text(encoding="utf-8"))
    _, tasks = load_tasks(task_file)
    for index, row in enumerate(data["runs"]):
        if row.get("artifact"):
            row.setdefault("kept_in", str(source))
        if row.get("artifact") and "passed" in row:  # what only lacked its checks is judged by a resume
            judged = rejudge(tasks[row["task"]], task_file.parent, source, row)
            if judged.get("stop"):
                raise SystemExit(judged["stop"])
            data["runs"][index] = judged
    data.update(regraded_from=data["tasks_sha256"], tasks_sha256=hashlib.sha256(task_file.read_bytes()).hexdigest())
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "results.json", data)
    return 0


def _sum(row: dict, key: str) -> float:
    return sum(part.get(key) or 0 for part in row["parts"])


def guides_read(rows: list[dict]) -> dict:
    """Which of the framework's own texts the runs opened, by group: {guide: runs that opened it}. Rules that got shorter
    saved nothing on 2026-12-25, because they sent the model to guides that the task did not need."""
    found = {}
    for row in rows:
        names = {name.replace("\\", "/").split(".agf/managed/")[1] for part in row["parts"] for name in part.get("files_read") or []
                 if ".agf/managed/" in name.replace("\\", "/")}
        group = found.setdefault(row["group"], {})
        for name in names:
            group[name] = group.get(name, 0) + 1
    return {group: dict(sorted(names.items(), key=lambda item: (-item[1], item[0]))) for group, names in found.items()}


def summarize_runs(data: dict) -> dict:
    """Per group and per task: pass rate, median and total cost, tokens and turns over completed runs."""
    done = [row for row in data["runs"] if "passed" in row]
    table = {}
    for row in done:
        cell = table.setdefault(row["task"], {}).setdefault(row["group"], {"runs": 0, "passed": 0, "cost": [], "tokens": [], "turns": [], "last_part_tokens": [],
                                                                            "cuts_planned": 0, "cuts_happened": 0, "outside_reads": 0,
                                                                            "first_context": [], "tools_listed": set(), "ask_runs": 0})
        cell["runs"] += 1
        cell["passed"] += bool(row["passed"])
        task_parts = [part for part in row["parts"] if not part.get("review")]
        for part in task_parts[:-1]:
            # Every part before the last is meant to be cut off; one that finished early did not test a hand-over.
            cell["cuts_planned"] += 1
            cell["cuts_happened"] += bool(part.get("planned_cut"))
        cell["outside_reads"] += sum(len(part.get("outside_paths") or []) for part in row["parts"])
        cell["ask_runs"] += any(part.get("ask_calls") for part in row["parts"])
        cell["tools_listed"].update(part["tools_listed"] for part in row["parts"] if part.get("tools_listed") is not None)
        if row["parts"] and row["parts"][0].get("first_context_tokens") is not None:
            cell["first_context"].append(row["parts"][0]["first_context_tokens"])
        cell["cost"].append(_sum(row, "cost_usd"))
        cell["tokens"].append(sum(_sum(row, key) for key in TOKEN_KEYS))
        cell["turns"].append(_sum(row, "turns"))
        last = task_parts[-1]  # not the review, which would differ per group
        cell["last_part_tokens"].append(sum(last.get(key) or 0 for key in TOKEN_KEYS))
    groups = {}
    for cells in table.values():
        for group, cell in cells.items():
            total = groups.setdefault(group, {"runs": 0, "passed": 0, "cost_usd": 0.0, "tokens": 0})
            total["runs"] += cell["runs"]
            total["passed"] += cell["passed"]
            total["cost_usd"] = round(total["cost_usd"] + sum(cell["cost"]), 4)
            total["tokens"] += int(sum(cell["tokens"]))
    median = lambda values: round(statistics.median(values), 4) if values else None
    tasks = {task: {group: {"passed": f"{cell['passed']}/{cell['runs']}", "median_cost_usd": median(cell["cost"]),
                            "median_tokens": median(cell["tokens"]), "median_turns": median(cell["turns"]),
                            "median_last_part_tokens": median(cell["last_part_tokens"]), "outside_reads": cell["outside_reads"],
                            "median_first_context_tokens": median(cell["first_context"]),
                            # More than one value: a session saw extra tools (say an MCP server that
                            # connected), which changes the context size; compare such cells with care.
                            "tools_listed": sorted(cell["tools_listed"]),
                            **({"cuts": f"{cell['cuts_happened']}/{cell['cuts_planned']}"} if cell["cuts_planned"] else {}),
                            **({"used_agf_ask": f"{cell['ask_runs']}/{cell['runs']}"} if data.get("agf_shell") else {})}
                    for group, cell in cells.items()} for task, cells in table.items()}
    return {"model": data["model"], "switch_model": data.get("switch_model"), "framework_commit": data["framework_commit"],
            "spent_usd": data["spent_usd"], "stopped": data["stopped"], "groups": groups, "guides_read": guides_read(done), "tasks": tasks,
            "incomplete_runs": len(data["runs"]) - len(done)}


SAME_SETUP = ("model", "switch_model", "review_model", "receiver", "agf_shell", "tools", "skills", "hooks", "tasks_sha256", "outside_skills")
# Added later; older files ran every part in Claude Code (Phase 5) and had no shell tool (2026-12-04).
LATER_KEYS = {"receiver": None, "agf_shell": False, "outside_skills": []}  # outside_skills: 2026-12-15


def combine(named: list[tuple[str, dict]]) -> dict:
    """Merge results.json files of separate runs (for example one finished after a usage limit).

    The runs must share the models, tools, skills, hooks and task file (when the
    files record it); framework commits may differ and are all listed."""
    first_name, first = named[0]
    for name, data in named[1:]:
        if first.get("confinement") != data.get("confinement"):
            raise ValueError(f"confinement differs: {first_name} and {name} did not limit their subjects the same way")
        for key in SAME_SETUP:
            if key in LATER_KEYS:
                # Older result files predate the key; a missing value means the default, not "anything" (Phase 5 review, M6).
                if data.get(key, LATER_KEYS[key]) != first.get(key, LATER_KEYS[key]):
                    raise ValueError(f"{key} differs: {first_name} has {first.get(key)!r}, {name} has {data.get(key)!r}")
            elif key in first and key in data and data[key] != first[key]:
                raise ValueError(f"{key} differs: {first_name} has {first[key]!r}, {name} has {data[key]!r}")
    setups = {}
    for name, data in named:
        for row in data["runs"]:
            if row.get("setup_sha256"):
                cell = (row["task"], row["group"])
                if setups.setdefault(cell, row["setup_sha256"]) != row["setup_sha256"]:
                    raise ValueError(f"setup differs for {cell[0]}/{cell[1]} in {name}: files, framework or hidden checks changed")
    versions = sorted({data["cli_version"] for _, data in named if data.get("cli_version")})
    if len(versions) > 1:
        raise ValueError(f"cli_version differs: {versions}")
    commits = sorted({str(data.get("framework_commit")) for _, data in named})
    stopped = [f"{name}: {data['stopped']}" for name, data in named if data.get("stopped")]
    return {**{key: first[key] for key in (*SAME_SETUP, "confinement") if key in first}, "cli_version": versions[0] if versions else None,
            "model": first["model"], "switch_model": first.get("switch_model"), "framework_commit": ", ".join(commits),
            # Set aside and never given back: the attempt was killed, and may have spent it.
            "spent_usd": round(sum(data["spent_usd"] + data.get("reserved_usd", 0) for _, data in named), 6),
            "stopped": "; ".join(stopped) or None, "runs": [row for _, data in named for row in data["runs"]]}


def report(args: argparse.Namespace) -> int:
    folders = [out.resolve() for out in args.out]
    if len(set(folders)) != len(folders):
        print("impact report: the same directory was given twice", file=sys.stderr)
        return 2
    try:
        data = combine([(out.name, json.loads((out / "results.json").read_text(encoding="utf-8"))) for out in folders])
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"impact report: {error}", file=sys.stderr)
        return 2
    summary = summarize_runs(data)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    lines = ["| task | group | passed | median cost (USD) | median tokens | median turns | last session tokens | first call context | cut as planned | reads outside |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for task, cells in summary["tasks"].items():
        for group, cell in sorted(cells.items()):
            lines.append(f"| {task} | {group} | {cell['passed']} | {cell['median_cost_usd']} | {cell['median_tokens']} | {cell['median_turns']} "
                         f"| {cell['median_last_part_tokens']} | {cell['median_first_context_tokens']} | {cell.get('cuts', '—')} | {cell['outside_reads']} |")
    lines += ["", *(f"Guides opened by {group} (runs): " + (", ".join(f"{name} {count}" for name, count in names.items()) or "none") + "."
                    for group, names in summary["guides_read"].items())]
    target = args.md or (args.out[0] / "report.md" if len(args.out) == 1 else None)
    if target:
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("run")
    one.add_argument("--framework", type=Path, required=True)
    one.add_argument("--base", type=Path, required=True, help="empty directory outside any project")
    one.add_argument("--out", type=Path, required=True)
    one.add_argument("--model", required=True, help="model ID for the subject sessions; there is no default")
    one.add_argument("--switch-model", help="model for parts marked \"model\": \"switch\"")
    one.add_argument("--review-model", help="model that reviews and fixes the finished work in the reviewed group")
    one.add_argument("--receiver", help="opencode:MODEL, agy:MODEL or codex:MODEL runs every part after the first in that tool (both groups); OpenCode takes a free model")
    one.add_argument("--agf-shell", action="store_true",
                     help="every group gets a shell tool that runs only `agf ask` (no Haiku fallback), to see whether sessions use it")
    one.add_argument("--tasks", type=Path, help="task file (default: the framework's evals/impact/tasks.json)")
    one.add_argument("--ids", action="append", help="task ids, comma-separated or repeated (default: all)")
    one.add_argument("--runs", type=int, default=2, help="repeats per task and group")
    one.add_argument("--group", action="append", choices=GROUPS)
    one.add_argument("--skill", action="append", help="skills installed in the framework group (default: all)")
    one.add_argument("--like-a-user", action="store_true", help="install with `agf install FOLDER` and the packs that the task names; use it with --group rules-only")
    one.add_argument("--outside-skill", action="append", help="a vetted skill folder of someone else's, installed alone in the outside group")
    one.add_argument("--hooks", type=Path, help="JSON merged into the framework group's .claude/settings.json")
    one.add_argument("--budget", type=float, default=0.5, help="per-session --max-budget-usd")
    one.add_argument("--total-budget", type=float, default=4.0, help="stop before the total would pass this")
    one.add_argument("--timeout", type=int, default=900)
    one.add_argument("--seed", type=int, help="shuffle the tasks and choose which group starts, reproducibly")
    one.add_argument("--jobs", type=int, default=1, help="blocks (a task with its groups) that run side by side")
    one.add_argument("--first-repeat", type=int, default=0, help="number of the first repeat, for a later stage")
    one.add_argument("--resume", type=Path, action="append", default=[], help="an earlier --out: skip what it completed, count what it spent")
    one.add_argument("--overshoot", type=float, default=0.0, help="also set this aside per session: the host checks its budget after a call")
    one.add_argument("--spent-before", type=float, default=0.0, help="spend of attempts that cannot be resumed, counted into the cap")
    one.add_argument("--cli-version", help="stop when a session reports another version")
    one.add_argument("--pid-file", type=Path)
    one.add_argument("--cli")
    one.add_argument("--env", action="append", default=[])
    one.add_argument("--allow-env", action="append", default=[])
    one.add_argument("--forbid", action="append", default=[], help="a path the subject's files must not mention (repeatable)")
    one.set_defaults(func=run)
    two = sub.add_parser("report")
    two.add_argument("out", type=Path, nargs="+", help="one or more --out directories of the same models")
    two.add_argument("--md", type=Path, help="where to write the Markdown table (default: OUT_DIR/report.md for one directory)")
    two.set_defaults(func=report)
    three = sub.add_parser("regrade")
    three.add_argument("source", type=Path, help="an --out directory whose artifacts are judged again")
    three.add_argument("--tasks", type=Path, required=True)
    three.add_argument("--out", type=Path, required=True)
    three.set_defaults(func=regrade)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

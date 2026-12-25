"""A mistake counts as fixed when a program saw it go wrong, saw it stop going wrong often enough, and the cause is written down.

A skill that only described how to debug measured no better than none and was retired. So this keeps the proof itself:
`agf check bug --says ... -- COMMAND` runs the command and must see the mistake; `--fixed` runs the same command again and then
the project's own tests; `--held` records a stopgap as what it is, not fixed. A sentence that is wrong in a text is a mistake
too: it must be gone from every file, with the passage of the source beside it.

A mistake that comes only now and then is the hard case. Passing often proves only that it became rarer: on 2026-12-25 the gap
of a race was made shorter, nothing was repaired, and the first version of this file called it fixed. So such a mistake needs a
witness, a command that shows the same mistake every time (ThreadSanitizer named that race in 20 of 20 runs, before and after
the false repair). Without one the best answer is NOT_PROVEN: not seen again, and not fixed either.

Nothing here judges whether the cause is true: a person reads that.

Looked for first on 2026-12-25: no tool found that refuses "fixed" without proof. rr would record and replay a rare mistake,
but on AMD Zen without a change by root it replayed 0 of 8 recordings with two threads.
"""

from __future__ import annotations

import argparse
import functools
import importlib.util
from datetime import datetime
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
import threading
import time

from .common import AgfError, FileLock, read_json
from .execution import _terminate, run_command

GUIDE = Path(__file__).resolve().parents[1] / "docs/debugging.md"
FOLDER, PAGES = ".agf/bugs", ".ai/bugs"
OPEN, UNSEEN, QUIET, HELD, FIXED, DROPPED = "OPEN", "UNSEEN", "QUIET", "HELD", "FIXED", "DROPPED"
DONE = (FIXED, DROPPED)
SURE = 3               # passes in a row = 3 / rate of going wrong: a mistake still there would then show itself in 95 of 100 cases
RARER = 10             # without a witness, a change that only made it ten times rarer must show itself too
ENOUGH = 5             # wrong runs after which the rate is known well enough
SETTLE, SETTLE_SECONDS = 30, 10  # once it went wrong, run on this often or this long: five wrong runs of five may still be four in five
LONG = 1000            # one that failed in 29 of 30 runs could as well have failed in 30; so a quick command passes this often, or for ten seconds
WITNESS_RUNS = 10
GUESSES = 2            # causes that did not hold before a new clue is asked for
TEXT_BYTES = 2_000_000
MOST_OUTPUT = 20_000_000  # bytes of one run; a program that prints in a loop took 3.6 GB of memory in three seconds (review 2026-12-26)


def _store(root: Path, number: int) -> Path:
    return root / FOLDER / f"{number:03d}.json"


def load(root: Path) -> list[dict]:
    found = []
    for path in sorted((root / FOLDER).glob("[0-9][0-9][0-9].json")):
        try:
            value = read_json(path)
        except (AgfError, OSError, ValueError):
            continue
        if _sound(value):
            found.append(value)
    return found


def _sound(value) -> bool:
    """Whether a record is one of ours; half a record cost a new conversation its page (review 2026-12-26)."""
    if not isinstance(value, dict) or not isinstance(value.get("id"), int) or value.get("status") not in (OPEN, UNSEEN, QUIET, HELD, FIXED, DROPPED):
        return False
    seen, tries = value.get("seen"), value.get("tries")
    try:
        [datetime.fromisoformat(item["at"]) for item in tries or ()]
    except (TypeError, KeyError, ValueError):
        return False
    return (isinstance(value.get("says"), str) and isinstance(value.get("argv"), list) and isinstance(value.get("cwd"), str)
            and isinstance(seen, dict) and all(isinstance(seen.get(key), int) for key in ("runs", "wrong"))
            and isinstance(tries, list) and all(isinstance(item, dict) and {"at", "cause", "result"} <= set(item) for item in tries)
            and (value["status"] != FIXED or bool(tries)))


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _words(text: str) -> list[str]:
    try:
        words = shlex.split(text, posix=os.name != "nt")
    except ValueError as exc:
        raise AgfError(f"--tests cannot be read as a command ({exc}): {text}") from exc
    return [word.strip('"') for word in words] if os.name == "nt" else words


@functools.lru_cache(maxsize=1)
def _guard():
    path = Path(__file__).resolve().parents[1] / "templates/claude-guard-hook.py"
    spec = importlib.util.spec_from_file_location("agf_guard_for_bugs", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _allowed(argv: list[str], cwd: Path) -> None:
    """The guard sees what is typed. A command that was stored, or stands inside --tests, it has not seen as a command."""
    guard = _guard()
    refusal = guard.decide({"tool_name": "Bash", "tool_input": {"command": shlex.join(argv)}, "cwd": str(cwd)}, guard.load_config(None))
    if refusal:
        raise AgfError(f"The guard refuses this command, so it was not run: {refusal}")


# ---- running a command until the answer means something -----------------------------------------------------------------

def _quick(argv: list[str], cwd: Path, timeout: float) -> tuple[int | None, str]:
    """One more run of a command that has already run once under full control; ten times faster than that. None: out of time, or it printed without end."""
    process = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=os.name != "nt")
    chunks, ended, until = [], [], time.monotonic() + timeout

    def read() -> None:
        total = 0
        try:
            while total <= MOST_OUTPUT and (chunk := process.stdout.read1(65536)):
                chunks.append(chunk)
                total += len(chunk)
            ended.append(total <= MOST_OUTPUT)
        except (OSError, ValueError):
            pass  # the pipe was closed under it, because the time was over

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    reader.join(timeout)
    try:
        if ended != [True]:
            raise subprocess.TimeoutExpired(argv, timeout)
        process.wait(max(0.1, until - time.monotonic()))
    except subprocess.TimeoutExpired:
        _terminate(process)
        reader.join(0.5)
        return None, b"".join(chunks).decode("utf-8", "replace")
    finally:
        if not reader.is_alive():
            process.stdout.close()
    return process.returncode, b"".join(chunks).decode("utf-8", "replace")


def _safe(text: str) -> str:
    """Output for the record, without the lines that hold something like a key: a program can print its own settings."""
    from .ask import secret_lines
    hidden = set(secret_lines(text))
    return "\n".join("（這一行像金鑰，沒有記）" if number in hidden else line for number, line in enumerate(text.split("\n"), 1)) if hidden else text


def _below(root: Path, name: str) -> Path:
    """The folder a record names. It has to be in this project."""
    place = (root / name).resolve()
    if place != root.resolve() and root.resolve() not in place.parents:
        raise AgfError(f"The record names a folder outside this project ({name}), so nothing was run.")
    return place


def _around(text: str, shows: str | None) -> str:
    """The end of the output, or the part around the text that names the mistake."""
    at = text.find(shows) if shows else -1
    return (text[-1500:] if at < 0 else text[max(0, at - 700):at + 800]).strip()


NO_SUCH = re.compile(r"No rule to make target '[^']*'\.  Stop|No targets specified and no makefile found|can't open file '[^']*': \[Errno 2\]|Missing script: ")


def runs(argv: list[str], cwd: Path, shows: str | None, timeout: float, most: int, limit: float, stop_after: int, settle: int = 1, enough: int | None = None, right: tuple = (0,)) -> dict:
    """Run it up to `most` times or `limit` seconds, or until it went wrong `stop_after` times and ran `settle` times. A run counts as the mistake when
    `shows` is in its output; without `shows`, when it fails or hangs. Any other failure is counted apart: a tool that broke
    down was once counted as the mistake it was looking for (2026-12-25). With `enough`, that many passes will do once ten
    seconds are over. `right` are the exit codes of a run that went well."""
    began = time.monotonic()
    first = run_command(argv, cwd=cwd, timeout=timeout, max_chars=200_000, max_output_bytes=MOST_OUTPUT)
    if first["process_exit_code"] in (126, 127) and not shows:
        raise AgfError(f"The command itself could not run (exit {first['process_exit_code']}), so it says nothing about the mistake: {first['stderr'].strip()[-300:]}")
    if not shows and NO_SUCH.search(first["stdout"] + first["stderr"]):  # a small model typed the "make test" of the example (2026-12-25)
        raise AgfError("The project has no such command, so it says nothing about the mistake. Name the one that goes wrong for the user.")
    wrong, other, done, sample, odd, codes = 0, 0, 0, "", "", set()
    code, text = None if first["timed_out"] or first["output_limit_exceeded"] else first["process_exit_code"], first["stdout"] + first["stderr"]
    executable = first["argv"][0]
    while True:
        done += 1
        bad = shows in text if shows else code not in right
        if bad:
            wrong += 1
            codes.add(code)
            sample = sample or (_around(text, shows) or ("（沒有輸出，時間到還沒結束）" if code is None else f"（沒有輸出，結束碼 {code}）"))
        elif code not in right:
            other += 1
            odd = odd or (text.strip()[-600:] or f"結束碼 {code}")
        spent = time.monotonic() - began
        if wrong:
            over = (done >= settle or spent > SETTLE_SECONDS) and (done >= most or wrong >= stop_after)
        else:
            over = done >= most or enough is not None and done >= enough and spent > SETTLE_SECONDS
        if over or spent > limit:
            break
        code, text = _quick([executable, *argv[1:]], cwd, timeout)
    return {"runs": done, "wrong": wrong, "other": other, "seconds": round(time.monotonic() - began, 1), "sample": _safe(sample), "odd": _safe(odd),
            "codes": sorted(-1 if code is None else code for code in codes)}


def rare(bug: dict) -> bool:
    return bug["seen"]["wrong"] < bug["seen"]["runs"]


def needed(seen: dict, factor: int = 1) -> int:
    """How many passes in a row it takes: as many as it was seen to fail, or for one that comes now and then, enough for its rate."""
    if seen["wrong"] in (0, seen["runs"]):
        return seen["runs"] if seen["wrong"] else 1
    return max(SETTLE, math.ceil(SURE * factor * seen["runs"] / seen["wrong"]))


# ---- a sentence that is wrong ------------------------------------------------------------------------------------------

def _flat(text: str) -> str:
    return re.sub(r"\s+", "", text)


def where(paths: dict[str, Path], sentence: str) -> list[str]:
    """The files that hold this sentence, however its lines are broken."""
    wanted, found = _flat(sentence), []
    for name, path in paths.items():
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > TEXT_BYTES:
                continue
            data = path.read_bytes()
        except OSError:
            continue
        if b"\0" not in data[:4096] and wanted in _flat(data.decode("utf-8", "replace")):
            found.append(name)
    return found


def _source(root: Path, source: str, quote: str) -> bool:
    """Whether a program could compare the quote with the source; a source file that does not hold it is refused."""
    path = root / source.split("#")[0].strip()
    if not path.is_file() or path.stat().st_size > 50 * TEXT_BYTES:
        return False
    if _flat(quote) not in _flat(path.read_text(encoding="utf-8", errors="replace")):
        raise AgfError(f"The quote is not in {path}. Copy the passage as it stands there; nothing was recorded.")
    return True


# ---- the record ------------------------------------------------------------------------------------------------------------

def _plain(text: str) -> str:
    return " ".join(str(text).replace("`", "'").split())


def _shell(argv: list[str]) -> str:
    return _plain(shlex.join(argv))


def told(bug: dict) -> list[str]:
    """The three lines for the person: what was wrong, why, and how sure it is."""
    last, seen, witness = bug["tries"][-1] if bug["tries"] else {}, bug["seen"], bug.get("witness")
    first = f"哪裡錯：{bug['says']}"
    if bug["status"] == FIXED:
        before = f"修正前 {seen['runs']} 次錯 {seen['wrong']} 次，修正後 {last['passed']} 次都沒錯"
        if witness:
            before += f"；專門抓這個錯的檢查 `{_shell(witness['argv'])}` 原本每次都抓到，現在 {last['clean']} 次都乾淨"
        how = f"那句話原本在 {len(bug['text']['files'])} 個檔，現在都沒有了" if bug.get("text") else before
        return [first, f"為什麼：{last['cause']}", f"怎麼確定修好：{how}；{last['tests']}"]
    if bug["status"] == QUIET:
        return [first, f"改了什麼、為什麼：{last['cause']}（**還沒有證明**）",
                f"連續 {last['passed']} 次沒有再出現，但**還不能說修好**：它本來就是偶爾才錯（{seen['runs']} 次錯 {seen['wrong']} 次），也可能只是變得更少見"]
    if bug["status"] == DROPPED:
        return [first, "撤回了，這不是程式的錯", f"怎麼知道的：{bug['dropped']['how']}"]
    if bug["status"] == HELD:
        return [first, "先擋住，**沒有修好**：" + bug["held"]["stopgap"], "原因還沒找到；已經排除：" + "、".join(bug["held"]["tried"])]
    if bug["status"] == UNSEEN:
        return [first, f"還沒讓它再出現一次（跑了 {seen['runs']} 次都正常）", "所以還不能說原因，也不能說修好"]
    return [first, "還在找原因", f"試過 {len(bug['tries'])} 個原因" if bug["tries"] else "還沒試著修"]


def _block(text: str) -> list[str]:
    return ["```", text.replace("```", "'''"), "```"]


def page(bug: dict) -> str:
    """The whole story of one mistake, for somebody who was not there."""
    lines = [f"# {bug['id']:03d}：{_plain(bug['says'])}", "", *(f"- {line}" for line in told(bug)), "", "## 怎麼讓它再出現一次", ""]
    if text := bug.get("text"):
        lines += [f"錯的那句：「{_plain(text['wrong'])}」", "", "在這些檔：" + "、".join(f"`{_plain(name)}`" for name in text["files"]), "",
                  f"正確的依據：{_plain(text['source'])}，原文「{_plain(text['quote'])}」" + ("（程式核對過）" if text["compared"] else "（**程式沒有核對原文**，要有人看過）")]
    else:
        lines += [*_block(shlex.join(bug["argv"])), "", f"在 `{bug['cwd']}` 執行。跑 {bug['seen']['runs']} 次，錯 {bug['seen']['wrong']} 次。"
                  + (f"輸出裡有「{_plain(bug['shows'])}」才算這個錯。" if bug["shows"] else "")]
        if bug["seen"]["sample"]:
            lines += ["", "出錯時的輸出（最後一段）：", "", *_block(bug["seen"]["sample"])]
        if witness := bug.get("witness"):
            lines += ["", "## 每次都看得到這個錯的檢查", "", *_block(shlex.join(witness["argv"])), "",
                      f"在 `{witness['cwd']}` 執行。修正前跑 {witness['seen']['runs']} 次，{witness['seen']['wrong']} 次的輸出裡有「{_plain(witness['sign'])}」。", "",
                      *_block(witness["seen"]["sample"])]
    if bug["tries"]:
        lines += ["", "## 試過的原因", ""]
        for item in bug["tries"]:
            lines.append(f"- {item['at'][5:16].replace('T', ' ')}　{_plain(item['cause'])}　→ {item['result']}。怎麼確定的：{_plain(item['how'])}"
                         + (f"。新線索：{_plain(item['clue'])}" if item.get("clue") else ""))
            if item["files"]:
                lines.append(f"  - 改了：{'、'.join(f'`{_plain(name)}`' for name in item['files'][:12])}{'…' if len(item['files']) > 12 else ''}")
            if item.get("look"):
                lines.append(f"  - 要看一下：{item['look']}")
    return "\n".join(lines) + "\n"


def _now_there(root: Path) -> tuple[dict, dict[str, Path]]:
    """What the files hold now, and every file by the name that is shown for it."""
    from . import steps
    settings = steps.config(root)
    state, paths = steps.snapshot(root, settings) or {}, {}
    for repo in steps.repos(root, settings):
        name = "." if repo == root else repo.name
        paths.update({(one if name == "." else f"{name}/{one}"): repo / one for one in state.get(name, {})})
    return state, paths


def _baseline(root: Path, bug: dict) -> Path:
    return _store(root, bug["id"]).with_suffix(".files")


def _write(root: Path, bug: dict, state: dict | None = None) -> str:
    from . import steps
    steps._save(_store(root, bug["id"]), bug)
    if state is not None:
        steps._save(_baseline(root, bug), state)
    target = root / PAGES / f"{bug['id']:03d}.md"
    if steps._tracked(target):
        return str(_store(root, bug["id"]))
    steps._save(target, page(bug))
    return str(target)


def _pick(found: list[dict], number: int) -> dict:
    bug = next((item for item in found if item["id"] == number), None)
    if bug is None:
        raise AgfError(f"There is no mistake number {number} here." + (f" Known: {', '.join(str(item['id']) for item in found)}." if found else " None is recorded yet."))
    if bug["status"] == DROPPED:
        raise AgfError(f"Number {number} was withdrawn. Begin a new one.")
    if bug["status"] == FIXED:
        raise AgfError(f"Number {number} is already recorded as fixed. When it went wrong again, begin a new one with the same command.")
    return bug


def _answer(root: Path, bug: dict, status: str, state: dict | None = None, **more) -> dict:
    path = _write(root, bug, state)
    return {"status": status, "id": bug["id"], "tell_the_user": told(bug), "record": path, **more, "_exit_code": 0 if status in ("SEEN", "FIXED", "HELD", "DROPPED") else 1}


def _place(start: str | Path) -> Path:
    from . import steps
    root = steps.find_root(start)
    if root is None:
        raise AgfError(f"No AGF in {Path(start).resolve()} or above it. Put it in with: agf install FOLDER")
    for folder in (root / ".agf", root / FOLDER, root / ".ai", root / PAGES):
        if folder.is_symlink():
            raise AgfError(f"{folder} is a link; nothing was recorded.")
    if (root / FOLDER).is_dir():  # the commands in it are run again, so they must not come from somebody else
        # Asked from the project and from the folder: .agf can be a repository of its own. In any case of letters: Windows and macOS open .agf/Bugs too.
        said = [steps._git(root, "ls-files", "--", f":(icase){FOLDER}"), steps._git(root / FOLDER, "ls-files", "--", ".")]
        if any(said):
            raise AgfError(f"Git tracks {FOLDER}. The commands in it could come from somebody else, so they are not run; take the folder out of Git first.")
        if None in said and any((folder / ".git").exists() for folder in (root / FOLDER, root / ".agf", root, *root.parents)):
            raise AgfError(f"Git does not answer here, so nobody knows whether {FOLDER} came with the project, and nothing in it is run. Try: git -C \"{root}\" status")
    return root


def _text(kind: str, value) -> str:
    from . import steps
    if not value:
        raise AgfError(f"--{kind} is missing.")
    return steps._clean(kind, [value])[0]


def _no_key(argv: list[str]) -> None:
    from . import steps
    if steps._command_shown(argv).startswith("（"):
        raise AgfError("The command holds something like a key. Nothing was recorded; read it from the environment or a file instead.")


WITNESS_HELP = ("It comes only now and then, so passing alone will not count as fixed. Before changing anything, find a command that shows the same mistake every time "
                "(ThreadSanitizer for threads, a fixed seed, a pause put into the gap), and register it: agf check bug --witness {id} --sign 'TEXT IT PRINTS' -- COMMAND . "
                "How: {guide}")


def begin(start, says: str, argv: list[str], shows=None, times=1, timeout=120.0, limit=60.0, wrong=None, source=None, quote=None) -> dict:
    """See the mistake once, before anything is changed."""
    root, cwd = _place(start), Path(start).resolve()
    says = _text("says", says)
    state, paths = _now_there(root)
    bug = {"says": says, "status": OPEN, "at": _now(), "argv": argv, "cwd": cwd.relative_to(root).as_posix(), "shows": shows, "timeout": timeout, "tries": []}
    if wrong:
        if argv or not source or not quote:
            raise AgfError("A sentence that is wrong needs --text, --source and --quote, and no command.")
        files = where(paths, wrong)
        if not files:
            raise AgfError("This sentence is in no file that Git sees here. Copy it as it stands in the file; nothing was recorded.")
        bug["text"] = {"wrong": wrong, "source": _text("source", source), "quote": _text("quote", quote), "files": files, "compared": _source(root, source, quote)}
        bug["seen"] = {"runs": 1, "wrong": 1, "other": 0, "seconds": 0, "sample": "", "odd": ""}
    else:
        if not argv:
            raise AgfError('Name the command that goes wrong after "--", for example: agf check bug --says "關掉視窗就當掉" -- make test')
        _no_key(argv)
        bug["seen"] = runs(argv, cwd, shows, timeout, times, limit, ENOUGH, SETTLE)
    with FileLock(root / FOLDER / "lock"):
        found, more = load(root), {}
        same = [item for item in found if argv and (item["argv"], item["cwd"], item["shows"]) == (argv, bug["cwd"], shows)]
        again = next((item for item in same if item["status"] not in DONE), None)
        seen = bug["seen"]
        if not seen["wrong"]:
            if again is None or again["status"] == UNSEEN:
                bug.update(status=UNSEEN, id=again["id"] if again else max((item["id"] for item in found), default=0) + 1)
                again = None
            return _answer(root, again or bug, "NOT_SEEN", None if again else state,
                           meaning=f"{seen['runs']} runs in {seen['seconds']} s, none showed the mistake." + (f" {seen['other']} failed in another way: {seen['odd']}" if seen["other"] else ""),
                           next_steps=["Come closer to what the user did, or run it more often: --times 2000 --limit 100.",
                                       "Still not seen, but the code shows how it can go wrong? Repair that, and tell the user that it was never seen going wrong here. Stopping without a repair helps nobody.",
                                       "Is the repair already in the program? Leave it there: run the old version from a copy in another folder and compare.",
                                       f"Cannot be done: agf check bug --held {(again or bug)['id']} --stopgap ... --tried ..."])
        if again:  # the same mistake: what was tried and the witness stay
            if again["status"] == QUIET:
                again["tries"][-1]["result"] = "後來又出現了"
            bug = {**again, "status": OPEN, "seen": seen}
        else:
            bug["id"] = max((item["id"] for item in found), default=0) + 1
            if back := next((item for item in reversed(same) if item["status"] == FIXED), None):
                more["came_back"] = f"第 {back['id']} 個錯用同一個命令，當時記成修好了，說原因是：{back['tries'][-1]['cause']}。那個原因可能不對，或只修了一部分。"
        look = [f"First read the output below: is this what the user sees? A sandbox, a missing file or a missing program fails too. When it is something else: --drop {bug['id']} --how 'what it was', then begin again with --shows 'a text that only this mistake prints'."] if argv and not shows else []
        following = look + ["Find the cause before changing anything: what is the first thing that differs from what should happen?",
                     f"Then: agf check bug --fixed {bug['id']} --cause ... --how ..." + (" --tests 'make test'" if argv else "")]
        if argv:
            more["output"] = seen["sample"][-700:]
        if rare(bug) and not bug.get("witness"):
            following.insert(len(look), WITNESS_HELP.format(id=bug["id"], guide=GUIDE))
        return _answer(root, bug, "SEEN", state, meaning=f"Went wrong in {seen['wrong']} of {seen['runs']} runs." if argv else f"Found in {len(files)} files.", next_steps=following, **more)


def witness(start, number: int, sign: str, argv: list[str], timeout=120.0, limit=60.0) -> dict:
    """A command that shows the mistake every time. It has to go wrong now: after the change nobody can tell what it would have said."""
    root, cwd = _place(start), Path(start).resolve()
    if not argv or not sign:
        raise AgfError("--witness needs --sign (a text that it prints only for this mistake) and the command after --.")
    _no_key(argv)
    with FileLock(root / FOLDER / "lock"):
        bug = _pick(load(root), number)
        if bug.get("text"):
            raise AgfError("A sentence needs no witness: a program looks whether it is gone.")
        state = _now_there(root)[0]
        seen = runs(argv, cwd, sign, timeout, WITNESS_RUNS, limit, WITNESS_RUNS, WITNESS_RUNS)
        if seen["wrong"] < seen["runs"]:
            return {"status": "NOT_STEADY", "id": number, "_exit_code": 1,
                    "meaning": f"It showed the sign in {seen['wrong']} of {seen['runs']} runs, and a witness must show it every time. Nothing was recorded." + (f" Its output: {seen['odd']}" if seen["odd"] else ""),
                    "next_steps": ["When the program is already changed, take the change back first: the witness must see the mistake.", f"Otherwise look for a sharper one: {GUIDE}"]}
        bug["witness"] = {"argv": argv, "cwd": cwd.relative_to(root).as_posix(), "sign": sign, "timeout": timeout, "seen": seen}
        bug["status"] = OPEN
        return _answer(root, bug, "SEEN", state, meaning=f"It showed the mistake in all {seen['runs']} runs. After the change it must be clean as often.",
                       next_steps=[f"Find the cause, change the program, then: agf check bug --fixed {number} --cause ... --how ... --tests 'make test'"])


NOT_A_MISS = ("次數還不夠", "沒有再出現，還沒證明", "別的測試沒有過")
A_TEST = re.compile(r"(?:^|/)(?:tests?|specs?)/|(?:^|/)test_|[_.](?:test|spec)\.", re.I)


def _look(root: Path, bug: dict, files: list[str], paths: dict[str, Path], old: dict) -> str:
    """What a person should look at: a check that was changed together with the program may only have become milder."""
    before = {(name if project == "." else f"{project}/{name}") for project, names in old.items() for name in names}
    words = [(root / one["cwd"] / word).resolve() for one in (bug, bug.get("witness")) if one for word in one["argv"]]
    mild = [name for name in files if name in before and (A_TEST.search(name) or name in paths and paths[name].resolve() in words)]
    return f"檢查用的檔也改過（{'、'.join(mild[:6])}），要確認不是把檢查改鬆了" if mild else ""


def finish(start, number: int, cause: str, how: str, clue=None, tests=None, no_tests=None, limit=60.0, exits=0) -> dict:
    """Run everything again. Fixed only when the mistake is gone, for a rare one its witness is clean, the other tests pass and a cause is given."""
    from . import steps
    root = _place(start)
    with FileLock(root / FOLDER / "lock"):
        bug = _pick(load(root), number)
        proof = bug.get("witness")
        if not bug["seen"]["wrong"] and not proof:
            raise AgfError(f"Nobody has seen number {number} go wrong yet, so passing proves nothing. Make it happen first, with the same command and more --times.")
        if not cause or not how:
            raise AgfError("--fixed needs --cause (why it went wrong, in words the user understands) and --how (what showed that this is the cause).")
        if not (tests or no_tests or bug.get("text")):
            raise AgfError("--fixed needs the project's own tests too: --tests 'COMMAND', or --no-tests 'REASON' when there are none.")
        if tests and any(word in ("&&", "||", "|", "&") or word.endswith(";") for word in _words(tests)):
            raise AgfError("--tests is one command and no shell reads it, so ;, && and | do not work there. Name the one test that covers the change, or a script.")
        if tests:
            _no_key(_words(tests))
        if exits and not bug.get("text") and not bug["shows"] and exits in bug["seen"].get("codes", [exits]):
            raise AgfError(f"Exit code {exits} is how the mistake looked, so it cannot also mean that all is well. Begin again with --shows and a text that stands only for the mistake.")
        cause, how, clue = _text("cause", cause), _text("how", how), _text("clue", clue) if clue else None
        without = _text("no-tests", no_tests) if no_tests else ""
        missed = [item for item in bug["tries"] if item["result"] not in NOT_A_MISS]
        if any(_flat(item["cause"]) == _flat(cause) for item in missed):
            raise AgfError("This cause was tried and the mistake was still there. Look for another one.")
        if len(missed) >= GUESSES and not clue:
            raise AgfError(f"{len(missed)} causes did not hold: " + "；".join(item["cause"] for item in missed) + ". Stop changing the program. Collect something new first (a debugger, a log line at the first wrong value, "
                           "a sanitizer, the last commit that still worked), and name it with --clue. No clue left: --held.")
        (state, paths), old = _now_there(root), steps._load(_baseline(root, bug)) or {}
        files = steps.changed(old, state)
        if old and not files and rare(bug):
            raise AgfError("No file has changed since the mistake was seen, and it comes only now and then. Passing now is chance, not a repair.")
        attempt = {"at": _now(), "cause": cause, "how": how, "clue": clue, "files": files[:60], "state": steps._key(state), "passed": 0, "clean": 0, "tests": "", "result": ""}
        attempt["look"] = _look(root, bug, files, paths, old) or ("" if files or not old else "專案裡沒有檔案改過，要說清楚改了什麼")
        if exits:
            attempt["look"] = "；".join(filter(None, [attempt["look"], f"程式現在用結束碼 {exits} 結束，修的人說這樣才對"]))

        def ends(result: str, status: str, meaning: str, *following: str, now: str = OPEN) -> dict:
            bug["tries"].append({**attempt, "result": result})
            bug["status"] = now
            return _answer(root, bug, status, meaning=meaning, next_steps=[text for text in following if text])

        if bug.get("text"):
            left = where(paths, bug["text"]["wrong"])
            if left:
                return ends("還有檔案留著那句話", "NOT_FIXED", f"The wrong sentence is still in: {', '.join(left)}")
        else:
            if proof:  # first, because it answers at once
                place = _below(root, proof["cwd"])
                _allowed(proof["argv"], place)
                now = runs(proof["argv"], place, proof["sign"], proof["timeout"], proof["seen"]["runs"], limit, 1, right=(0, exits))
                if now["wrong"]:
                    return ends("檢查還是看得到這個錯", "NOT_FIXED", f"The witness still shows the mistake, in run {now['runs']}: {now['sample']}",
                                "When the command itself passes now, the mistake only became rarer.")
                if now["other"]:
                    return ends("檢查換成別的錯", "NOT_FIXED", f"The sign is gone, but the witness ends with another failure: {now['odd']}",
                                "Another mistake gets its own number. The witness has to end without any before this one counts as fixed.")
                attempt["clean"] = now["runs"]
                if now["runs"] < proof["seen"]["runs"]:  # one clean run in a short time was once enough (review 2026-12-26)
                    return ends(NOT_A_MISS[0], "NOT_ENOUGH_RUNS", f"The witness was clean in {now['runs']} runs, and it has to be clean as often as it showed the mistake: {proof['seen']['runs']} times.",
                                f"Run the same line again with --limit {math.ceil(proof['seen']['runs'] * now['seconds'] / now['runs'] * 1.3) + 5}.")
            cwd, ahead = _below(root, bug["cwd"]), needed(bug["seen"], RARER if rare(bug) and not proof else 1)
            _allowed(bug["argv"], cwd)
            before = bug["tries"][-1] if bug["tries"] and bug["tries"][-1]["result"] == NOT_A_MISS[0] and bug["tries"][-1]["state"] == attempt["state"] else None
            had = before["passed"] if before else 0  # the same files: the passes add up
            left = max(1, ahead - had)
            now = runs(bug["argv"], cwd, bug["shows"], bug["timeout"], max(left, LONG), limit, 1, enough=left, right=(0, exits))
            if now["wrong"]:
                return ends(f"還是會錯（第 {had + now['runs']} 次）", "NOT_FIXED", f"The mistake is still there, in run {had + now['runs']}: {now['sample'][-600:]}",
                            "This was not the cause, or not all of it. Undo what did not help before trying the next.")
            if now["other"]:
                return ends("換成別的錯", "NOT_FIXED", f"The mistake did not show, but the command fails in another way: {now['odd']}",
                            "Is this how it should end now, for example because the input is wrong? Then run the same line again with --exits and that exit code.")
            attempt["passed"] = had + now["runs"]
            if before:
                bug["tries"].pop()
            if attempt["passed"] < ahead:
                pace = now["seconds"] / now["runs"]
                return ends(NOT_A_MISS[0], "NOT_ENOUGH_RUNS", f"{attempt['passed']} runs in a row passed, {ahead} are needed: it went wrong in {bug['seen']['wrong']} of {bug['seen']['runs']}.",
                            f"Run the same line again with --limit {math.ceil((ahead - attempt['passed']) * pace * 1.2) + 5}; the passes add up while no file changes.")
        if tests:
            words, here = _words(tests), Path(start).resolve()
            _allowed(words, here)
            check = run_command(words, cwd=here, timeout=max(limit, 600), max_output_bytes=MOST_OUTPUT)
            if check["status"] != "PASS":
                attempt["failed"] = _plain(tests)
                return ends("別的測試沒有過", "BROKE_SOMETHING", f"The mistake is gone, but `{tests}` fails: {(check['stdout'] + check['stderr']).strip()[-900:]}",
                            "Fix what the change broke. When it failed before the change too, name tests that passed then.")
        attempt["tests"] = f"其他測試 `{_plain(tests)}` 也通過" if tests else "沒有跑其他測試" + (f"：{without}" if without else "")
        before = next((item["failed"] for item in reversed(bug["tries"]) if item.get("failed")), None)
        if before and before != _plain(tests or ""):
            attempt["tests"] += f"（**先前的測試 `{before}` 沒有過，後來換成現在這個**）"
        if not bug.get("text") and rare(bug) and not proof:
            return ends(NOT_A_MISS[1], "NOT_PROVEN", f"{attempt['passed']} runs in a row passed, but it comes only now and then, and nothing shows that it is gone and not only rarer.",
                        "Tell the user these three lines; do not call it fixed.",
                        f"To prove it: take the change back, register a witness (--witness), make the change again. How: {GUIDE}", now=QUIET)
        _baseline(root, bug).unlink(missing_ok=True)
        return ends("修好了", "FIXED", "The mistake was seen before the change and is gone after it.", "Tell the user these three lines.", attempt["look"], now=FIXED)


def hold(start, number: int, stopgap: str, tried: list[str]) -> dict:
    """The cause was not found: what keeps the program usable, and what is ruled out."""
    from . import steps
    root = _place(start)
    if not stopgap or not tried:
        raise AgfError('--held needs --stopgap (what keeps it usable, or "沒有") and --tried (what is ruled out, repeatable), so that the next one does not start again from nothing.')
    with FileLock(root / FOLDER / "lock"):
        bug = _pick(load(root), number)
        bug.update(status=HELD, held={"at": _now(), "stopgap": _text("stopgap", stopgap), "tried": steps._clean("tried", tried)})
        return _answer(root, bug, "HELD", next_steps=["Tell the user these three lines; never call it fixed."])


def drop(start, number: int, how: str) -> dict:
    """It was no mistake, or not this one. The record stays, with the reason; the hand-off page no longer names it."""
    root = _place(start)
    if not how:
        raise AgfError("--drop needs --how: what showed that this is no mistake of the program. For one that is real and not found, use --held.")
    with FileLock(root / FOLDER / "lock"):
        bug = _pick(load(root), number)
        bug.update(status=DROPPED, dropped={"at": _now(), "how": _text("how", how)})
        return _answer(root, bug, "DROPPED", next_steps=["Tell the user these lines when the mistake was mentioned before."])


def overview(start) -> dict:
    root = _place(start)
    found = load(root)
    return {"status": "SHOWN", "bugs": [{"id": item["id"], "status": item["status"], "says": item["says"], "causes_tried": [one["cause"] for one in item["tries"]]} for item in found],
            "open": sum(item["status"] not in DONE for item in found)}


# ---- for the page and the hook -------------------------------------------------------------------------------------------

def unsolved(root: Path) -> list[str]:
    """One line for each mistake that is not fixed, for the page a new conversation reads."""
    say = {OPEN: "還在找原因", UNSEEN: "還沒能讓它再出現", QUIET: "沒有再出現，但還沒證明修好", HELD: "先擋住，沒有修好"}
    return [f"還沒修好的第 {item['id']} 個錯：{_plain(item['says'])}（{say[item['status']]}，紀錄 `{PAGES}/{item['id']:03d}.md`）" for item in load(root) if item["status"] not in DONE]


def proved_since(root: Path, moment: float) -> list[dict]:
    """The mistakes whose repair was proved after this time."""
    return [item for item in load(root) if item["status"] == FIXED and datetime.fromisoformat(item["tries"][-1]["at"]).timestamp() >= int(moment)]


CLAIM = re.compile(r"(?:修好|修復|修正|解決)(?:了|完成|完畢|好了)|(?:已經?|都|全部)(?:修好|修復|修正|解決)|\b(?:is|are|been|now|bug|issue|problem) (?:now )?(?:fixed|resolved)\b|\bI(?:'ve| have)? fixed\b", re.I)
NO_CLAIM = re.compile(r"沒有?|還不|還沒|未|不能|不算|不是|才算|才能|如果|假如|要是|是否|嗎|誤|以為|以前|之前|以後|之後再|等你|\b(?:not|never|if|once|until|when|would|cannot|can't|isn't|wasn't)\b", re.I)


def claims(text: str) -> str | None:
    """The sentence that says something is fixed, or None. What is quoted, asked, denied or still to come is no claim."""
    plain = re.sub(r"```.*?```|`[^`]*`|「[^」]*」|\"[^\"\n]*\"", " ", text, flags=re.S)
    for sentence in re.split(r"[。；！\n;]|(?<=[？?])|\. ", plain):
        if CLAIM.search(sentence) and not NO_CLAIM.search(sentence) and not sentence.rstrip().endswith(("？", "?")):
            return " ".join(re.sub(r"[*#|>]", " ", sentence).split())[:80]
    return None


def unfinished(root: Path, session: str) -> dict | None:
    """An open mistake to ask about when a turn that changed files ends, once in each conversation."""
    from . import steps
    for bug in load(root):
        if bug["status"] == OPEN and bug.get("asked") != session:
            bug["asked"] = session
            steps._save(_store(root, bug["id"]), bug)
            return bug
    return None


def register(subparsers) -> None:
    group = subparsers.add_parser("bug", help="Prove a mistake before and after its repair: see it, fix it, see it gone; without options, list the known ones")
    group.add_argument("--says", help="what goes wrong, as the user sees it; the command that shows it follows after --")
    group.add_argument("--shows", help="a text that the output holds only when it goes wrong; other failures are then counted apart")
    group.add_argument("--times", type=int, default=1, help="run it up to this many times, for a mistake that comes only now and then")
    group.add_argument("--timeout", type=float, default=120.0, help="seconds for one run; a run that hangs counts as wrong")
    group.add_argument("--limit", type=float, default=60.0, help="seconds for all runs together")
    group.add_argument("--text", help="a sentence that is wrong, instead of a command")
    group.add_argument("--source", help="with --text: where the correct statement stands; a text file is compared with the quote")
    group.add_argument("--quote", help="with --text: the passage of the source, word for word")
    group.add_argument("--witness", type=int, metavar="NUMBER", help="for a mistake that comes only now and then: a command after -- that shows it every time, registered before the repair")
    group.add_argument("--sign", help="with --witness: a text that it prints only for this mistake")
    group.add_argument("--fixed", type=int, metavar="NUMBER", help="run the same command again and record the repair, if it holds")
    group.add_argument("--cause", help="with --fixed: why it went wrong, in words the user understands")
    group.add_argument("--how", help="with --fixed: what showed that this is the cause; with --drop: what showed that it is no mistake")
    group.add_argument("--clue", help="with --fixed: what is newly known, needed after two causes that did not hold")
    group.add_argument("--tests", help="with --fixed: the project's own tests, as one command")
    group.add_argument("--no-tests", metavar="REASON", help="with --fixed: why no other tests can run")
    group.add_argument("--exits", type=int, default=0, metavar="CODE", help="with --fixed: an exit code that is right too, for a program that ought to refuse")
    group.add_argument("--held", type=int, metavar="NUMBER", help="the cause was not found: record the stopgap, not fixed")
    group.add_argument("--drop", type=int, metavar="NUMBER", help="it was no mistake of the program, for example the sandbox: withdraw the record, with --how")
    group.add_argument("--stopgap", help="with --held: what keeps the program usable meanwhile")
    group.add_argument("--tried", action="append", default=[], help="with --held: what is ruled out (repeatable)")
    group.add_argument("--root", default=".", help="Folder the command and --tests run in (default: the current folder)")
    group.add_argument("argv", nargs=argparse.REMAINDER, help="after --: the command that goes wrong, or with --witness the check")

    def execute(args) -> dict:
        argv = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        if args.times < 1 or args.limit <= 0 or args.timeout <= 0:
            raise AgfError("--times, --limit and --timeout must be greater than 0.")
        if sum(value is not None for value in (args.says, args.witness, args.fixed, args.held, args.drop)) > 1:
            raise AgfError("One at a time: --says begins, --witness adds a check, --fixed closes, --held keeps it open, --drop withdraws it.")
        if argv and args.says is None and args.witness is None:
            raise AgfError("A command goes with --says or --witness. --fixed runs the recorded one again.")
        if args.witness is not None:
            return witness(args.root, args.witness, args.sign, argv, args.timeout, args.limit)
        if args.fixed is not None:
            return finish(args.root, args.fixed, args.cause, args.how, args.clue, args.tests, args.no_tests, args.limit, args.exits)
        if args.drop is not None:
            return drop(args.root, args.drop, args.how)
        if args.held is not None:
            return hold(args.root, args.held, args.stopgap, args.tried)
        if args.says is not None:
            return begin(args.root, args.says, argv, args.shows, args.times, args.timeout, args.limit, args.text, args.source, args.quote)
        return overview(args.root)
    group.set_defaults(func=execute)

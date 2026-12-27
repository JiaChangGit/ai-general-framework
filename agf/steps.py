"""The page a new conversation reads first, written after every step of the work.

A rule that asks a model to write decisions down worked in 3 of 12 runs (S24). So the parts a program can know come from a
program: which files changed, and how the last test ended. The model adds what only it knows: what was done, why it was
decided so, what comes next and what waits for the user. `agf start step` keeps every step in .agf/steps.jsonl and rewrites
one block of the hand-off file, which therefore stays short. templates/step-hook.py gives that block to a new conversation
in Claude Code, Codex and Antigravity, and stops a turn that changed files and recorded nothing.

Beads (bd 1.4.0) was tried first on 2026-12-25: sound storage, but what a new conversation reads from it is 5 KB of its own
manual and neither the last decision nor the reason (studies/records/beads-trial-2026-12-25.md).
"""

from __future__ import annotations

from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from .common import AgfError, FileLock

LOG, STATE, LAST_RUN, CONFIG = ".agf/steps.jsonl", ".agf/steps", ".agf/last-run.json", ".agf/steps.json"
PLACES = (".ai/HANDOFF.md", "HANDOFF.md", "docs/HANDOFF.md")
SPARE = ".agf/HANDOFF.md"  # when Git tracks the first of them
CUT = f"{STATE}/cut-off.json"
BEGIN, END = "<!-- agf:now（agf start step 會改寫這一段，不要手改） -->", "<!-- /agf:now -->"
# Only whole lines count as markers: a sentence that mentions them once made the block swallow the user's own rules (review 2026-12-25).
BLOCK = re.compile(rf"^{re.escape(BEGIN)}[ \t]*\r?\n(?:(?!{re.escape(BEGIN)}).*\n)*?{re.escape(END)}[ \t]*(?:\r?\n|\Z)", re.M)
MARKERS = re.compile(rf"^(?:{re.escape(BEGIN)}|{re.escape(END)})[ \t\r]*$", re.M)
SAID = 600             # characters of the last message that are kept when a conversation is cut off
# In a model's last words, which nobody looks at before they are kept: also a line that only talks about a password or hands one over.
HANDS_OVER = re.compile(r"(?i)passw|passphrase|\bpwd\b|密碼|口令|authorization\s*:|\bcurl\b.*\s-(?:u|-user)\b|\b(?:token|secret|api[ _-]?key)\s*(?:is|=|:|是|為)")
LONGEST = 240          # characters in one entry: the page is read at the start of every conversation
DONE_SHOWN, WHY_SHOWN, NAMES_SHOWN = 3, 6, 6
FILES = 60_000         # a larger tree is compared by its commit and its status only
HOOK_SECONDS = 8.0     # all Git calls of one hook together; the hosts stop a hook later than that


def _git(repo: Path, *argv: str, until: float | None = None, given: str | None = None) -> str | None:
    """Git's output, or None when it fails or the time is used up."""
    left = 60.0 if until is None else until - time.monotonic()
    if left < 0.2:
        return None
    try:
        # As bytes: read as text, a file name that holds a carriage return would come back as another name.
        done = subprocess.run(["git", "-C", str(repo), *argv], input=None if given is None else given.encode("utf-8", "surrogateescape"),
                              capture_output=True, timeout=left)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.decode("utf-8", "surrogateescape") if done.returncode == 0 else None


def find_root(start: str | Path) -> Path | None:
    """The nearest folder from here upwards that AGF was put into."""
    here = Path(start).resolve()
    return next((folder for folder in (here, *here.parents) if (folder / ".agf").is_dir() and folder != Path.home()), None)


def config(root: Path) -> dict:
    """.agf/steps.json, optional: page (the hand-off file), repos (Git projects to watch), hooks ("off" silences the hook)."""
    try:
        value = json.loads((root / CONFIG).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise AgfError(f"Cannot read {root / CONFIG}: {exc}") from exc
    known = {"page": str, "repos": list, "hooks": str}
    if not isinstance(value, dict) or any(key not in known or not isinstance(entry, known[key]) for key, entry in value.items()):
        raise AgfError(f'{CONFIG} may hold "page" (text), "repos" (a list of folders) and "hooks" ("off").')
    return value


def repos(root: Path, settings: dict) -> list[Path]:
    if "repos" in settings:
        return [folder for name in settings["repos"] if (folder := (root / name).resolve()).is_dir()]
    return [root] if _git(root, "rev-parse", "--git-dir") is not None else []


def _tracked(path: Path) -> bool:
    """Whether Git knows this file: what is written there goes out with the next commit."""
    folder = next(above for above in path.parents if above.is_dir())
    return bool(_git(folder, "--literal-pathspecs", "ls-files", "--", str(path)))


def page_path(root: Path, settings: dict) -> Path:
    """The hand-off file that holds the page. One that Git tracks is left alone: the page may name things that are not public."""
    if name := settings.get("page"):
        target = (root / name).resolve()
        if root.resolve() not in target.parents:
            raise AgfError(f'"page" in {CONFIG} must be a file in this project: {name}')
        return target
    for name in PLACES:
        if (root / name).is_file() and not _tracked(root / name):
            return root / name
    return root / (SPARE if _tracked(root / PLACES[0]) else PLACES[0])


def files_now(repo: Path, skip: Path | None = None, until: float | None = None) -> dict[str, str] | None:
    """Every file Git sees, with the hash of what is in it now. A commit alone changes nothing here: the same files with the
    same content give the same answer before and after it. None when Git gave no answer."""
    tree = _git(repo, "ls-tree", "-r", "-z", "HEAD", until=until) if _git(repo, "rev-parse", "-q", "--verify", "HEAD", until=until) else ""
    status = _git(repo, "status", "--porcelain=v1", "-z", "-uall", "--no-renames", "--", ".", until=until)
    inside = _git(repo, "rev-parse", "--show-prefix", until=until)
    if tree is None or status is None or inside is None:
        return None
    inside = inside.rstrip("\n")  # status names files from the top of the repository, ls-tree from this folder
    found = {}
    for line in tree.split("\0"):
        head, _, name = line.partition("\t")
        if name and not head.startswith("160000"):  # a submodule has a state of its own
            found[name] = head.split()[2]
    if len(found) > FILES:
        return {"HEAD": (_git(repo, "rev-parse", "HEAD^{tree}", until=until) or "").strip(), "status": hashlib.sha256(status.encode("utf-8", "surrogateescape")).hexdigest()}
    plain = []
    for entry in status.split("\0"):
        name = entry[3:].removeprefix(inside)
        path = repo / name
        if not name or path == skip or name.startswith((".agf/", ".ai/")):
            continue
        if path.is_symlink():
            found[name] = "link " + os.readlink(path)
        elif path.is_file():
            plain.append(name)
        elif not path.is_dir():
            found.pop(name, None)
    if skip is not None:
        found.pop(skip.relative_to(repo).as_posix() if repo in skip.parents else "", None)
    odd = [name for name in plain if (inside + name).startswith('"') or "\n" in inside + name or name.endswith("\r")]  # a list on stdin cannot hold these
    listed = [name for name in plain if name not in odd]
    # Git reads the names on stdin from the top of the repository, and those among its arguments from this folder.
    for names, hashes in ((listed, listed and _git(repo, "hash-object", "--stdin-paths", until=until, given="".join(f"{inside}{name}\n" for name in listed))),
                          (odd, odd and _git(repo, "hash-object", "--", *odd, until=until))):
        if names and len((hashes or "").split()) != len(names):
            return None  # a file went away in between; the next look sees it
        found.update(zip(names, hashes.split() if names else ()))
    return found


def snapshot(root: Path, settings: dict, until: float | None = None) -> dict | None:
    """What every watched project holds now: {project: {file: hash}}."""
    page, result = page_path(root, settings), {}
    for repo in repos(root, settings):
        files = files_now(repo, page, until)
        if files is None:
            return None
        result[repo.name if repo != root else "."] = files
    return result


def changed(before: dict | None, after: dict) -> list[str]:
    """The files that differ, with the project's name in front where there are several."""
    before, names = before or {}, []
    for project, files in after.items():
        old = before.get(project)
        if old is None:
            continue
        names += [name if project == "." else f"{project}/{name}" for name in sorted(old.keys() | files.keys()) if old.get(name) != files.get(name)]
    return names


def _save(path: Path, value) -> None:
    """Readable by the owner only, and never half written."""
    for folder in (path.parent, path.parent.parent):
        if folder.is_symlink():
            raise AgfError(f"{folder} is a link; nothing was saved there.")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".agf-tmp-")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", errors="surrogateescape", newline="") as stream:
            stream.write(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
        if path.exists():
            os.chmod(temporary, path.stat().st_mode & 0o777)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="surrogateescape"))
    except (OSError, ValueError):
        return None


def steps(root: Path) -> list[dict]:
    try:
        lines = (root / LOG).read_text(encoding="utf-8").split("\n")
    except FileNotFoundError:
        return []
    found = []
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue  # a line cut off by a crash; the others still hold
        if isinstance(entry, dict) and entry.get("done"):
            found.append(entry)
    return found


def waiting(entries: list[dict]) -> list[str]:
    """What still waits for the user: it stays on the page until a step says that it was answered."""
    left: list[str] = []
    for entry in entries:
        left = [text for text in left if text not in entry.get("answered", [])]
        left += [text for text in entry.get("wait", []) if text not in left]
    return left


def _clean(kind: str, values) -> list[str]:
    from .ask import looks_secret
    texts = [" ".join(str(value).split()) for value in values or []]
    if kind in ("why", "wait"):
        texts = [text for text in texts if text]  # Codex wrote --why "" for "no new decision"
    for text in texts:
        if not text:
            raise AgfError(f"--{kind} needs a text.")
        if len(text) > LONGEST:
            raise AgfError(f"--{kind} holds {len(text)} characters, at most {LONGEST}: this page is read at the start of every conversation. "
                           "Say it shorter, or write the details into a file of the project and name that file here.")
        if looks_secret(text):
            raise AgfError(f"--{kind} looks as if it holds a key or a password. Nothing was recorded; leave it out.")
        if "agf:now" in text:
            raise AgfError(f"--{kind} may not hold the page's own marker agf:now.")
    return texts


def _plain(text: str) -> str:
    """What a program found (a commit's subject, a file name, a command) on one line, without what could end a comment or a code span."""
    return " ".join(re.sub(r"<!--|-->|`", " ", text).split())


def _clock(stamp: str) -> str:
    return stamp[5:16].replace("T", " ")


def render(entries: list[dict], state: dict) -> str:
    """The block for the hand-off file. Its reader has seen nothing else."""
    last = entries[-1]
    lines = [BEGIN, "## 現在", "", "**停在哪**", ""]
    lines += [f"- {_clock(entry['at'])}　{'；'.join(entry['done'])}" for entry in reversed(entries[-DONE_SHOWN:])]
    lines += ["", "**接著做**", ""] + [f"{number}. {text}" for number, text in enumerate(last["next"], 1)]
    left = waiting(entries)
    lines += ["", "**在等使用者**", ""] + ([f"{number}. {text}" for number, text in enumerate(left, 1)] or ["- 沒有"])
    reasons = [(entry["at"], text) for entry in entries for text in entry.get("why", [])]
    if reasons:
        lines += ["", "**為什麼這樣決定**", ""] + [f"- {_clock(at)}　{text}" for at, text in reversed(reasons[-WHY_SHOWN:])]
    names = last.get("files", [])
    facts = [f"上一步改了 {len(names)} 個檔：{'、'.join(f'`{_plain(name)}`' for name in names[:NAMES_SHOWN])}{'…' if len(names) > NAMES_SHOWN else ''}"] if names else []
    if test := last.get("test"):
        facts.append(f"最後一次檢查 `{_plain(test['command'])}`：{'通過' if test['passed'] else '**時間到，沒有跑完**' if test.get('timed_out') else '**沒有通過**'}（{_clock(test['at'])}）" + ("，之後檔案又改過" if test.get("stale") else ""))
    else:
        facts.append("沒有用 `agf check run` 跑過檢查")
    if last.get("unproved"):
        facts.append("上一步說修好了，但**沒有檢查紀錄**：先重跑會出錯的命令再相信；只是錯字、連結這類小錯就沒關係")
    facts += [f"{name}：分支 `{place['branch']}`，HEAD `{place['head']}`" for name, place in state.items()]
    lines += ["", "**程式查到的**", ""] + [f"- {fact}" for fact in facts]
    if len(entries) > DONE_SHOWN or len(reasons) > WHY_SHOWN:
        lines += ["", f"更早的 {len(entries)} 步都在 `{LOG}`。"]
    return "\n".join([*lines, END]) + "\n"


def _places(root: Path, settings: dict) -> dict:
    found = {}
    for repo in repos(root, settings):
        found[repo.name] = {"branch": _plain(_git(repo, "branch", "--show-current") or "") or "（detached）",
                            "head": _plain(_git(repo, "log", "-1", "--format=%h %s") or "")[:80] or "（還沒有 commit）"}
    return found


def _page_text(page: Path) -> str:
    """The hand-off file as it is, checked before anything is recorded: whatever stands in the way must not leave half a step behind."""
    if page.is_symlink():
        raise AgfError(f"{page} is a link; nothing was recorded.")
    try:
        text = page.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return "# 交接\n"
    except UnicodeDecodeError as exc:
        raise AgfError(f"{page} is not UTF-8, so nothing was recorded. Save it as UTF-8 and run the command again.") from exc
    blocks = len(BLOCK.findall(text.removeprefix("\ufeff")))
    if blocks > 1 or len(MARKERS.findall(text.removeprefix("\ufeff"))) != 2 * blocks:
        raise AgfError(f"{page} holds a broken or a second agf:now block, so nothing was recorded. Remove its marker lines (<!-- ... agf:now ... -->) and run the command again.")
    return text


def _put(page: Path, text: str, block: str) -> None:
    """The block goes where the old one stood, or under the title of the file; the rest of the file is not touched."""
    mark = "\ufeff" if text.startswith("\ufeff") else ""
    text, end = text.removeprefix(mark), "\r\n" if "\r\n" in text else "\n"
    block = block.replace("\n", end)
    if BLOCK.search(text):
        text = BLOCK.sub(lambda _: block, text)
    else:
        title = re.match(r"\s*# [^\n]*\n", text)
        at = title.end() if title else 0
        rest = text[at:].lstrip("\r\n")
        text = (text[:at] + end if at else "") + block + (end + rest if rest.strip() else "")
    _save(page, mark + text)


def _command_shown(command: list[str]) -> str:
    """The command for the page, without a password that is written into it."""
    from .ask import looks_secret
    text = " ".join(command)
    if looks_secret(text):
        return "（內容像金鑰，沒有記）"
    if {Path(word).name for word in command} & {"mysql", "mysqldump", "mysqladmin", "mariadb", "mariadb-dump", "sshpass", "7z", "7za", "zip", "rar", "unrar"}:
        text = re.sub(r"(?<=\s)-[pP]\s*\S+", "-p…", text)
    return re.sub(r"(?i)(--?[\w-]*(?:pass|token|secret)[\w-]*[= ])\S+", r"\1…", text)[:120]


def note_run(root: str | Path, command: list[str], result: dict) -> None:
    """`agf check run` leaves how the command ended, so that the next step can say it. A project without AGF gets no file."""
    place = find_root(root)
    if place is None or not command:
        return
    try:
        settings = config(place)
        _save(place / LAST_RUN, {"command": _command_shown(command), "passed": result.get("exit_code") == 0 and not result.get("timed_out"), "timed_out": bool(result.get("timed_out")),
                                 "at": datetime.now().astimezone().isoformat(timespec="seconds"), "files": _key(snapshot(place, settings, time.monotonic() + 5))})
    except (OSError, AgfError):
        pass  # the command itself ran; a missing note only means that the page cannot name it


def _checked(last: dict | None, state) -> bool:
    """Whether the last `agf check run` passed on the files as they are now."""
    return bool(last and last.get("passed") and state is not None and last.get("files") == _key(state))


def _key(state) -> str | None:
    return None if state is None else hashlib.sha256(json.dumps(state, sort_keys=True).encode("utf-8", "surrogateescape")).hexdigest()


def record(root: str | Path, done=(), why=(), next_steps=(), wait=(), answered=()) -> dict:
    """Keep one step and rewrite the page. Without anything to record, show the page."""
    place = find_root(root)
    if place is None:
        raise AgfError(f"No AGF in {Path(root).resolve()} or above it. Put it in with: agf install FOLDER")
    settings = config(place)
    if not any((done, why, next_steps, wait, answered)):
        page = page_path(place, settings)
        found = BLOCK.search(_shown(page))
        return {"status": "SHOWN" if found else "NOTHING_RECORDED", "page": str(page), "now": found[0] if found else "", "steps": len(steps(place))}
    if not done or not next_steps:
        raise AgfError('A step needs --done and --next, for example: agf start step --done "..." --why "..." --next "..." . '
                       'When nothing is left, say so: --next "這件事做完了，等使用者說下一件"')
    log = place / LOG
    if log.is_symlink() or log.parent.is_symlink() or (place / STATE).is_symlink():
        raise AgfError(f"{log} is a link; nothing was recorded.")
    with FileLock(place / STATE / "lock"):  # two conversations in one folder: each step must see the one before it
        return _record(place, settings, done, why, next_steps, wait, answered)


def _shown(page: Path) -> str:
    try:
        return page.read_text(encoding="utf-8-sig", errors="replace")
    except FileNotFoundError:
        return ""


def _record(place: Path, settings: dict, done, why, next_steps, wait, answered) -> dict:
    page = page_path(place, settings)
    if _tracked(page):
        raise AgfError(f'Git tracks {page}, and this page may name things that are not public, so nothing was recorded. Name another file as "page" in {CONFIG}.')
    text, left = _page_text(page), waiting(steps(place))
    if any(not 1 <= number <= len(left) for number in answered):
        raise AgfError(f"--answered takes a number from the page, 1 to {len(left)}." if left else "Nothing waits for the user, so there is nothing to answer.")
    gone = [left[number - 1] for number in answered]
    entry = {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "done": _clean("done", done), "why": _clean("why", why),
             "next": _clean("next", next_steps), "wait": _clean("wait", wait), "answered": gone}
    state = snapshot(place, settings)
    before = _load(place / STATE / "last.json") or _load(place / STATE / "first.json")
    entry["files"] = changed(before, state)[:200] if state is not None else []
    if test := _load(place / LAST_RUN):
        entry["test"] = {key: test.get(key) for key in ("command", "passed", "at")} | ({"timed_out": True} if test.get("timed_out") else {}) | ({"stale": True} if test.get("files") != _key(state) else {})
    if any(claims(text) for text in entry["done"]) and not _checked(_load(place / LAST_RUN), state):
        entry["unproved"] = True
    log = place / LOG
    whole = not log.is_file() or not log.stat().st_size or log.read_bytes().endswith(b"\n")  # a crash can cut the last line off
    with open(log, "a", encoding="utf-8", newline="\n", opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
        stream.write(("" if whole else "\n") + json.dumps(entry, ensure_ascii=False).encode("utf-8", "replace").decode("utf-8") + "\n")
    entries = steps(place)
    block = render(entries, _places(place, settings))
    _put(page, text, block)
    if state is not None:
        _save(place / STATE / "last.json", state)
        (place / CUT).unlink(missing_ok=True)
    result = {"status": "RECORDED", "page": str(page), "now": block, "files": entry["files"], "steps": len(entries)}
    if (test := entry.get("test")) and not test["passed"]:
        result["meaning"] = f"The last check ({test['command']}) " + ("ran out of time (agf check run --timeout SECONDS gives it more)" if test.get("timed_out") else "did not pass") + ", and the page says so."
    if entry.get("unproved"):
        result["proof"] = ("This step says that something is fixed, and there is no record of a check on these files; the page says so. Run the command that went wrong and the project's tests "
                           "through agf check run, or say in --done how it was checked. For a small mistake (typing error, link, looks) one sentence about the cause is enough.")
    if _git(page.parent, "check-ignore", "-q", page.name) is None and _git(page.parent, "rev-parse", "--git-dir") is not None:
        result["warnings"] = [f"Git sees {page.name}: do not commit it to a public project without reading it (agf check traces exclude keeps it out)."]
    return result


# ---- what the hook asks -------------------------------------------------------------------------------------------------

OPENING = """[agf] 這是新的對話，這個專案有做到一半的事。下面是交接檔 `{page}` 的「現在」。
{action}{drift}

{block}"""
ASK_FIRST = ("這一則回覆只做一件事：說三行（停在哪、接著做什麼、有沒有事在等使用者），然後結束這一輪，等使用者點頭。他第一句已經講清楚要做什麼，或只說「繼續」，也一樣等。"
             "在他回覆以前不改任何檔案，改檔案的工具會被擋。他只是問一個問題時，先直接回答，再附上那三行。點頭以後，先讀交接檔的其他部分，再開始。")
WAIT = ("[agf] 還不能動手，現在只能看檔案：這是新的對話，使用者要先聽到三行（停在哪、接著做什麼、有沒有事在等他）並且點頭。現在就說那三行，結束這一輪。"
        "不要改用別的方法去改檔案；他回覆以後，這個限制自動解除。")
UNATTENDED = "現在沒有人可以回答：不用等點頭，先讀交接檔的其他部分，照「接著做」直接開始。"
COMPACTED = "這是同一個對話（剛被壓縮或重新打開），同一件事繼續做，不用重新等使用者點頭。"
MISSING = ("[agf] 這一輪改了 {count} 個檔（{names}），還沒有記進交接。結束前跑一次，換了對話或換了別家的 AI 才接得上：\n"
           '{command} start step --root "{root}" --done "做了什麼" --why "為什麼這樣決定，沒有新的決定就不寫" --next "下一步"\n'
           "需要使用者決定的事加 --wait；他答過的加 --answered 編號。這一步還沒做完，--done 就寫做到哪裡。都是別的對話改的，就不用記。記完，把原本要說的話說完。")


UNPROVED = ("[agf] 你說「{said}」，但這一輪沒有檢查紀錄。跟使用者說清楚是怎麼知道的：\n"
            "- 已經驗證過：說出哪個命令、修之前錯幾次、修之後跑幾次錯幾次，不用重跑。\n"
            "- 還沒驗證：現在跑會出錯的那個命令和專案的測試。跑不了，就改口說「改了，還沒驗證」；只是讓它不再發作、不知道原因，就說「先擋住，還沒修好」。\n"
            "- 修好的程式留在原處，不要為了證明把它改回去；要看舊版怎麼錯，另外複製一份到別的資料夾。\n"
            "- 只是小錯（錯字、連結、外觀），或你說的不是這一輪改的東西：跟使用者說一句原因就好。")


CLAIM = re.compile(r"(?:修好|修復|修正|解決)(?:了|完成|完畢|好了)|(?:已經?|都|全部)(?:修好|修復|修正|解決)|\b(?:is|are|been|now|bug|issue|problem) (?:now )?(?:fixed|resolved)\b|\bI(?:'ve| have)? fixed\b", re.I)
NO_CLAIM = re.compile(r"沒有?|還不|還沒|未|不能|不算|不是|才算|才能|如果|假如|要是|是否|嗎|誤|以為|以前|之前|以後|之後再|等你|\b(?:not|never|if|once|until|when|would|cannot|can't|isn't|wasn't)\b", re.I)


def claims(text: str) -> str | None:
    """The sentence that says something is fixed, or None. What is quoted, asked, denied or still to come is no claim."""
    plain = re.sub(r"```.*?```|`[^`]*`|「[^」]*」|\"[^\"\n]*\"", " ", text, flags=re.S)
    for sentence in re.split(r"[。；！\n;]|(?<=[？?])|\. ", plain):
        if CLAIM.search(sentence) and not NO_CLAIM.search(sentence) and not sentence.rstrip().endswith(("？", "?")):
            return " ".join(re.sub(r"[*#|>]", " ", sentence).split())[:80]
    return None


def _session(root: Path, name: str) -> Path:
    return root / STATE / f"session-{hashlib.sha256(name.encode('utf-8', 'replace')).hexdigest()[:20]}.json"


def _waits(root: Path, session: str) -> Path:
    """There while a new conversation has not yet said its three lines: Codex went straight to work with the text alone (2026-12-25)."""
    return _session(root, session).with_suffix(".waiting")


LOOKS = {"cat", "ls", "head", "tail", "wc", "nl", "stat", "file", "pwd", "cd", "rg", "grep", "diff", "cmp", "tree", "true", "echo", "printf", "date", "which", "type",
         "[", "[[", "test", "sort", "find", "cut", "tr", "basename", "dirname", "realpath", "readlink", "du", "df", "jq", "sha256sum", "read", "sleep",
         "get-content", "get-childitem", "get-item", "get-location", "set-location", "select-string", "test-path"}
WRITES = {"rg": r"--pre|--hostn", "sort": r"-[^-]*o|--[oc]", "tree": r"-[^-]*o", "file": r"-[^-]*C|--c", "date": r"-[^-]*s|--s", "find": r"-(?:delete|exec|ok|fprint|fls)"}
GIT_LOOKS = {"status", "log", "diff", "show", "ls-files", "ls-tree", "rev-parse", "rev-list", "blame", "grep", "describe", "merge-base", "check-ignore", "shortlog",
             "cat-file", "show-ref", "--version"}
GIT_LISTS = {"branch": r"-[arv]+|--(?:all|list|remotes|verbose|show-current)", "remote": r"-v|--verbose", "tag": r"-l|--list|-n\d*"}  # with these words only
GIT_FIRST = {"stash": {"list", "show"}, "worktree": {"list"}, "config": {"--get", "--get-all", "--list", "-l"}, "reflog": {"show"}}  # with one of these first
SED_PLACE = r"(?:\d+|\$|/[^/\\\n]*/)"
SHELL_WORDS = {"then", "do", "else", "elif", "if", "while", "until", "!", "{", "}", "fi", "done", "time"}
INTO_NOTHING = re.compile(r">{1,2}[ \t]*(?:/dev/null|\$null)(?![\w./-])|>&[ \t]*(?:\d|-)(?!\w)")


def _commands(line: str, powershell: bool) -> list[list[str]] | None:
    """The commands of a shell line, each as its words without quotes. None when the line holds what this reader does not
    follow: a substitution, a redirection into a file, a here-document, a quote that stays open."""
    if powershell and re.search("[\u2018-\u201f]", line):
        return None  # PowerShell takes curly quotes for quotes
    found, word, at = [[]], None, 0
    while at < len(line):
        mark = line[at]
        if mark in "'\"":
            text, at = "", at + 1
            while line[at:at + 1] != mark:
                if at >= len(line) or mark == '"' and (line[at] == "`" or line.startswith("$(", at)):
                    return None
                if mark == '"' and line[at] == "\\" and not powershell and line[at + 1:at + 2] in ('"', "\\", "$", "`"):
                    at += 1
                text, at = text + line[at], at + 1
            word, at = (word or "") + text, at + 1
        elif mark == "\\" and not powershell:
            word, at = (word or "") + line[at + 1:at + 2].strip("\n"), at + 2
        elif mark == "`" or line.startswith(("$(", "$'", "<(", "<<"), at):
            return None
        elif mark == "#" and word is None:
            at = line.find("\n", at) if "\n" in line[at:] else len(line)
        elif mark == ">" or line.startswith("&>", at):
            nothing = INTO_NOTHING.match(line, at + (mark == "&"))
            if not nothing:
                return None
            word, at = None if (word or "").isdigit() else word, nothing.end()
        elif mark in " \t\r\n;&|()<":
            if word is not None:
                found[-1].append(word)
            if mark in "\n;&|()":
                found.append([])
            word, at = None, at + 1
        else:
            word, at = (word or "") + mark, at + 1
    if word is not None:
        found[-1].append(word)
    return found


def _git_looks(words: list[str]) -> bool:
    while words and words[0] in ("-C", "-P", "--no-pager", "--no-optional-locks"):
        words = words[2 if words[0] == "-C" else 1:]
    if not words or any(re.match(r"--(?:ou|ext|textc|filters|open)|-O", word) for word in words[1:]):
        return False  # these write a file or start a program
    name, given = words[0], words[1:]
    return (name in GIT_LOOKS or name in GIT_LISTS and all(re.fullmatch(GIT_LISTS[name], word) for word in given)
            or bool(given) and given[0] in GIT_FIRST.get(name, ()))


def _looks(words: list[str]) -> bool:
    while words and words[0] in SHELL_WORDS:
        words = words[1:]
    if words[:1] == ["rtk"]:  # it runs what follows and shortens the output; its own `test` runs a program
        words = words[2:] if words[1:2] == ["proxy"] else words[1:]
        if words[:1] == ["test"]:
            return False
    if not words or words[0] == "for":
        return True
    name, given = re.sub(r"^/(?:usr/)?bin/", "", words[0]), words[1:]
    if name == "git":
        return _git_looks(given)
    if name == "sed":
        return len(given) > 1 and given[0] == "-n" and not any(word.startswith("-") for word in given[2:]) and bool(
            re.fullmatch(rf"(?:{SED_PLACE}(?:,(?:{SED_PLACE}|\+\d+))?p;?)+", given[1]))
    if name == "uniq":
        return all(word.startswith("-") for word in given)  # a second name is where it writes
    if name == "command":
        return given[:1] in (["-v"], ["-V"])
    return name.lower() in LOOKS and not (name in WRITES and any(re.match(WRITES[name], word) for word in given))


def only_looks(command: str, powershell: bool = False) -> bool:
    """Whether a shell line does nothing but read. It errs on the side of no: then the model says its three lines first, no more."""
    commands = _commands(command, powershell)
    return commands is not None and all(_looks(words) for words in commands)


def too_early(root: Path, session: str, command: str | None = None, powershell: bool = False) -> str | None:
    """Before a tool changes a file, or a shell runs `command`: why it has to wait, or None."""
    if not session or not _waits(root, session).exists() or command is not None and only_looks(command, powershell):
        return None
    return WAIT


def spoken(root: Path, session: str) -> None:
    """The first turn is over, so the next thing that comes is the user's answer."""
    if session:
        _waits(root, session).unlink(missing_ok=True)


def opening(root: Path, session: str, source: str = "startup", host: str = "", command: str = "agf") -> str | None:
    """For the start of a conversation: remember what the files hold now, and give the page to the model."""
    settings = config(root)
    if settings.get("hooks") == "off":
        return None
    until = time.monotonic() + HOOK_SECONDS
    state = snapshot(root, settings, until)
    if state is not None:
        folder = root / STATE
        if session and not (source in ("resume", "compact") and _session(root, session).exists()):
            _save(_session(root, session), state)
        if not (folder / "last.json").exists() and not (folder / "first.json").exists():
            _save(folder / "first.json", state)
        for old in folder.glob("session-*"):
            if old.stat().st_mtime < time.time() - 7 * 86400:
                old.unlink(missing_ok=True)
    page = page_path(root, settings)
    found = BLOCK.search(_shown(page))
    cut, drift = _load(root / CUT), ""
    if cut:
        drift = f"\n{_clock(cut['at'])} {cut['why']}，那時有 {cut['count']} 個檔還沒記成一步（{'、'.join(cut['files'])}{'…' if cut['count'] > len(cut['files']) else ''}）。" + (
            f"最後說的話（自動留下的，沒有核對過）：\n{cut['said']}" if cut["said"] else "")
    if not found:
        return f"[agf] 這個專案還沒有交接的那一頁，但有做到一半的事。{drift.strip()}" if cut else None
    last = _load(root / STATE / "last.json")
    if state is not None and last and (names := changed(last, state)):
        drift += (f"\n這一頁寫好以後，又有 {len(names)} 個檔變了（{'、'.join(names[:NAMES_SHOWN])}{'…' if len(names) > NAMES_SHOWN else ''}）："
                 "以實際的檔案為準，並在三行裡告訴使用者。")
    from .alerts import monthly
    if source not in ("resume", "compact") and (news := monthly()):
        drift += f"\n{news}"
    action = COMPACTED if source in ("compact", "resume") else UNATTENDED if os.environ.get("AGF_UNATTENDED") == "1" else ASK_FIRST
    if action is ASK_FIRST and session:
        _save(_waits(root, session), "")
    elif action is COMPACTED:
        spoken(root, session)  # the user stopped the first turn, so its end never came
    name = page.relative_to(root).as_posix()
    # Claude Code loads what CLAUDE.md names with an @ by itself; the same page a second time would only cost tokens.
    entry = root / "CLAUDE.md"
    there = host == "claude" and entry.is_file() and re.search(rf"^@(?:\./)?{re.escape(name)}\s*$", entry.read_text(encoding="utf-8", errors="replace"), re.M)
    return OPENING.format(page=name, action=action, drift=drift, block="（那一頁已經由 CLAUDE.md 讀進來了。）" if there else found[0].strip())


def cut_off(root: Path, why: str, said: str = "") -> None:
    """The limit is reached or the conversation is about to be shortened, and changed files are not in any step yet: keep what a
    program can know for the next conversation. Only on this computer, not on the page, which may be in Git; the next step ends it."""
    settings = config(root)
    if settings.get("hooks") == "off":
        return
    from .ask import private_lines
    said = said.encode("utf-8", "replace").decode("utf-8")  # half a character would stop the whole note
    state, before = snapshot(root, settings, time.monotonic() + HOOK_SECONDS), _load(root / STATE / "last.json") or _load(root / STATE / "first.json")
    names = changed(before, state) if state is not None and before else []
    if names:
        private = private_lines(said)
        kept = "\n".join("（這一行像金鑰或密碼，沒有留）" if number in private or HANDS_OVER.search(line) else line for number, line in enumerate(said.split("\n"), 1)).strip()
        if not (root / STATE / ".gitignore").exists():
            _save(root / STATE / ".gitignore", "*\n")  # a project may not exclude .agf/ itself
        _save(root / CUT, {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "why": why, "files": names[:NAMES_SHOWN], "count": len(names),
                           "said": kept if len(kept) <= SAID else "…" + kept[-SAID:]})


def missing(root: Path, session: str, command: str, said: str = "", over: bool = True) -> str | None:
    """For the end of a turn: what to say when this conversation changed files and no step tells about them, or when the model
    said (`said`: its last message, where the host gives it) that something is fixed and no program proved it in this turn. Not `over`: a text is complete, but the turn may go on, so only
    what was said counts and the turn is not closed."""
    settings = config(root)
    if settings.get("hooks") == "off" or not session or not over and not claims(said):
        return None
    state = snapshot(root, settings, time.monotonic() + HOOK_SECONDS)
    if state is None:
        return None
    file = _session(root, session)
    began, turn = _load(file), _load(file.with_suffix(".turn"))
    if over:
        _save(file.with_suffix(".turn"), {"at": time.time(), "key": _key(state)})
    if began is None:  # the hook came in the middle of a conversation: start judging from here
        _save(file, state)
        return None
    turn = turn or {"at": file.stat().st_mtime, "key": _key(began)}
    if _key(state) == turn["key"]:
        asks = []  # nothing changed in this turn
    elif (sentence := claims(said)) and not _checked(_load(root / LAST_RUN), state):
        asks = [UNPROVED.format(said=sentence)]
    else:
        asks = []
    if not over:
        return asks[0] if asks else None
    path = root / STATE / "last.json"
    last = _load(path)
    if _key(state) not in (_key(began), _key(last)):
        names = changed(last if last and path.stat().st_mtime > file.stat().st_mtime else began, state)
        if names:
            asks.append(MISSING.format(count=len(names), names="、".join(names[:NAMES_SHOWN]) + ("…" if len(names) > NAMES_SHOWN else ""), command=command, root=root))
    return "\n\n".join(asks) or None


def register(subparsers) -> None:
    group = subparsers.add_parser("step", help="Record one finished step and rewrite the page a new conversation reads first; without options, show the page")
    group.add_argument("--done", action="append", default=[], help="what was done in this step (repeatable)")
    group.add_argument("--why", action="append", default=[], help="a decision and its reason (repeatable)")
    group.add_argument("--next", dest="next_steps", action="append", default=[], help="what comes next, in order (repeatable); replaces the earlier list")
    group.add_argument("--wait", action="append", default=[], help="what only the user can decide or do (repeatable); it stays on the page until it is answered")
    group.add_argument("--answered", action="append", type=int, default=[], metavar="NUMBER", help="the number of a waiting matter that the user has settled (repeatable)")
    group.add_argument("--root", default=".", help="Project folder (default: the current folder)")
    group.set_defaults(func=lambda a: record(a.root, a.done, a.why, a.next_steps, a.wait, a.answered))

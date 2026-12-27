"""Take AGF off a whole computer: show what is there, ask once about the person's own records, then remove and say what is left.

`agf install uninstall --target PROJECT` cleans one project. What AGF keeps outside projects (the guard in the settings of the
AI tools, downloaded programs, indexes, state, backups) stayed without a word, so nobody could leave completely (2026-12-27).
Two rules decide the doubtful cases: a file goes only when AGF is known to make it, and an answer that is not clear keeps things."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import unquote

from . import backup, connect, grants, lessons, manage, outside, profiles, recall
from .commands import language, say
from .common import AgfError, json_text, user_folder
from .show import launcher

SKIP = {"node_modules", "snap", "AppData", "Library", "__pycache__", "venv"}
DEPTH, SECONDS = 5, 20
AI_SIGNS = ("CLAUDECODE", "CODEX_SANDBOX", "CODEX_THREAD_ID", "GEMINI_CLI", "OPENCODE")
SETTINGS = (".claude/settings.json", ".claude/settings.local.json", ".codex/hooks.json", ".agents/hooks.json", "opencode.json")
GUARD = "claude-guard-hook.py"
OURS = (GUARD, "templates/step-hook.py", "templates/opencode-step-plugin.js")
RECORDS = {".agf/steps.jsonl", ".agf/steps/", ".agf/HANDOFF.md", ".agf/lessons/", ".agf/profile.json", ".ai/HANDOFF.md"}  # what `agf start` and `agf install profile` write
YES, NO = {"y", "yes", "好", "好的", "對", "是", "要", "ok"}, {"n", "no", "不", "不要", "不用", "不留", "否"}


def _slashes(text: str) -> str:
    return text.replace("\\\\", "/").replace("\\", "/")


def _text(path: Path) -> str:
    try:
        return _slashes(path.read_text(encoding="utf-8-sig", errors="replace"))
    except OSError:
        return ""


def search(extra=(), home: Path | None = None) -> dict:
    """Projects in the home folder that have AGF, settings of single folders that start one of its programs, and whether the search came to its end."""
    home, end = (home or Path.home()).resolve(), time.monotonic() + SECONDS
    apart = {path.resolve() for path in map(connect.place, manage.HOSTS)}
    found, settings, whole = {Path(item).resolve() for item in extra}, set(), True

    def look(here: Path) -> None:
        if here == manage.SOURCE:
            return
        if (here / manage.MANIFEST).is_file():
            found.add(here)
        settings.update(path for path in (here / name for name in SETTINGS) if path.is_file() and path.resolve() not in apart and any(name in _text(path) for name in OURS))
    for folder, names, _ in os.walk(home):
        here = Path(folder)
        look(here)
        names[:] = [] if len(here.relative_to(home).parts) >= DEPTH else sorted(name for name in names if not name.startswith(".") and name not in SKIP and here / name != manage.SOURCE)
        if time.monotonic() > end:
            whole = False
            break
    for item in list(found):
        look(item)
    return {"projects": sorted(found), "settings": sorted(settings), "whole": whole}


def fetched() -> list[tuple[str, Path]]:
    """What AGF can fetch or build again; it goes without a question."""
    return [(say("下載的工具", "downloaded programs"), outside.shelf()), (say("搜尋用的索引", "search indexes"), user_folder("XDG_CACHE_HOME", ".cache") / "agf"),
            (say("執行狀態", "state of past runs"), grants.STATE)]


def records() -> list[tuple[str, Path]]:
    """What a person or a model wrote, and copies of files that may exist nowhere else. The backups are last: they go only when all went well."""
    return [(say("喜好和回答過的設定", "preferences and answers"), profiles.user_path().parent), (say("經驗紀錄", "lessons"), lessons.STORE),
            (say("備份（移除、更新和刪檔以前的原檔）", "backups (files as they were before a removal, an update or a deletion)"), backup.BACKUPS)]


def _size(folder: Path) -> str:
    total = 0
    for place, _, names in os.walk(folder):
        for name in names:
            try:
                total += os.lstat(os.path.join(place, name)).st_size
            except OSError:
                pass
    return f"{total / 1_000_000:,.0f} MB" if total >= 1_000_000 else f"{max(1, round(total / 1000))} KB"


def _there(rows) -> list[tuple[str, Path]]:
    return [(what, path) for what, path in rows if path.is_dir()]


def _delete(folder: Path) -> None:
    ours = folder.name == "agf" or folder.name in ("tools", "lessons", "backups") and folder.parent.name == "agf" or folder == profiles.user_path().parent
    if not folder.is_absolute() or not ours or folder.is_symlink() or (folder / ".git").exists() or folder.resolve() in (Path.home().resolve(), manage.SOURCE):
        raise AgfError(say("它是一個連結，或看起來不是 AGF 建的資料夾，所以沒有刪", "it is a link, or does not look like a folder that AGF made, so it was not deleted"))

    def writable(function, path, _):
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD | (stat.S_IEXEC if os.path.isdir(path) else 0))
        function(path)
    shutil.rmtree(folder, **{"onexc" if sys.version_info >= (3, 12) else "onerror": writable})
    try:
        if folder.parent.name == "agf":
            folder.parent.rmdir()  # only when nothing else is in it
    except OSError:
        pass


def _without_ours(data: dict) -> bool:
    """Take out the hooks that start a program of AGF and the plugin of OpenCode, and the lists that are empty because of that. Nothing else
    is touched: the same file name may stand in a permission or a status line of the person (review 2026-12-27)."""
    def ours(text) -> bool:
        """A whole path into a folder of AGF, or into one that is gone. `python3 templates/step-hook.py` is somebody's own program."""
        for found in re.finditer(r"(?:file://)?((?:[A-Za-z]:)?/[^'\"]*?/)(?:templates|scripts)/(?:" + "|".join(re.escape(name.rpartition("/")[2]) for name in OURS) + ")", unquote(_slashes(str(text)))):
            top = Path(found[1].lstrip("/") if re.match(r"/[A-Za-z]:/", found[1]) else found[1])
            if not top.exists() or (top / "agf/manage.py").is_file() or (top / ".claude-plugin").is_dir():
                return True
        return False
    mine = lambda hook: isinstance(hook, dict) and ours(hook.get("command", ""))
    changed = False
    for outer, group in list(data.items()):
        if not isinstance(group, dict):
            continue
        cut = False
        for event, listed in list(group.items()):
            if not isinstance(listed, list):
                continue
            left = []
            for entry in listed:
                if mine(entry):
                    continue
                if isinstance(entry, dict) and isinstance(entry.get("hooks"), list) and any(map(mine, entry["hooks"])):
                    entry = {**entry, "hooks": [hook for hook in entry["hooks"] if not mine(hook)]}
                    if not entry["hooks"]:
                        continue
                left.append(entry)
            if left != listed:
                cut = changed = True
                group[event] = left
                if not left:
                    del group[event]
        if cut and not group:
            del data[outer]
    if isinstance(data.get("plugin"), list) and any(isinstance(item, str) and ours(item) for item in data["plugin"]):
        data["plugin"], changed = [item for item in data["plugin"] if not (isinstance(item, str) and ours(item))], True
        if not data["plugin"]:
            del data["plugin"]
    return changed


def _disconnect(path: Path) -> bool:
    """Take AGF's part out of a settings file that belongs to the person; everything else in it stays."""
    if not any(name in _text(path) for name in OURS):
        return False
    raw = path.read_bytes()
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except ValueError as error:
        raise AgfError(say("看不懂這個設定檔，裡面還有指到 AGF 的一段，請自己刪掉", "this settings file cannot be read; it still names a program of AGF, so take that part out yourself")) from error
    if not isinstance(data, dict) or not _without_ours(data):
        return False
    backup.save_copy(path, "settings")
    path.write_bytes((b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b"") + json_text(data).encode("utf-8"))
    return True


def _by_an_ai() -> bool:
    return any(os.environ.get(name) for name in AI_SIGNS) or recall.caller() != "unknown"


def _precious(source: Path) -> list[str]:
    """What only the folder of AGF itself holds, so that its deletion would lose it."""
    def ask(*words: str) -> str | None:
        try:
            done = subprocess.run(["git", "-C", str(source), *words], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout.strip() if done.returncode == 0 else None
    status, commits = ask("status", "--porcelain", "--ignored"), ask("log", "--branches", "--not", "--remotes", "--format=%h")
    if status is None or commits is None:
        return [say("Git 沒有回答，看不出裡面有沒有你的東西", "Git gave no answer, so it is not known whether anything of yours is in it")]
    files = [line[3:] for line in status.splitlines() if not line[3:].startswith(".tools/") and "__pycache__" not in line]
    rows = [say(f"你改過或新增的檔：{'、'.join(files[:5])}{'…' if len(files) > 5 else ''}", f"files that you changed or added: {', '.join(files[:5])}{' …' if len(files) > 5 else ''}")] if files else []
    rows += [say(f"還沒推送的 commit：{len(commits.split())} 個", f"commits that were not pushed: {len(commits.split())}")] if commits else []
    rows += [say("用 git stash 收起來的修改", "changes put away with git stash")] if ask("stash", "list") else []
    rows += [say("其他資料夾還在用它（git worktree）", "other folders that depend on it (git worktree)")] if (ask("worktree", "list", "--porcelain") or "").count("worktree ") > 1 else []
    return rows


def _own_folder(waiting: list[str]) -> list[str]:
    """AGF cannot delete the folder it runs from; one line does it. No line while something still starts a program in it or would be lost with it."""
    source = manage.SOURCE
    if waiting:
        return [say(f"先不要刪 {source}：{'、'.join(waiting)} 還連到裡面的守衛。守衛的程式不見了，AI 工具會連普通的命令都擋下。照上面的原因處理好，再執行一次同一行。",
                    f"Do not delete {source} yet: {', '.join(waiting)} still starts the guard in it, and without its program the AI tool refuses even ordinary commands. Repair what is named above and run the same line again.")]
    if ".claude" in source.parts and "plugins" in source.parts:
        return [say("AGF 是用外掛裝的，在 Claude Code 裡輸入：/plugin uninstall agf-skills", "AGF came as a plugin. In Claude Code type: /plugin uninstall agf-skills")]
    if held := _precious(source):
        return [say(f"最後剩 AGF 自己的資料夾 {source}。裡面有刪掉就救不回來的東西，先處理好再自己刪：{'；'.join(held)}。",
                    f"Only the folder of AGF itself is left, {source}. It holds things that cannot be brought back, so see to them before you delete it: {'; '.join(held)}.")]
    line = f'Remove-Item -Recurse -Force "{source}"' if os.name == "nt" else f"rm -rf {manage._quote(source)}"
    return [say("最後一步，刪掉 AGF 自己的資料夾：", "The last step, the folder of AGF itself: ") + line]


def _left_for_the_person() -> list[str]:
    rows = []
    keys = profiles.user_path().parent.parent / "agf"
    if keys.is_dir():
        rows.append(say(f"{keys} 可能有你自己放的金鑰，AGF 沒有看也沒有刪。", f"{keys} may hold keys that you put there; AGF neither read nor deleted it."))
    tool = Path("/usr/local/sbin/agf-grant")
    if os.name != "nt" and tool.exists():
        rows.append(say("臨時授權的工具是用管理員密碼裝的，不要了就自己貼：", "The grant tool was installed with the administrator password; to remove it: ") + f"sudo rm -r {tool} /etc/agf")
    if shutil.which("docker"):
        rows.append(say("用過掃描的話，Docker 裡還有掃描工具的映像檔（gitleaks、trivy、zizmor、semgrep），在 Docker 裡刪。",
                        "If you ran a scan, Docker still holds the images of the scanners (gitleaks, trivy, zizmor, semgrep); delete them there."))
    return rows


def _own_records(root: Path) -> list[str]:
    return [name for name in manage._yours(root) if name in RECORDS]


def plan(extra=()) -> dict:
    found = search(extra)
    named = [connect.look(host) for host in manage.HOSTS]
    return {"projects": [str(path) for path in found["projects"]], "settings": [str(path) for path in found["settings"]], "searched_everything": found["whole"],
            "guard": connect.guarded(), "unreadable": [item["file"] for item in named if item["state"] == "unreadable" and GUARD in _text(Path(item["file"]))],
            "fetched": [{"what": what, "path": str(path), "size": _size(path)} for what, path in _there(fetched())],
            "records": [{"what": say("交接", "hand-off"), "path": str(root / name)} for root in found["projects"] for name in _own_records(root)]
            + [{"what": what, "path": str(path), "size": _size(path)} for what, path in _there(records())]}


def _listing(found: dict, choice: str | None) -> list[str]:
    row = lambda item: f"  {item['what']}{say('：', ': ')}{item['path']}" + (f" ({item['size']})" if "size" in item else "")
    rows = [say("會拿掉：", "This goes:")]
    rows += [say(f"  專案裡的 AGF：{path}", f"  AGF in the project {path}") for path in found["projects"]]
    rows += [say(f"  守衛：{host} 的設定裡那一段", f"  the guard in the settings of {host}") for host in found["guard"]]
    known = {str(Path(root) / name) for root in found["projects"] for name in manage.STEP_HOOKS.values()}  # said with the project already
    rows += [say(f"  設定檔裡 AGF 那一段：{path}", f"  the part of AGF in {path}") for path in found["settings"] if path not in known or GUARD in _text(Path(path))]
    rows += [row(item) for item in found["fetched"]]
    if len(rows) == 1:
        rows.append(say("  沒有找到東西", "  nothing was found"))
    if found["records"]:
        title = {"delete": say("你自己的紀錄，也會刪掉，救不回來：", "Your own records; they are deleted too and cannot be brought back:"), "keep": say("你自己的紀錄，會留著：", "Your own records; they stay:"),
                 None: say("你自己的紀錄，會先問你要不要留：", "Your own records; you are asked whether they stay:")}[choice]
        rows += ["", title, *map(row, found["records"])]
    where = say(f"找過的地方：家目錄往下 {DEPTH} 層，隱藏的資料夾沒有看。專案放在別處的話，加上 --target 專案資料夾，再執行一次。",
                f"Searched: {DEPTH} levels of your home folder, without hidden folders. For a project elsewhere, run this again with --target and its folder.")
    return rows + ["", where + ("" if found["searched_everything"] else say("這次時間到了，沒有找完。", " Time ran out this time, so the search is not complete."))]


def _ask(question: str, hint: str) -> str:
    """yes, no, or nothing clear; also full-width letters, which a Chinese keyboard types."""
    try:
        said = unicodedata.normalize("NFKC", input(f"\n{question} [{hint}] ")).strip().lower().rstrip("。.!！")
    except EOFError:
        return ""
    return "yes" if said in YES else "no" if said in NO else ""


def _in_git(root: Path, name: str) -> bool:
    """Whether the project itself keeps this file; then it is a document of the project and not only a record of AGF. When Git
    refuses to look at the folder, that is no answer, and the file counts as kept. The sandbox of Codex leaves an empty .git in the
    temporary folder: that is no repository."""
    found = [folder / ".git" for folder in (root, *root.parents) if (folder / ".git").exists()]
    try:
        if not any(place.is_file() or any(place.iterdir()) for place in found):
            return False
        return subprocess.run(["git", "-C", str(root), "ls-files", "--error-unmatch", "--", name], capture_output=True, timeout=20).returncode != 1
    except (OSError, subprocess.SubprocessError):
        return True


def _project(path: str, drop: bool, done: dict, attempt) -> None:
    root = Path(path)
    old = manage._manifest(root)
    for name in manage.STEP_HOOKS.values():  # first, while the project can still be found again when one cannot be written
        place = root / name
        entry = (old or {}).get("files", {}).get(name)
        if entry and place.is_file() and manage._sha(place.read_bytes()) != entry["sha256"]:
            attempt(str(place), lambda: _disconnect(place) and done["removed"].append(say(f"{place} 裡 AGF 那一段", f"the part of AGF in {place}")))
    value = manage._uninstall(root, old, True)
    done["removed"].append(say(f"{root}：AGF 裝的 {len(value['remove'])} 個檔", f"{root}: the {len(value['remove'])} files that AGF put there"))
    done["kept"] += [say(f"{root / name}（你改過）", f"{root / name} (you changed it)") for name in value["kept_changed"]]
    done["notes"] += value["notices"]
    left = []

    def erase(place: Path) -> None:
        shutil.rmtree(place) if place.is_dir() else place.unlink()
        done["removed"].append(str(place))
    for name in value["yours"]:
        place = root / name.rstrip("/")
        if drop and name in RECORDS and not place.is_symlink() and not _in_git(root, name):
            attempt(str(place), lambda: erase(place))
        if place.exists():
            left.append(name)
            done["kept"].append(str(place))
    if left and value["yours_seen_by_git"]:
        done["notes"].append(say(f"注意：{root} 的 Git 現在看得到 {'、'.join(left)}。AGF 原本把它們藏起來；不想公開的話，commit 以前先看一下。",
                                 f"Note: Git in {root} now sees {', '.join(left)}. AGF kept them out of Git; look before you commit if they should not become public."))
    for folder in (".agf", ".ai"):
        try:
            (root / folder).rmdir()  # only when it is empty
        except OSError:
            pass


def remove(found: dict, drop: bool) -> dict:
    """One thing after the other; what fails is named and does not stop the rest."""
    done = {"removed": [], "kept": [], "failed": [], "notes": [], "waiting": []}
    os.environ["AGF_LANG"] = language()  # the answer is kept in a file that goes too; without this the last lines were in another language

    def attempt(name: str, action) -> None:
        try:
            action()
        except (AgfError, OSError, ValueError) as error:
            done["failed"].append(f"{name}: {error}")
    for path in found["projects"]:
        attempt(path, lambda: _project(path, drop, done, attempt))
    for row in connect.each(connect.disconnect, found["guard"]):
        if row["state"] in ("connected", "broken", "failed", "unreadable"):
            done["failed"].append(f"{row['tool']}: {row.get('then') or row['why']}")
        else:
            done["removed"].append(say(f"{row['tool']} 的守衛", f"the guard of {row['tool']}"))
    for path in found["settings"]:
        if Path(path).is_file():
            attempt(path, lambda: _disconnect(Path(path)) and done["removed"].append(say(f"{path} 裡 AGF 那一段", f"the part of AGF in {path}")))
    for path in found["unreadable"]:
        done["failed"].append(say(f"{path}：看不懂這個設定檔，裡面還有守衛，請自己拿掉那一段", f"{path}: this settings file cannot be read; it still names the guard, so take that part out yourself"))
    done["waiting"] = sorted({*(connect.look(host)["file"] for host in connect.guarded()), *found["unreadable"], *(path for path in found["settings"] if GUARD in _text(Path(path)))})
    for what, path in _there(fetched()):
        attempt(str(path), lambda: (_delete(path), done["removed"].append(f"{what}{say('：', ': ')}{path}")))
    for what, path in _there(records()):
        if drop and not (path == backup.BACKUPS and done["failed"]):
            attempt(str(path), lambda: (_delete(path), done["removed"].append(f"{what}{say('：', ': ')}{path}")))
        else:
            done["kept"].append(f"{what}{say('：', ': ')}{path} ({_size(path)})" + (say("，因為有東西沒拿掉，先留著", "; it stays because something could not be removed") if drop else ""))
    return done


def _target(given: str) -> list[Path]:
    root = Path(given).resolve()
    if (root / manage.MANIFEST).is_file():
        return [root]
    if given != ".":
        raise AgfError(manage._no_install(root))
    return []


def computer(args) -> dict:
    found = plan(_target(args.target))
    base = {"command": "computer uninstall", "applied": False, "found": found, "rows": _listing(found, args.records)}
    person = not getattr(args, "as_json", False) and sys.stdin.isatty() and sys.stdout.isatty()
    line = f"{launcher()} install uninstall --computer" + ("" if args.target == "." else f" --target {manage._quote(args.target)}")
    if _by_an_ai():
        return {**base, "status": "PREVIEW", "_exit_code": 2 if args.apply else 0,
                "summary": say("只列出來，什麼都沒有動。整台電腦的移除只能由人自己執行。", "Only a list; nothing was touched. Only a person can take AGF off the whole computer."),
                "next_steps": [say("請使用者在自己的終端機貼：", "Ask the user to paste this in their own terminal: ") + line]}
    drop = args.records == "delete"
    if person and not args.apply:
        print("\n".join(base["rows"]))
        if _ask(say("要移除嗎？連紀錄一起刪", "Remove it, records included?") if drop else say("要移除嗎？", "Remove it?"), "y/N") != "yes":
            return {**base, "rows": [], "status": "KEPT", "summary": say("沒有移除，什麼都沒有動。", "Not removed; nothing was touched.")}
        if args.records is None and found["records"]:
            drop = _ask(say("你的紀錄（交接、喜好、經驗、備份）要留著嗎？打 n 才會刪，刪掉就救不回來", "Keep your records (hand-off, preferences, lessons, backups)? Only n deletes them, and then they cannot be brought back"), "Y/n") == "no"
    elif not args.apply:
        return {**base, "status": "PREVIEW", "summary": say("只列出來，什麼都沒有動。", "Only a list; nothing was touched."),
                "next_steps": [say("確定要移除，紀錄留著：", "To remove it and keep the records: ") + f"{line} --apply", say("連紀錄也刪掉：", "To delete the records too: ") + f"{line} --apply --records delete"]}
    done = remove(found, drop)
    return {**base, **done, "applied": True, "status": "PARTLY" if done["failed"] else "UNINSTALLED", "_exit_code": 1 if done["failed"] else 0,
            "rows": _result(done), "next_steps": _own_folder(done["waiting"]),
            "summary": say(f"有 {len(done['failed'])} 樣沒有拿掉，其他都好了。", f"{len(done['failed'])} things could not be removed; the rest is done.") if done["failed"]
            else say("移除好了，剩最後一步。", "Removed; one last step is left.")}


def _result(done: dict) -> list[str]:
    rows = []
    for title, key in ((say("刪掉了：", "Deleted:"), "removed"), (say("留著：", "Still here:"), "kept"), (say("沒有拿掉：", "Not removed:"), "failed")):
        if done[key]:
            rows += [title, *(f"  {item}" for item in done[key])]
    return rows + done["notes"] + _left_for_the_person()


def options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--computer", action="store_true", help="Take AGF off this whole computer: every project, the guard, downloads and state; asks once about your records")
    parser.add_argument("--records", choices=("keep", "delete"), help="With --computer: what happens to hand-offs, preferences, lessons and backups (kept unless you say delete)")

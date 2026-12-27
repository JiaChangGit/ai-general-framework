"""Take AGF off a whole computer: show what is there, ask once about the person's own records, then remove and say what is left.

`agf install uninstall --target PROJECT` cleans one project. What AGF keeps outside projects (the guard in the settings of the
AI tools, downloaded programs, indexes, state, backups) stayed without a word, so nobody could leave completely (2026-12-27)."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

from . import backup, connect, grants, lessons, manage, outside, profiles, recall
from .commands import language, say
from .common import AgfError, json_text
from .show import launcher

SKIP = {"node_modules", "snap", "AppData", "Library", "__pycache__", "venv"}
DEPTH, SECONDS = 5, 20
AI_SIGNS = ("CLAUDECODE", "CODEX_SANDBOX", "CODEX_THREAD_ID", "GEMINI_CLI", "OPENCODE")


def projects(extra=(), home: Path | None = None) -> tuple[list[Path], bool]:
    """Projects in the home folder that have AGF, and whether the search came to its end."""
    home, end = (home or Path.home()).resolve(), time.monotonic() + SECONDS
    found = {Path(item).resolve() for item in extra}
    for folder, names, _ in os.walk(home):
        here = Path(folder)
        if (here / manage.MANIFEST).is_file() and here != manage.SOURCE:
            found.add(here)
        names[:] = [] if len(here.relative_to(home).parts) >= DEPTH else sorted(name for name in names if not name.startswith(".") and name not in SKIP)
        if time.monotonic() > end:
            return sorted(found), False
    return sorted(found), True


def _cache() -> Path:
    given = Path(os.environ.get("XDG_CACHE_HOME") or "")
    return (given if given.is_absolute() else Path.home() / ".cache") / "agf"


def fetched() -> list[tuple[str, Path]]:
    """What AGF can fetch or build again; it goes without a question."""
    return [(say("下載的工具", "downloaded programs"), outside.shelf()), (say("搜尋用的索引", "search indexes"), _cache()), (say("執行狀態", "state of past runs"), grants.STATE)]


def records() -> list[tuple[str, Path]]:
    """What a person or a model wrote, and copies of files that may exist nowhere else."""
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
    if folder.is_symlink() or folder.name not in ("agf", "tools", "lessons", "backups", "ai-general-framework") or folder.resolve() == Path.home().resolve():
        raise AgfError(say("它是一個連結，或不是 AGF 建的資料夾，所以沒有刪", "it is a link, or not a folder that AGF made, so it was not deleted"))

    def writable(function, path, _):
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD | (stat.S_IEXEC if os.path.isdir(path) else 0))
        function(path)
    shutil.rmtree(folder, **{"onexc" if sys.version_info >= (3, 12) else "onerror": writable})
    try:
        if folder.parent.name == "agf":
            folder.parent.rmdir()  # only when nothing else is in it
    except OSError:
        pass


OURS = ("templates/step-hook.py", "templates/opencode-step-plugin.js")


def _without_ours(value):
    """The settings without what AGF connected, and without the lists and groups that are empty because of that."""
    if isinstance(value, dict):
        if any(part in str(value.get("command", "")).replace("\\", "/") for part in OURS):
            return None
        kept = {name: _without_ours(item) for name, item in value.items()}
        kept = {name: item for name, item in kept.items() if item is not None}
        alone = "hooks" in value and "hooks" not in kept and set(kept) <= {"matcher"}  # a group that only named the tools for our hook
        return None if alone or value and not kept else kept
    if isinstance(value, list):
        kept = [item for item in map(_without_ours, value) if item is not None]
        return kept if kept or not value else None
    return None if isinstance(value, str) and any(part in value.replace("\\", "/") for part in OURS) else value


def _disconnect(path: Path) -> bool:
    """Take AGF's part out of a settings file that the person changed; everything else in it stays."""
    try:
        before = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    after = _without_ours(before)
    if after == before:
        return False
    backup.save_copy(path, "settings")
    path.write_text(json_text(after or {}), encoding="utf-8")
    return True


def _by_an_ai() -> bool:
    return any(os.environ.get(name) for name in AI_SIGNS) or recall.caller() != "unknown"


def _own_folder() -> list[str]:
    """AGF cannot delete the folder it runs from; one line does it."""
    source, rows = manage.SOURCE, []
    if ".claude" in source.parts and "plugins" in source.parts:
        return [say("AGF 是用外掛裝的，在 Claude Code 裡輸入：/plugin uninstall agf-skills", "AGF came as a plugin. In Claude Code type: /plugin uninstall agf-skills")]
    try:
        changed = subprocess.run(["git", "-C", str(source), "status", "--porcelain"], capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        changed = ""
    if changed:
        rows.append(say("AGF 的資料夾裡有你改過或新增的檔，刪掉以前先看一下。", "The folder of AGF holds files that you changed or added; look before you delete it."))
    line = f'Remove-Item -Recurse -Force "{source}"' if os.name == "nt" else f"rm -rf {manage._quote(source)}"
    return rows + [say("最後一步，刪掉 AGF 自己的資料夾：", "The last step, the folder of AGF itself: ") + line]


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


def plan(extra=()) -> dict:
    found, whole = projects(extra)
    return {"projects": [str(path) for path in found], "searched_everything": whole, "guard": connect.guarded(),
            "fetched": [{"what": what, "path": str(path), "size": _size(path)} for what, path in _there(fetched())],
            "records": [{"what": what, "path": str(path), "size": _size(path)} for what, path in _there(records())]}


def _listing(found: dict) -> list[str]:
    row = lambda item: f"  {item['what']}{say('：', ': ')}{item['path']} ({item['size']})"
    rows = [say("會拿掉：", "This goes:")]
    rows += [say(f"  專案裡的 AGF：{path}", f"  AGF in the project {path}") for path in found["projects"]]
    rows += [say(f"  守衛：{host} 的設定裡那一段", f"  the guard in the settings of {host}") for host in found["guard"]]
    rows += [row(item) for item in found["fetched"]]
    if len(rows) == 1:
        rows.append(say("  沒有找到東西", "  nothing was found"))
    if not found["searched_everything"]:
        rows.append(say("  家目錄很大，沒有找完；漏掉的專案用 --target 資料夾 指定。", "  The home folder is large and was not searched to the end; name a missing project with --target FOLDER."))
    if found["records"]:
        rows += ["", say("你自己的紀錄，會先問你要不要留：", "Your own records; you are asked whether they stay:"), *(row(item) for item in found["records"])]
    return rows


def _ask(question: str, default: bool) -> bool:
    try:
        said = input(f"\n{question} [{'Y/n' if default else 'y/N'}] ").strip().lower()
    except EOFError:
        return default
    return default if not said else said in ("y", "yes", "好", "對", "是", "要", "留")


def _in_git(root: Path, name: str) -> bool:
    """Whether the project itself keeps this file; then it is a document of the project and not only a record of AGF."""
    try:
        return subprocess.run(["git", "-C", str(root), "ls-files", "--error-unmatch", "--", name], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return True


def _project(path: str, drop: bool, done: dict) -> None:
    root = Path(path)
    value = manage._uninstall(root, manage._manifest(root), True)
    done["removed"].append(say(f"{root}：AGF 裝的 {len(value['remove'])} 個檔", f"{root}: the {len(value['remove'])} files that AGF put there"))
    for name in value["kept_changed"]:
        cut = name in manage.STEP_HOOKS.values() and _disconnect(root / name)
        done["kept"].append(say(f"{root / name}（你改過{'，只拿掉 AGF 那一段' if cut else ''}）", f"{root / name} (you changed it{'; only the part of AGF is gone' if cut else ''})"))
    done["notes"] += value["notices"]
    left = []
    for name in value["yours"]:
        place = root / name.rstrip("/")
        if drop and name.startswith((".agf/", ".ai/")) and not place.is_symlink() and not _in_git(root, name):
            shutil.rmtree(place) if place.is_dir() else place.unlink()
            done["removed"].append(str(place))
        else:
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
    done = {"removed": [], "kept": [], "failed": [], "notes": []}
    os.environ["AGF_LANG"] = language()  # the answer is kept in a file that goes too; without this the last lines were in another language

    def attempt(name: str, action) -> None:
        try:
            action()
        except (AgfError, OSError, ValueError) as error:
            done["failed"].append(f"{name}: {error}")
    for path in found["projects"]:
        attempt(path, lambda: _project(path, drop, done))
    for row in connect.each(connect.disconnect, found["guard"]):
        if row["state"] in ("connected", "broken", "failed", "unreadable"):
            done["failed"].append(f"{row['tool']}: {row.get('then') or row['why']}")
        else:
            done["removed"].append(say(f"{row['tool']} 的守衛", f"the guard of {row['tool']}"))
    for what, path in _there(fetched()):
        attempt(str(path), lambda: (_delete(path), done["removed"].append(f"{what}{say('：', ': ')}{path}")))
    for what, path in _there(records()):  # last: removing the parts above writes backups
        if drop:
            attempt(str(path), lambda: (_delete(path), done["removed"].append(f"{what}{say('：', ': ')}{path}")))
        else:
            done["kept"].append(f"{what}{say('：', ': ')}{path} ({_size(path)})")
    return done


def computer(args) -> dict:
    found = plan([] if args.target == "." else [args.target])
    base = {"command": "computer uninstall", "applied": False, "found": found, "rows": _listing(found)}
    person = not getattr(args, "as_json", False) and sys.stdin.isatty() and sys.stdout.isatty()
    line = f"{launcher()} install uninstall --computer"
    if _by_an_ai():
        return {**base, "status": "PREVIEW", "_exit_code": 2 if args.apply else 0,
                "summary": say("只列出來，什麼都沒有動。整台電腦的移除只能由人自己執行。", "Only a list; nothing was touched. Only a person can take AGF off the whole computer."),
                "next_steps": [say("請使用者在自己的終端機貼：", "Ask the user to paste this in their own terminal: ") + line]}
    drop = args.records == "delete"
    if person and not args.apply:
        print("\n".join(base["rows"]))
        if not _ask(say("要移除嗎？", "Remove it?"), False):
            return {**base, "rows": [], "status": "KEPT", "summary": say("沒有移除，什麼都沒有動。", "Not removed; nothing was touched.")}
        if args.records is None and (found["records"] or found["projects"]):
            drop = not _ask(say("你的紀錄（交接、喜好、經驗、備份）要留著嗎？刪掉就救不回來", "Keep your records (hand-off, preferences, lessons, backups)? Once deleted they cannot be brought back"), True)
    elif not args.apply:
        return {**base, "status": "PREVIEW", "summary": say("只列出來，什麼都沒有動。", "Only a list; nothing was touched."),
                "next_steps": [say("確定要移除，紀錄留著：", "To remove it and keep the records: ") + f"{line} --apply", say("連紀錄也刪掉：", "To delete the records too: ") + f"{line} --apply --records delete"]}
    done = remove(found, drop)
    return {**base, **done, "applied": True, "status": "PARTLY" if done["failed"] else "UNINSTALLED", "_exit_code": 1 if done["failed"] else 0,
            "rows": _result(done), "next_steps": _own_folder(),
            "summary": say(f"有 {len(done['failed'])} 樣沒有拿掉，其他都好了。", f"{len(done['failed'])} things could not be removed; the rest is done.") if done["failed"]
            else say("移除好了，剩最後一步。", "Removed; one last step is left.")}


def _result(done: dict) -> list[str]:
    rows = []
    for title, key in ((say("刪掉了：", "Deleted:"), "removed"), (say("留著：", "Still here:"), "kept"), (say("沒有拿掉：", "Not removed:"), "failed")):
        if done[key]:
            rows += [title, *(f"  {item}" for item in done[key])]
    return rows + done["notes"] + _left_for_the_person()


def view(value: dict) -> list[str]:
    return value["rows"]


def options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--computer", action="store_true", help="Take AGF off this whole computer: every project, the guard, downloads and state; asks once about your records")
    parser.add_argument("--records", choices=("keep", "delete"), help="With --computer: what happens to hand-offs, preferences, lessons and backups (kept unless you say delete)")

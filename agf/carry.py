"""agf start pack / unpack: take what the AI tools know about a person to another computer, in one file that the person carries.

A new computer has the projects from Git and nothing else: not the preferences, not the hand-off pages, not the steps, because those
stay out of Git on purpose. This puts exactly those into one zip file. It contacts nobody; how the file gets to the other computer is
up to the person.

What goes in is a list of known places and not "everything except": the personal settings of AGF, and for each folder the notes at its top
that Git does not have, the steps, mistakes and lessons under .agf, and the notes Claude Code keeps about that folder. A file that looks
like it holds a key is left out and named. Nothing that is already on the other computer is overwritten.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import time
import zipfile

from . import ask, manage, overview, profiles
from .common import AgfError, json_text, write_text
from .gittools import git

SETTINGS = ("profile.json", "likes.md", "pending.json")
RECORDS = ("steps.jsonl", "steps.json", "bugs/*.json", "bugs/*.md", "lessons/*.json", "lessons/*.md", "lessons.jsonl")
# What a person writes in a note and agf/ask.py does not know: a name in Chinese or with a space in it, and a value with letters and digits.
NOTE_SECRET = re.compile(r"(?im)^.{0,40}(?:密碼|金鑰|權杖|password|passwd|token|secret|key)[ \t]*[:：=][ \t]*[`'\"]?(?=[!-~]*[0-9])(?=[!-~]*[a-z])[!-~]{8,}[ \t]*\r?$")
MOST = 2_000_000  # bytes of one file; these are notes, and what is larger is something else
LIST = "contents.json"


def _slug(folder: Path) -> str:
    """How Claude Code names the folder where it keeps its notes about a project."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(folder))


def _memory(folder: Path) -> Path:
    return Path.home() / ".claude" / "projects" / _slug(folder) / "memory"


def _origin(repo: Path) -> str | None:
    """Where the project can be cloned from, without a name or a password in the address."""
    found = git(repo, "config", "--get", "remote.origin.url", accepted=(0, 1), max_chars=2000)["stdout"].strip()
    found = re.sub(r"^(https?://)[^/@]*@", r"\1", found)
    return re.sub(r"(?<=://)([^/@:]*):[^/@]*@", r"\1@", found) or None  # ssh://git@host needs its name


def _notes(folder: Path) -> list[Path]:
    """The .md files at the top of the folder that Git does not have; without Git, all of them. Not what `agf install` wrote."""
    names = sorted(path.name for path in folder.glob("*.md") if path.is_file())
    if (folder / ".git").exists():
        kept = set(git(folder, "ls-files", "-z", "--", "*.md", max_chars=2_000_000)["stdout"].split("\0"))
        names = [name for name in names if name not in kept]
    written = (manage._manifest(folder) or {}).get("files") or {}  # what the installer wrote comes back with the next install
    return [folder / name for name in names if name not in written]


def gather(folder: Path) -> tuple[list[dict], list[dict], list[dict]]:
    """(files to pack, files left out with the reason, projects)."""
    files, left, projects = [], [], []

    def take(kind: str, path: Path, name: str, where: str = "") -> None:
        item = {"kind": kind, "folder": where, "name": name, "from": str(path)}
        try:
            data = path.read_bytes()
            text = data.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            left.append({**item, "why": "讀不出文字"})
            return
        if len(data) > MOST:
            left.append({**item, "why": f"太大（{len(data) // 1000} KB）"})
        elif lines := sorted({*ask.secret_lines(text), *(text.count("\n", 0, found.start()) + 1 for found in NOTE_SECRET.finditer(text))}):
            left.append({**item, "why": f"第 {'、'.join(map(str, lines[:5]))} 行看起來是金鑰或密碼"})
        else:
            files.append({**item, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "data": data})

    for name in SETTINGS:
        if (path := profiles.user_path().parent / name).is_file():
            take("settings", path, name)
    places = [folder, *(repo for repo in overview.repositories([folder]) if repo != folder and folder in repo.parents)]
    for place in places:
        where = place.relative_to(folder).as_posix()
        if where != "." and where.startswith("."):
            left.append({"kind": "notes", "folder": where, "name": where, "from": str(place), "why": "資料夾的名字用點開頭，打開時不寫進這種地方"})
            continue
        projects.append({"folder": where, "git": _origin(place) if (place / ".git").exists() else None})
        for path in _notes(place):
            take("notes", path, path.name, where)
        for pattern in RECORDS:
            for path in sorted((place / ".agf").glob(pattern)):
                if path.is_file():
                    take("records", path, path.relative_to(place).as_posix(), where)
        for path in sorted(_memory(place).glob("*.md")):
            take("memory", path, path.name, where)
    return files, left, projects


KINDS = {"settings": "個人設定（喜好、工作習慣）", "notes": "交接和筆記", "records": "做過的步驟、錯誤和經驗", "memory": "Claude 記得的事"}


def _rows(files: list[dict], left: list[dict]) -> list[str]:
    rows = []
    for kind, title in KINDS.items():
        inside = [item for item in files if item["kind"] == kind]
        if inside:
            rows.append(f"  {title}：{len(inside)} 個檔")
            for where in dict.fromkeys(item["folder"] for item in inside):
                names = [item["name"] for item in inside if item["folder"] == where]
                rows.append(f"      {'' if kind == 'settings' else ('這個資料夾' if where == '.' else where) + '：'}{'、'.join(names[:8])}{f' 等 {len(names)} 個' if len(names) > 8 else ''}")
    if left:
        rows += ["", "沒有放進去："] + [f"  {item['from']}：{item['why']}" for item in left]
    return rows


def pack(args: argparse.Namespace) -> dict:
    folder = Path(getattr(args, "root", None) or args.folder).expanduser().resolve()
    if not folder.is_dir():
        raise AgfError(f"找不到資料夾：{folder}")
    files, left, projects = gather(folder)
    output = Path(args.output).expanduser().absolute() if args.output else Path.home() / f"agf-我的東西-{time.strftime('%Y-%m-%d')}.zip"
    from .integrations import launcher
    result = {"command": "start pack", "status": "PREVIEW", "folder": str(folder), "output": str(output), "projects": projects,
              "files": [{key: value for key, value in item.items() if key != "data"} for item in files], "left_out": left, "rows": _rows(files, left)}
    size = max(1, sum(item["bytes"] for item in files) // 1000)
    if not files:
        return {**result, "status": "NOTHING", "summary": f"{folder} 沒有要帶走的東西。", "next_steps": []}
    if not args.apply:
        words = [launcher(), "start", "pack", manage._quote(folder), *(["--output", manage._quote(output)] if args.output else []), "--apply"]
        return {**result, "summary": f"會把 {len(files)} 個檔（{size} KB）打包成一個檔：{output}。還沒有打包。看起來像金鑰或密碼的檔不放進去，但程式認不出每一種寫法，打包前先看一下清單。", "next_steps": [f"要打包：{' '.join(words)}"]}
    if output.exists():
        raise AgfError(f"{output} 已經存在，沒有蓋掉它。用 --output 換一個名字")
    output.parent.mkdir(parents=True, exist_ok=True)
    listed = {"schema": 1, "made": time.strftime("%Y-%m-%d"), "from": str(folder), "projects": projects,
              "files": [{key: item[key] for key in ("kind", "folder", "name", "sha256")} | {"at": f"{number:03d}"} for number, item in enumerate(files, 1)]}
    handle = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)  # private notes: nobody else on this computer reads them
    with os.fdopen(handle, "wb") as stream, zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as box:
        box.writestr(LIST, json_text(listed))
        for number, item in enumerate(files, 1):
            box.writestr(f"{number:03d}", item["data"])
    return {**result, "status": "PACKED", "summary": f"打包好了：{output}（{len(files)} 個檔）。裡面是私人的筆記，沒有加密，自己帶過去就好，不要放到公開的地方。",
            "next_steps": ["在新電腦先裝好 AGF、把專案 clone 下來", "再到那邊執行：agf start unpack 這個檔 放專案的資料夾（先預覽，加 --apply 才寫）"]}


def _record(name: str) -> bool:
    """One of the records, at its own place and not below another folder."""
    return any(name.count("/") == pattern.count("/") + 1 and PurePosixPath(name).match(f".agf/{pattern}") for pattern in RECORDS)


def _inside(name: str) -> bool:
    path = PurePosixPath(name)
    return bool(name) and "\\" not in name and ":" not in name and not path.is_absolute() and ".." not in path.parts


def _open(path: Path) -> tuple[dict, dict]:
    """The list and the texts of a pack, checked: a changed or made-up file is refused as a whole."""
    try:
        with zipfile.ZipFile(path) as box:
            if any(item.file_size > MOST for item in box.infolist()) or len(box.infolist()) > 5000:
                raise AgfError(f"{path} 不是 agf start pack 做的檔")
            listed = json.loads(box.read(LIST).decode("utf-8"))
            data = {item["at"]: box.read(item["at"]) for item in listed["files"]}
            names = {item["folder"] for item in listed["projects"]}
            known = {name for name in names if name == "." or _inside(name) and not any(part.startswith(".") for part in name.split("/"))}
    except (OSError, AttributeError, KeyError, TypeError, ValueError, zipfile.BadZipFile) as error:
        raise AgfError(f"打不開 {path}，或它不是 agf start pack 做的檔（{type(error).__name__}）") from error
    for item in listed["files"]:
        allowed = item["kind"] in KINDS and _inside(item["name"]) and (item["folder"] == "" if item["kind"] == "settings" else item["folder"] in known) and (
            item["name"] in SETTINGS if item["kind"] == "settings" else
            _record(item["name"]) if item["kind"] == "records" else
            "/" not in item["name"] and item["name"].endswith(".md"))
        if not allowed or hashlib.sha256(data[item["at"]]).hexdigest() != item["sha256"]:
            raise AgfError(f"{path} 裡的 {item['name']} 不對：被改過，或不是 agf start pack 做的。沒有寫任何檔案")
    return listed, data


def unpack(args: argparse.Namespace) -> dict:
    """Only adds: what is on this computer stays, and a project that is not here yet is named with the command that brings it."""
    source, folder = Path(args.file).expanduser().resolve(), Path(getattr(args, "root", None) or args.folder).expanduser().resolve()
    if not folder.is_dir():
        raise AgfError(f"找不到資料夾：{folder}")
    listed, data = _open(source)
    missing = [item for item in listed["projects"] if item["folder"] != "." and _inside(item["folder"]) and not (folder / item["folder"]).is_dir()]
    away = {item["folder"] for item in missing}
    write, same, kept = [], 0, []
    for item in listed["files"]:
        if item["folder"] in away:
            continue
        place = folder / item["folder"]
        target = profiles.user_path().parent / item["name"] if item["kind"] == "settings" else _memory(place.resolve()) / item["name"] if item["kind"] == "memory" else place / item["name"]
        if item["kind"] in ("notes", "records") and folder not in target.parent.resolve().parents and target.parent.resolve() != folder:
            kept.append(str(target))  # a link leads out of the folder
        elif not target.exists() and not target.is_symlink():
            write.append((target, data[item["at"]]))
        elif target.is_file() and target.read_bytes() == data[item["at"]]:
            same += 1
        else:
            kept.append(str(target))
    from .integrations import launcher
    again = " ".join([launcher(), "start", "unpack", manage._quote(source), manage._quote(folder), "--apply"])
    rows = [f"  寫入 {target}" for target, _ in write] + (["", "這台電腦已經有、內容不同，所以沒有動："] + [f"  {name}" for name in kept] if kept else [])
    steps = []
    if missing:
        rows += ["", "這些專案還沒有在這台電腦，它們的筆記先不寫："] + [f"  {item['folder']}" for item in missing]
        steps = [f"git clone {manage._quote(item['git'])} {manage._quote(folder / item['folder'])}" for item in missing if item.get("git") and not str(item["git"]).startswith("-")] + [f"專案都有了以後再執行一次：{again}"]
    result = {"command": "start unpack", "status": "PREVIEW", "made": listed.get("made"), "writes": [str(target) for target, _ in write], "same": same, "kept": kept,
              "missing_projects": missing, "rows": rows}
    if not args.apply:
        return {**result, "summary": f"會寫 {len(write)} 個檔，{same} 個已經一樣。還沒有寫。", "next_steps": ([f"要寫入：{again}"] if write else []) + steps}
    for target, text in write:
        write_text(target, text.decode("utf-8"))
        if os.name != "nt":
            target.chmod(0o600)
    old = str(listed.get("from", ""))
    note = f"筆記裡寫的路徑還是舊電腦的 {old}；開新對話時請 AI 改成 {folder}。" if old and old != str(folder) else ""
    return {**result, "status": "UNPACKED", "summary": f"寫好了 {len(write)} 個檔，{same} 個本來就一樣。{note}", "next_steps": steps}


def view(value: dict) -> list[str]:
    return list(value.get("rows", []))


def register(subparsers) -> None:
    for name, action, words in (("pack", pack, "Put your settings, hand-offs and notes into one file for another computer"), ("unpack", unpack, "Write the content of such a file here; nothing is overwritten")):
        parser = subparsers.add_parser(name, help=words)
        if name == "unpack":
            parser.add_argument("file", help="The file that `agf start pack` made")
        parser.add_argument("folder", nargs="?", default=".", help="One project, or a folder with several projects in it (default: this folder)")
        parser.add_argument("--root", help=argparse.SUPPRESS)
        if name == "pack":
            parser.add_argument("--output", metavar="FILE", help="The file to write (default: in your home folder, with the date in its name)")
        parser.add_argument("--apply", action="store_true")
        parser.set_defaults(func=action, terminal_view=view)

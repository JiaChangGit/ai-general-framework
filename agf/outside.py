"""Programs of others that a command needs: fetched once, in one fixed version, and compared with their checksum before they run.

adapters/tools.json says where each one comes from. They are kept once per computer in ~/.local/share/agf/tools (XDG_DATA_HOME), so
that every copy of AGF uses the same; deleting that folder removes them. Nothing about the user or the project is sent."""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

from . import standards
from .common import AgfError, FileLock, read_json, user_folder

TABLE = Path(__file__).resolve().parents[1] / "adapters/tools.json"
MOST = 300_000_000
MOVED = "moved.json"  # on this computer: versions that agf/repair.py took instead of the ones in the table
MACHINES = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "aarch64", "aarch64": "aarch64"}
SECRET = re.compile(r"TOKEN|SECRET|PASSW|PASSPHRASE|CREDENTIAL|KEY|AUTH|COOKIE|(?:^|_)PAT$|^AWS_|^SSH_", re.I)


class Unavailable(AgfError):
    """A program that is needed could not be fetched; the check did not happen, which is not the same as finding nothing."""


def shelf() -> Path:
    return user_folder("XDG_DATA_HOME", ".local", "share") / "agf" / "tools"


def _moved() -> dict:
    try:
        value = json.loads((shelf() / MOVED).read_text(encoding="utf-8"))
        return {name: row for name, row in value.items() if isinstance(row, dict) and isinstance(row.get("version"), str) and isinstance(row.get("part"), dict)
                and row["part"].get("files")} if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def _named(name: str) -> tuple[dict, dict]:
    """The version that the table names, with the checksums AGF knows."""
    tool = read_json(TABLE)["tools"][name]
    machine = MACHINES.get(platform.machine().lower(), platform.machine().lower())
    here = "windows-x86_64" if os.name == "nt" else f"{platform.system().lower()}-{machine}"  # Windows on ARM runs programs for x86_64
    if part := tool.get("any") or tool.get(here):
        return tool, part
    raise Unavailable(f"AGF has no {name} for this computer ({here}). {name}: {tool['home']}")


def _entry(name: str) -> tuple[dict, dict]:
    """The version that counts on this computer: the one of the table, or another one that AGF moved to."""
    tool, other = read_json(TABLE)["tools"][name], _moved().get(name)
    if other and other.get("instead_of") == tool["version"]:  # as soon as AGF names another version itself, that one counts
        return {**tool, "version": other["version"]}, other["part"]
    return _named(name)


def ready(name: str) -> Path | None:
    """Its folder when it is already here and has its program; nothing is fetched."""
    try:
        tool, part = _entry(name)
    except Unavailable:
        return None
    folder = shelf() / f"{name}-{tool['version']}"
    return folder if folder.is_dir() and (folder / part.get("program", ".")).exists() else None


WAITS = (1, 3, 8)  # seconds before the next try when the other side says that it is busy (503 from GitHub on 2026-12-27); no network is said at once


def _download(address: str, sha256: str) -> bytes:
    if not standards.allows(standards.of(Path.cwd()), address):
        raise Unavailable(f"Could not fetch {address}: this folder belongs to a strict project that does not allow the site. Run the command once from another folder; what it fetches is AGF's own tool and says nothing about the project.")
    request = urllib.request.Request(address, headers={"User-Agent": "agf-check/1.0"})
    for wait in (*WAITS, None):
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                raw = answer.read(MOST + 1)
            break
        except (OSError, ValueError, http.client.HTTPException) as error:  # URLError and HTTPError are both an OSError; an answer that breaks off is none
            busy = isinstance(error, urllib.error.HTTPError) and (error.code >= 500 or error.code == 429)
            if not busy or wait is None:
                raise Unavailable(f"Could not fetch {address}: {error}") from error
            time.sleep(wait)
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise AgfError(f"What came from {address} is not the file AGF knows (another SHA-256). It was thrown away and nothing of it ran. Try again later; "
                       "if it stays like this, tell the maintainer of AGF.")
    return raw


def _inside(name: str) -> bool:
    path = PurePosixPath(name)
    return bool(path.parts) and not path.is_absolute() and ".." not in path.parts and "\\" not in name and ":" not in name


def _unpack(raw: bytes, part: dict, folder: Path) -> None:
    """Plain files only, and only the ones that are needed: no links, no devices, nothing outside the folder."""
    def keep(name: str, read, runs: bool) -> None:
        name = name.removeprefix(part.get("strip", ""))
        if not _inside(name) or not any(name == wanted or wanted.endswith("/") and name.startswith(wanted) for wanted in part["take"]):
            return
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(read())
        if runs:
            target.chmod(0o755)
    if part["url"].endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(raw)) as box:
            for item in box.infolist():
                if not item.is_dir() and (item.external_attr >> 28) in (0, 8):  # an ordinary file; 10 is a link
                    keep(item.filename, lambda item=item: box.read(item), False)
        return
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as box:
        for item in box:
            if item.isfile():
                keep(item.name, lambda item=item: box.extractfile(item).read(), bool(item.mode & 0o100))


def _published(address: str) -> str:
    """The SHA-256 that the publisher itself shows for this file: GitHub's list of the release, or the list beside it on nodejs.org."""
    if found := re.fullmatch(r"https://github\.com/([^/]+/[^/]+)/releases/download/([^/]+)/([^/]+)", address):
        source = f"https://api.github.com/repos/{found[1]}/releases/tags/{found[2]}"
    elif address.startswith("https://nodejs.org/dist/"):
        source = f"{address.rpartition('/')[0]}/SHASUMS256.txt"
    else:
        raise AgfError(f"No list of checksums is known for {address}.")
    try:
        with urllib.request.urlopen(urllib.request.Request(source, headers={"User-Agent": "agf-check/1.0"}), timeout=30) as answer:
            raw = answer.read(5_000_000).decode("utf-8", "replace")
        name = address.rpartition("/")[2]
        shown = (next((row.get("digest") or "" for row in json.loads(raw)["assets"] if row["name"] == name), "").removeprefix("sha256:") if found
                 else next((line.split()[0] for line in raw.splitlines() if line.split()[1:] == [name]), ""))
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as error:
        raise Unavailable(f"Could not read {source}: {error}") from error
    if not re.fullmatch(r"[0-9a-f]{64}", shown):
        raise AgfError(f"{source} shows no SHA-256 for {name}.")
    return shown


def move(name: str, version: str, check) -> Path:
    """Use another version of a program on this computer. `check(folder, program)` names what speaks against it, before anything uses it."""
    if version == read_json(TABLE)["tools"][name]["version"]:
        tool, part = _named(name)  # going back to it: what the publisher shows today does not replace the checksum AGF knows
    else:
        tool, part = _entry(name)
        part = json.loads(json.dumps(part).replace(tool["version"], version))
        for file in part["files"]:
            file["sha256"] = _published(file["url"])
    there = (shelf() / f"{name}-{version}").is_dir()  # the copy to go back to, or one that another process fetched
    place = _fetch(name, {**tool, "version": version}, part)
    problem = check(place, part.get("program", "."))
    with FileLock(shelf() / ".lock"):
        if problem:
            if not there and _moved().get(name, {}).get("version") != version:
                shutil.rmtree(place)
            raise AgfError(problem)
        value = {**_moved(), name: {"instead_of": read_json(TABLE)["tools"][name]["version"], "version": version, "part": part}}
        new = shelf() / f".{MOVED}"
        new.write_text(json.dumps(value, indent=1), encoding="utf-8")
        os.replace(new, shelf() / MOVED)
    return place


def folder(name: str) -> Path:
    """The folder of a program, fetched now when it is not here yet; not when it is off because of a serious hole."""
    from .repair import stopped
    if why := stopped(name):
        raise Unavailable(why)
    return ready(name) or _fetch(name, *_entry(name))


def _fetch(name: str, tool: dict, part: dict) -> Path:
    place = shelf() / f"{name}-{tool['version']}"
    with FileLock(shelf() / ".lock"):
        if place.is_dir() and (place / part.get("program", ".")).exists():  # another process was faster
            return place
        print(f"[agf] first use: fetching {name} {tool['version']} ({tool['home']}) into {shelf()}", file=sys.stderr, flush=True)
        work = Path(tempfile.mkdtemp(prefix=f".{name}-", dir=shelf()))
        try:
            for file in part["files"]:
                raw = _download(file["url"], file["sha256"])
                if "as" in file:
                    (work / file["as"]).parent.mkdir(parents=True, exist_ok=True)
                    (work / file["as"]).write_bytes(raw)
                else:
                    try:
                        _unpack(raw, file, work)
                    except (AgfError, OSError):
                        raise
                    except Exception as error:  # a damaged archive makes the libraries raise many kinds
                        raise AgfError(f"{file['url']} cannot be unpacked: {error}") from error
            if "program" in part and not (work / part["program"]).is_file():
                raise AgfError(f"{part['files'][0]['url']} has no {part['program']}; adapters/tools.json is wrong.")
            work.chmod(0o755)
            if place.is_dir():  # what is left of an earlier one without its program
                shutil.rmtree(place)
            os.replace(work, place)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    return place


def version(name: str) -> str:
    return _entry(name)[0]["version"]


def program(name: str) -> str:
    _, part = _entry(name)
    return str(folder(name) / part["program"])


def environment(**more: str) -> dict[str, str]:
    """What such a program gets to see: the usual settings without anything that looks like a key."""
    return {key: value for key, value in os.environ.items() if not SECRET.search(key)} | more


def unavailable(error: Unavailable) -> dict:
    return {"status": "UNAVAILABLE", "summary": f"Nothing was checked: {error}", "_exit_code": 3}

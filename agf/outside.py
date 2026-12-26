"""Programs of others that a command needs: fetched once, in one fixed version, and compared with their checksum before they run.

adapters/tools.json says where each one comes from. They are kept once per computer in ~/.local/share/agf/tools (XDG_DATA_HOME), so
that every copy of AGF uses the same; deleting that folder removes them. Nothing about the user or the project is sent."""

from __future__ import annotations

import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import zipfile

from .common import AgfError, FileLock, read_json

TABLE = Path(__file__).resolve().parents[1] / "adapters/tools.json"
MOST = 300_000_000
MACHINES = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "aarch64", "aarch64": "aarch64"}
SECRET = re.compile(r"TOKEN|SECRET|PASSW|PASSPHRASE|CREDENTIAL|KEY|AUTH|COOKIE|(?:^|_)PAT$|^AWS_|^SSH_", re.I)


class Unavailable(AgfError):
    """A program that is needed could not be fetched; the check did not happen, which is not the same as finding nothing."""


def shelf() -> Path:
    given = Path(os.environ.get("XDG_DATA_HOME") or "")
    return (given if given.is_absolute() else Path.home() / ".local" / "share") / "agf" / "tools"  # a relative one would depend on where one stands


def _entry(name: str) -> tuple[dict, dict]:
    tool = read_json(TABLE)["tools"][name]
    machine = MACHINES.get(platform.machine().lower(), platform.machine().lower())
    here = "windows-x86_64" if os.name == "nt" else f"{platform.system().lower()}-{machine}"  # Windows on ARM runs programs for x86_64
    if part := tool.get("any") or tool.get(here):
        return tool, part
    raise Unavailable(f"AGF has no {name} for this computer ({here}). {name}: {tool['home']}")


def ready(name: str) -> Path | None:
    """Its folder when it is already here and has its program; nothing is fetched."""
    try:
        tool, part = _entry(name)
    except Unavailable:
        return None
    folder = shelf() / f"{name}-{tool['version']}"
    return folder if folder.is_dir() and (folder / part.get("program", ".")).exists() else None


def _download(address: str, sha256: str) -> bytes:
    request = urllib.request.Request(address, headers={"User-Agent": "agf-check/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:
            raw = answer.read(MOST + 1)
    except (OSError, ValueError) as error:  # URLError and HTTPError are both an OSError
        raise Unavailable(f"Could not fetch {address}: {error}") from error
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


def folder(name: str) -> Path:
    """The folder of a program, fetched now when it is not here yet."""
    if there := ready(name):
        return there
    tool, part = _entry(name)
    place = shelf() / f"{name}-{tool['version']}"
    with FileLock(shelf() / ".lock"):
        if there := ready(name):  # another process was faster
            return there
        print(f"[agf] first use: fetching {name} {tool['version']} ({tool['home']}) into {shelf()}", file=sys.stderr, flush=True)
        work = Path(tempfile.mkdtemp(prefix=f".{name}-", dir=shelf()))
        try:
            for file in part["files"]:
                raw = _download(file["url"], file["sha256"])
                if "as" in file:
                    (work / file["as"]).parent.mkdir(parents=True, exist_ok=True)
                    (work / file["as"]).write_bytes(raw)
                else:
                    _unpack(raw, file, work)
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

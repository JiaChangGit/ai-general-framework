"""agf limits: what this computer can take now, and a way to run heavy work that stops before the computer does.

`agf limits` only reads: memory, swap, folders that live in memory, processors, the graphics card, disks, containers,
large programs, the last time memory ran out, and on WSL what Windows has left. `agf limits run` starts one heavy command
if there is room for it, watches the memory while it runs, and ends it when too little is left. On WSL it also watches
Windows, and `agf limits give-back` returns what Linux only keeps as a cache of files. Nothing here needs root. It does not replace a system-wide safety net (earlyoom, systemd-oomd): work started without it is not watched.
"""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

from .common import AgfError, user_folder
from .execution import _terminate, _validate_argv

PROC, CGROUP = Path("/proc"), Path("/sys/fs/cgroup")
POWER = Path("/sys/class/power_supply")
BATTERY_START, BATTERY_STOP = 25, 10  # percent: heavy work takes about 5 percent for every few minutes
STATE = user_folder("XDG_STATE_HOME", ".local", "state") / "agf"
MB = 1024 * 1024
JOB_MB = 1500        # one compiler of a large C++ or CUDA program; six of them used up 8.6 GB on 2026-12-24
STALLED = 25.0       # percent of the last ten seconds in which everything waited for memory: the computer already hangs
CHUNK_MB = 128       # give_back borrows in pieces of this size
CACHE_LEFT_MB = 1024 # give_back leaves about this much cache, so that Linux stays quick
WINDOWS_LOW, WINDOWS_STOP, WINDOWS_EVERY = 2048, 600, 20.0  # MB free in Windows: give the cache back; end the command; seconds between looks
WAIT_SECONDS = 30  # how long Windows may take to get back the memory of a job that has just ended
NETS = {"earlyoom", "systemd-oomd", "nohang"}
OLD_BROWSER_HOURS = 0.5
REAL_DISKS = {"ext4", "ext3", "xfs", "btrfs", "zfs", "f2fs", "apfs", "9p", "v9fs", "drvfs", "overlay"}


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _ask(argv: list[str], timeout: float = 5) -> str:
    """The output of a small question to another program, or nothing: a missing program only leaves its part out."""
    program = shutil.which(argv[0])
    if not program:
        return ""
    try:
        done = subprocess.run([program, *argv[1:]], stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


def size_mb(text: str) -> int:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([mg])(?:i?b)?", str(text).strip().lower())
    if not match:
        raise argparse.ArgumentTypeError(f"{text!r} is not a size such as 1500m or 4g")
    return round(float(match[1]) * (1024 if match[2] == "g" else 1))


def _group_room() -> tuple[int, int] | None:
    """(limit, still free) in MB of the tightest control group around this process: a container, a service, a user limit."""
    match = re.search(r"^0::(/.*)$", _read(PROC / "self/cgroup"), re.M)
    if not match:
        return None
    folder, found = CGROUP / match[1].lstrip("/"), []
    while True:
        limit, used = _read(folder / "memory.max").strip(), _read(folder / "memory.current").strip()
        if limit.isdigit() and used.isdigit():
            cache = re.search(r"^inactive_file (\d+)$", _read(folder / "memory.stat"), re.M)
            found.append((int(limit) // MB, max(0, int(limit) - int(used) + (int(cache[1]) if cache else 0)) // MB))
        if folder == CGROUP or CGROUP not in folder.parents:
            break
        folder = folder.parent
    return min(found, key=lambda pair: pair[1]) if found else None


def memory() -> dict | None:
    """Total and available memory in MB; None where it cannot be read, which is not the same as enough."""
    if os.name == "nt":
        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                        *((name, ctypes.c_ulonglong) for name in ("total", "free", "page_total", "page_free", "virtual_total", "virtual_free", "extended"))]
        status = Status()
        status.length = ctypes.sizeof(status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None
        return {"total_mb": status.total // MB, "available_mb": status.free // MB}
    kb = {name: int(value) for name, value in re.findall(r"^(\w+):\s+(\d+) kB", _read(PROC / "meminfo"), re.M)}
    if "MemTotal" not in kb or "MemAvailable" not in kb:
        return None
    result = {"total_mb": kb["MemTotal"] // 1024, "available_mb": kb["MemAvailable"] // 1024,
              "cache_mb": max(0, kb["MemAvailable"] - kb.get("MemFree", 0)) // 1024,
              "swap_total_mb": kb.get("SwapTotal", 0) // 1024, "swap_free_mb": kb.get("SwapFree", 0) // 1024}
    group = _group_room()
    if group and group[0] < result["total_mb"]:
        result.update(total_mb=group[0], available_mb=min(group[1], result["available_mb"]), limited_by="control group (a container or a service)")
    return result


def stalled() -> float:
    match = re.search(r"^full avg10=([\d.]+)", _read(PROC / "pressure/memory"), re.M)
    return float(match[1]) if match else 0.0


def keep_free(total_mb: int) -> int:
    """What stays free for the system and the person: 15 percent, between 512 MB and 4 GB; a small container keeps a quarter."""
    return min(max(512, total_mb * 15 // 100), 4096, total_mb // 4)


def processors() -> int:
    return len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1


def _mounts() -> list[tuple[str, str]]:
    return [(re.sub(r"\\040", " ", part[1]), part[2]) for part in (line.split(" ") for line in _read(PROC / "mounts").splitlines()) if len(part) > 2]


def folders() -> tuple[list[dict], list[dict]]:
    """Folders that live in memory, and the disks under the folders that are used for work."""
    wanted, mounts = {Path.cwd(), Path.home(), Path(tempfile.gettempdir())}, _mounts()
    in_memory, disks = [], {}
    if not mounts:
        for path in sorted(wanted):
            use = shutil.disk_usage(path)
            disks[path.anchor] = {"folder": path.anchor, "free_gb": round(use.free / 1024 / MB, 1), "used_percent": round(100 * use.used / use.total)}
        return in_memory, list(disks.values())
    kinds = dict(mounts)
    for path in sorted(wanted | {Path("/tmp"), Path("/dev/shm")} | {Path(p) for p, kind in mounts if re.fullmatch(r"/mnt/[a-z]", p)}):
        home = next((str(p) for p in (path, *path.parents) if str(p) in kinds), None)
        if home is None or not path.exists():
            continue
        use = shutil.disk_usage(home)
        if not use.total:
            continue
        if kinds[home] == "tmpfs":
            if home not in [item["folder"] for item in in_memory]:
                in_memory.append({"folder": home, "used_mb": use.used // MB, "may_grow_to_mb": use.total // MB})
        elif kinds[home] in REAL_DISKS:
            disks[home] = {"folder": home, "free_gb": round(use.free / 1024 / MB, 1), "used_percent": round(100 * use.used / use.total)}
    return in_memory, list(disks.values())


def programs(least_mb: int = 400) -> tuple[list[dict], bool]:
    """The largest programs, browsers without a window that were left open, and whether a safety net runs. Names only, never arguments."""
    found, net = [], False
    if not PROC.is_dir():
        return found, net
    uptime = float((_read(PROC / "uptime").split() or ["0"])[0])
    tick = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
    for folder in PROC.glob("[0-9]*"):
        status = _read(folder / "status")
        name, resident = re.search(r"^Name:\s+(.+)$", status, re.M), re.search(r"^VmRSS:\s+(\d+) kB", status, re.M)
        if not name:
            continue
        net = net or name[1] in NETS
        after = _read(folder / "stat").rpartition(")")[2].split()
        hours = round(max(0.0, uptime - int(after[19]) / tick) / 3600, 1) if len(after) > 19 else None
        item = {"pid": int(folder.name), "name": name[1], "mb": int(resident[1]) // 1024 if resident else 0, "hours": hours}
        if item["mb"] >= least_mb or name[1].startswith(("chrome-headless", "headless_shell")) and (hours or 0) >= OLD_BROWSER_HOURS:
            found.append(item)
    return sorted(found, key=lambda item: -item["mb"]), net


def graphics() -> list[dict]:
    rows = _ask(["nvidia-smi", "--query-gpu=name,memory.total,memory.free,temperature.gpu", "--format=csv,noheader,nounits"])
    cards = []
    for row in rows.splitlines():
        part = [word.strip() for word in row.split(",")]
        if len(part) == 4 and part[1].isdigit() and part[2].isdigit():
            cards.append({"name": part[0], "memory_mb": int(part[1]), "free_mb": int(part[2]), "celsius": int(part[3]) if part[3].isdigit() else None})
    return cards


def containers() -> list[dict]:
    names = _ask(["docker", "ps", "-q"]).split()
    rows = _ask(["docker", "inspect", "-f", "{{.Name}}|{{.HostConfig.Memory}}", *names]).splitlines() if names else []
    return [{"name": name.lstrip("/"), "memory_limit_mb": int(limit) // MB or None} for name, _, limit in (row.partition("|") for row in rows) if limit.isdigit()]


def power() -> dict | None:
    """Whether the computer runs on its battery, and how full that is; None where there is no battery or it cannot be read."""
    if os.name == "nt":
        state = (ctypes.c_ubyte * 12)()  # SYSTEM_POWER_STATUS: plugged in, flags, percent, ...
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(state)) or state[1] & 128 or state[2] > 100:
            return None
        return {"plugged_in": state[0] == 1, "battery_percent": int(state[2])}
    if sys.platform == "darwin":
        text = _ask(["pmset", "-g", "batt"])
        level = re.search(r"(\d+)%", text)
        return {"plugged_in": "AC Power" in text, "battery_percent": int(level[1])} if level else None
    supplies = sorted(POWER.iterdir()) if POWER.is_dir() else []
    # A mouse or a pen has a battery too; its scope is "Device".
    levels = [int(_read(item / "capacity")) for item in supplies if _read(item / "type").strip() == "Battery" and _read(item / "scope").strip() != "Device" and _read(item / "capacity").strip().isdigit()]
    if not levels:
        return None
    wired = any(_read(item / "online").strip() == "1" for item in supplies)
    return {"plugged_in": wired or not any(_read(item / "status").strip() == "Discharging" for item in supplies), "battery_percent": min(levels)}


def ran_out() -> list[str]:
    """When the kernel last ran out of memory: this start of the system and the one before. Time and program only."""
    found = []
    for boot in ("-1", "0"):
        text = _ask(["journalctl", "-k", "-b", boot, "--no-pager", "-o", "short-iso", "-g", "Out of memory|page allocation failure|invoked oom-killer"], 10)
        for line in text.splitlines():
            match = re.match(r"(\S+) \S+ kernel: (?:Out of memory: Killed process \d+ \(([^)]+)\)|([^:]{1,40}): page allocation failure|(\S+) invoked oom-killer)", line)
            if match:
                found.append(f"{match[1][:16]} {next(word for word in match.groups()[1:] if word)}")
    return list(dict.fromkeys(found))[-5:]


def windows_host() -> dict | None:
    """On WSL, the memory of Windows itself: Linux grows into it."""
    if "microsoft" not in _read(PROC / "version").lower():
        return None
    text = _ask(["powershell.exe", "-NoProfile", "-Command", "$o=Get-CimInstance Win32_OperatingSystem; \"$($o.TotalVisibleMemorySize) $($o.FreePhysicalMemory)\""], 15)
    part = text.split()
    return {"total_mb": int(part[0]) // 1024, "free_mb": int(part[1]) // 1024} if len(part) == 2 and all(word.isdigit() for word in part) else None


def largest_job(room: dict, keep: int, host: dict | None) -> int:
    """What one command may use. On WSL the memory comes from Windows, which keeps 1 GB; Linux can give back its cache first."""
    here = room["available_mb"] - keep
    return max(0, here if host is None else min(here, host["free_mb"] - 1024 + room.get("cache_mb", 0)))


def give_back(keep: int) -> int:
    """Return Linux's cache of files to Windows (MB). WSL does that only while it is idle, never during work.

    Borrowing memory for a moment pushes the cache out, and what is free afterwards goes back to Windows. The cache holds
    copies of files, so nothing is lost. The borrowing stops well before a running command could miss the memory."""
    before, held = memory(), []
    if not before or "limited_by" in before:
        return 0
    try:
        while len(held) * CHUNK_MB < before["total_mb"] and (now := memory()) and now["cache_mb"] > CACHE_LEFT_MB \
                and now["available_mb"] - CHUNK_MB > keep + 1024 and stalled() < 5:
            held.append(b"\1" * (CHUNK_MB * MB))
    except MemoryError:
        pass
    held.clear()
    after = memory()
    return max(0, before["cache_mb"] - after["cache_mb"]) if after else 0


def advice(room: dict, cores: int, host: dict | None = None) -> dict:
    keep = keep_free(room["total_mb"])
    largest = largest_job(room, keep, host)
    return {"keep_free_mb": keep, "one_heavy_job_at_most_mb": largest, "compile_jobs": max(1, min(cores, largest // JOB_MB)),
            "container": f"--memory {largest}m --memory-swap {largest}m --cpus {max(1, cores // 2)}"}


def report(args) -> dict:
    room, cores = memory(), processors()
    in_memory, disks = folders()
    large, net = programs()
    cards, boxes, host, before, battery = graphics(), containers(), windows_host(), ran_out(), power()
    found = []

    def note(level: str, message: str) -> None:
        found.append({"level": level, "message": message})

    if room is None:
        note("WARNING", "The memory of this system cannot be read here, so nothing below says that there is room.")
    elif advice(room, cores, host)["one_heavy_job_at_most_mb"] < JOB_MB:
        note("WARNING", f"There is room for only {largest_job(room, keep_free(room['total_mb']), host)} MB: do not start heavy work now.")
    for item in in_memory:
        if room and item["used_mb"] * 10 > room["total_mb"]:
            note("WARNING", f"{item['folder']} lives in memory and holds {item['used_mb']} MB: large files belong on a disk.")
        elif room and item["folder"] == "/tmp":
            note("INFO", f"{item['folder']} lives in memory: a large file there takes memory from every program, up to {item['may_grow_to_mb']} MB, and is gone after a restart.")
    for item in large:
        if item["name"].startswith(("chrome-headless", "headless_shell")):
            note("WARNING", f"A browser without a window has been open for {item['hours']} hours (process {item['pid']}, {item['mb']} MB): close it if nobody uses it.")
    for box in boxes:
        if not box["memory_limit_mb"]:
            note("WARNING", f"The container {box['name']} has no memory limit.")
    for disk in disks:
        if disk["used_percent"] >= 90 or disk["free_gb"] < 10:
            note("WARNING", f"{disk['folder']} has {disk['free_gb']} GB left.")
    if host and host["free_mb"] < 2048:
        cache = f" Linux holds {room['cache_mb']} MB of it as a cache of files: agf limits give-back returns it." if room and room["cache_mb"] > 2 * CACHE_LEFT_MB else ""
        note("WARNING", f"Windows has only {host['free_mb']} MB free: heavy work in Linux takes memory from Windows too.{cache}")
    if battery and not battery["plugged_in"]:
        low = battery["battery_percent"] < 2 * BATTERY_START
        note("WARNING" if low else "INFO", f"Not plugged in, the battery holds {battery['battery_percent']} percent: heavy work empties it quickly" + (". Save the work so far and tell the person at the computer." if low else "."))
    if before:
        note("WARNING", "Memory ran out before: " + ", ".join(before) + ".")
    if os.name != "nt" and PROC.is_dir() and not net:
        note("INFO", "No program ends the largest one before memory runs out (earlyoom, systemd-oomd). Only work started with agf limits run is watched.")
    result = {"status": "WARNING" if any(item["level"] == "WARNING" for item in found) else "PASS", "findings": found, "processors": cores,
              "memory": room, "power": battery, "windows": host, "folders_in_memory": in_memory, "disks": disks, "graphics": cards, "containers": boxes, "large_programs": large[:8],
              "next_steps": ["Run heavy work one at a time: agf limits run --need 4g -- command"]}
    if room:
        result["advice"] = advice(room, cores, host)
    return result


def _hold(name: str):
    """One heavy command at a time on this computer: an open, locked file, freed by the system when this process ends."""
    path, may_write = STATE / "heavy.lock", True
    try:
        STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
        handle = path.open("a+", encoding="utf-8")
    except OSError:  # the sandbox of Codex lets nothing be written there; a file that can only be read can still be locked (trial 2026-12-27)
        may_write = False
        try:
            handle = path.open(encoding="utf-8")
        except OSError:
            return contextlib.nullcontext(), ""
    try:
        if os.name == "nt":
            import msvcrt
            handle.seek(4096)  # the text before this place stays readable for the one that is refused
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None, _read(path).strip() or "another command"
    if not may_write:
        return handle, ""
    handle.seek(0)
    handle.truncate()
    handle.write(f"{name}, process {os.getpid()}, since {time.strftime('%H:%M')}")
    handle.flush()
    return handle, ""


def _needs_limit(argv: list[str]) -> str | None:
    """A container is not a child of this command, so watching the client is not enough: it needs a limit of its own."""
    if Path(argv[0]).stem.lower() not in ("docker", "podman") or (argv[2:3] if argv[1:2] == ["container"] else argv[1:2]) not in (["run"], ["create"]):
        return None
    if any(word in ("-m", "--memory") or word.startswith(("--memory=", "-m=")) for word in argv):
        return None
    return "A container needs its own limit, because it does not stop with this command: add --memory and --memory-swap to docker run."


def _hides_failures(argv: list[str]) -> str | None:
    """The name of a shell script with several steps and no 'set -e': its exit code is that of the last step alone."""
    if Path(argv[0]).name not in {"bash", "sh", "dash", "zsh"}:
        return None
    for word in argv[1:]:
        if word.startswith("-"):
            if re.match(r"-[a-z]*[ce]", word):
                return None
            continue
        try:
            with open(word, encoding="utf-8", errors="replace") as handle:
                lines = [line.strip() for line in handle.read(200_000).splitlines()]
        except OSError:
            return None
        if any(re.match(r"set\s+(.*\s)?(-[a-z]*e|errexit)|#!.*sh\s+-[a-z]*e", line) for line in lines):
            return None
        steps = [line for line in lines if line and not line.startswith("#") and not re.match(r"cd\s[^;&|]*$", line)]
        return Path(word).name if len(steps) > 1 else None
    return None


def _running() -> set[str]:
    return set(_ask(["docker", "ps", "--format", "{{.Names}}"]).split())


def _alive(group: int) -> bool:
    try:
        os.killpg(group, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


class _Job:
    """Windows forgets who started a program as soon as the starter has ended. A job object remembers all of them."""

    def __init__(self, process):
        import ctypes
        from ctypes import wintypes
        self._system = ctypes.WinDLL("kernel32", use_last_error=True)
        for name, result, takes in (("CreateJobObjectW", wintypes.HANDLE, (wintypes.LPVOID, wintypes.LPCWSTR)), ("AssignProcessToJobObject", wintypes.BOOL, (wintypes.HANDLE, wintypes.HANDLE)),
                                    ("QueryInformationJobObject", wintypes.BOOL, (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID)),
                                    ("TerminateJobObject", wintypes.BOOL, (wintypes.HANDLE, wintypes.UINT)), ("CloseHandle", wintypes.BOOL, (wintypes.HANDLE,))):
            getattr(self._system, name).restype, getattr(self._system, name).argtypes = result, takes
        self._counts = (wintypes.DWORD * 12)()  # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION: four 64-bit times, then page faults, all, active, ended
        self._handle = self._system.CreateJobObjectW(None, None)
        self.holds = bool(self._handle and self._system.AssignProcessToJobObject(self._handle, int(process._handle)))

    def active(self) -> int:
        asked = self.holds and self._system.QueryInformationJobObject(self._handle, 1, self._counts, 48, None)
        return self._counts[10] if asked else 0

    def end(self) -> None:
        if self.holds:
            self._system.TerminateJobObject(self._handle, 1)

    def close(self) -> None:
        if self._handle:
            self._system.CloseHandle(self._handle)
            self._handle, self.holds = None, False


def _left_running(process, job) -> bool:
    """Whether programs of the command outlive its first one. On Windows a console window may need a moment to close."""
    if os.name != "nt":
        return _alive(process.pid)
    limit = time.monotonic() + 1
    while job.active() and time.monotonic() < limit:
        time.sleep(0.05)
    return job.active() > 0


def _end(process, grace: float, job=None) -> None:
    """Ask first, then end the whole group. With almost no memory left there is no time to ask."""
    if job:
        job.end()
    if os.name != "nt" and grace:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        limit = time.monotonic() + grace
        while time.monotonic() < limit and _alive(process.pid):
            process.poll()
            time.sleep(0.05)
    if process.poll() is None or os.name != "nt" and _alive(process.pid):
        _terminate(process)


def _beside(large: list[dict]) -> str:
    """The programs that already held memory: when a job does not fit, one of them is often the reason."""
    return " Already running: " + ", ".join(f"{item['name']} ({item['mb']} MB)" for item in large[:3]) + "." if large else ""


def run(argv: list[str], *, need_mb: int, keep_mb: int | None = None, log: str | None = None, timeout: float | None = None, battery: int = BATTERY_START) -> dict:
    _validate_argv(argv)
    program = shutil.which(argv[0])
    if not program:
        raise AgfError(f"Executable not found: {argv[0]}")
    if message := _needs_limit(argv):
        raise AgfError(message)
    room = memory()
    if room is None:
        raise AgfError("The memory of this system cannot be read, so the command cannot be watched; it was not started.")
    keep = keep_free(room["total_mb"]) if keep_mb is None else keep_mb
    base = {"argv": argv, "need_mb": need_mb, "keep_free_mb": keep, "available_before_mb": room["available_mb"]}
    host, waited = windows_host(), 0
    if host and host["free_mb"] < WINDOWS_LOW and give_back(keep):
        time.sleep(3)  # Windows needs a moment to take it
        waited = 3
        room, host = memory() or room, windows_host() or host
    while host and waited < WAIT_SECONDS and largest_job(room, keep, host) < need_mb <= room["available_mb"] - keep:  # only Windows is in the way
        if not waited:
            give_back(keep)
        time.sleep(3)
        waited += 3
        room, host = memory() or room, windows_host() or host
    base["waited_seconds"] = waited
    if (most := largest_job(room, keep, host)) < need_mb:
        windows = f", Windows has {host['free_mb']} MB free" + (f" after {waited} seconds of waiting" if waited else "") if host else ""
        return {**base, "status": "NOT_STARTED", "_exit_code": 1, "other_large_programs": programs()[0][:4],
                "summary": f"Not started: the command needs {need_mb} MB and there is room for {most} MB ({room['available_mb']} MB available, {keep} MB must stay free{windows}).{_beside(programs()[0])}",
                "next_steps": ["agf limits shows what uses the memory", "Use fewer jobs or a smaller model, or wait"]}
    if (now := power()) and not now["plugged_in"]:
        base["battery_percent"] = now["battery_percent"]
        if now["battery_percent"] < battery:
            return {**base, "status": "NOT_STARTED", "_exit_code": 1, "summary": f"Not started: the computer is not plugged in and its battery holds {now['battery_percent']} percent; heavy work needs {battery}.",
                    "next_steps": ["Save the work so far, and ask for the charger", f"A short command may run with less: --battery {BATTERY_STOP + 1}"]}
    boxes, beside = _running(), programs()[0]  # what was large before the command started
    lock, holder = _hold(Path(argv[0]).name)
    if lock is None:
        return {**base, "status": "NOT_STARTED", "_exit_code": 1, "summary": f"Not started: another heavy command is running ({holder}). One at a time."}
    with lock:
        started, lowest, reason = time.monotonic(), room["available_mb"], ""
        options = {"start_new_session": True} if os.name != "nt" else {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
        output = open(log, "ab") if log else None
        try:
            process = subprocess.Popen([program, *argv[1:]], stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT if output else None, **options)
        except OSError as exc:
            raise AgfError(f"Cannot start command: {exc}") from exc
        finally:
            if output:
                output.close()
        job = _Job(process) if os.name == "nt" else None
        if os.name != "nt":
            try:  # polite to the person at the computer, and the first to go if the system has to choose
                os.setpriority(os.PRIO_PGRP, process.pid, 10)
                (PROC / str(process.pid) / "oom_score_adj").write_text("800")
            except OSError:
                pass
        seen, over = [], threading.Event()  # what Windows had free, newest last; asking takes a second, so another thread does it

        def look() -> None:
            while not over.wait(WINDOWS_EVERY):
                if found := windows_host():
                    seen.append(found["free_mb"])
        if host:
            threading.Thread(target=look, daemon=True).start()
        judged, cramped, asked = 0, 0.0, time.monotonic()
        try:
            while process.poll() is None:
                now, waiting = memory(), stalled()  # a container at its own limit counts as waiting too, while the computer has plenty
                cramped = max(cramped, waiting)
                lowest = min(lowest, now["available_mb"]) if now else lowest
                if now and now["available_mb"] < keep:
                    reason = f"only {now['available_mb']} MB was left, and {keep} MB must stay free"
                elif waiting >= STALLED and not (now and now["available_mb"] >= 2 * keep):
                    reason = f"the whole system waited for memory {waiting:.0f} percent of the time"
                elif timeout and time.monotonic() - started > timeout:
                    reason = f"it ran longer than {timeout:g} seconds"
                elif time.monotonic() - asked > 10 and (charge := power()) and not charge["plugged_in"] and charge["battery_percent"] <= BATTERY_STOP:
                    reason = f"the battery holds only {charge['battery_percent']} percent and the computer is not plugged in"
                elif len(seen) > judged:
                    judged = len(seen)
                    if max(seen[-2:]) < WINDOWS_STOP and judged > 1:
                        reason = f"Windows had only {seen[-1]} MB left"
                    elif seen[-1] < WINDOWS_LOW:
                        give_back(keep)
                asked = time.monotonic() if time.monotonic() - asked > 10 else asked
                if reason:
                    _end(process, 3 if now and now["available_mb"] > keep // 2 else 0, job)
                    break
                time.sleep(0.25)
        except BaseException:
            _end(process, 0, job)
            raise
        finally:
            over.set()
        code = process.wait()
        left, watched = _left_running(process, job), not job or job.holds
        if left:
            _end(process, 3, job)
        if job:
            job.close()
    result = {**base, "lowest_available_mb": lowest, "seconds": round(time.monotonic() - started, 1)}
    if seen:
        result["lowest_windows_mb"] = min(seen)
    if log:
        result["paths"] = {"log": str(Path(log).resolve())}
    if left:
        result["findings"] = [{"level": "WARNING", "message": "The command left programs running; they were ended with it."}]
    if not watched:
        result.setdefault("findings", []).append({"level": "WARNING", "message": "Windows did not let the command be grouped: programs that it left running were not looked for."})
    if cramped >= STALLED and lowest >= 2 * keep:
        result.setdefault("findings", []).append({"level": "WARNING", "message": f"It waited for memory up to {cramped:.0f} percent of the time while the computer still had {lowest} MB: "
                                                  "it reached a limit of its own, such as a container's --memory. Raise that limit, or do fewer things at once."})
    if code == 0 and (script := _hides_failures(argv)):
        result.setdefault("findings", []).append({"level": "WARNING", "message": f"{script} has several steps and no 'set -e': exit code 0 only speaks for the last one. Look at the output for a step that failed, or add 'set -e'."})
    if reason:
        still = sorted(_running() - boxes)  # it may belong to somebody else, so it is only named
        note = f" A container that was started meanwhile still runs: {', '.join(still)}. If it is yours: docker stop {still[0]}" if still else ""
        return {**result, "status": "STOPPED", "_exit_code": 1, "other_large_programs": beside[:4], "summary": f"Stopped: {reason}.{_beside(beside)}{note}"}
    return {**result, "status": "PASS" if code == 0 else "FAIL", "command_exit_code": code, "_exit_code": 0 if code == 0 else 1,
            "summary": f"Finished with exit code {code}; at least {lowest} MB stayed available."}


def _run(args) -> dict:
    argv = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
    if not argv:
        raise AgfError("Give the command after --, for example: agf limits run --need 4g -- cmake --build build -j2")
    return run(argv, need_mb=args.need, keep_mb=args.keep, log=args.log, timeout=args.timeout, battery=args.battery)


def _give_back(args) -> dict:
    room, before = memory(), windows_host()
    if room is None or before is None:
        return {"status": "NOT_NEEDED", "summary": "Only Linux inside Windows (WSL) shares its memory in this way; nothing was done."}
    moved = give_back(keep_free(room["total_mb"]))
    time.sleep(5)  # Windows takes the pages back in the background
    after = windows_host() or before
    return {"status": "DONE", "cache_dropped_mb": moved, "windows_free_before_mb": before["free_mb"], "windows_free_mb": after["free_mb"],
            "summary": f"Linux dropped {moved} MB of cached files. Windows had {before['free_mb']} MB free and has {after['free_mb']} MB now."}


def register(children) -> None:
    parser = children.add_parser("limits", help="What this computer can take now; run heavy work so that it stops before the computer does")
    actions = parser.add_subparsers(dest="operation")
    parser.add_argument("--root", help=argparse.SUPPRESS)  # every other command takes it, so it is given here too; this one looks at the whole computer
    parser.set_defaults(func=report, operation=None)
    actions.add_parser("give-back", help="On WSL, return the memory that Linux only uses as a cache of files to Windows").set_defaults(func=_give_back)
    start = actions.add_parser("run", help="Start one heavy command if there is room, watch the memory, end the command when too little is left")
    start.add_argument("--need", type=size_mb, required=True, metavar="SIZE", help="Memory the command is expected to use, such as 1500m or 4g")
    start.add_argument("--keep", type=size_mb, metavar="SIZE", help="Memory that must stay free (default: 15 percent of the total, at most 4g)")
    start.add_argument("--log", metavar="FILE", help="Append the command's output to this file instead of showing it")
    start.add_argument("--timeout", type=float, metavar="SECONDS", help="End the command after this time")
    start.add_argument("--battery", type=int, default=BATTERY_START, metavar="PERCENT", help=f"Without a charger, start only when the battery holds this much (default: {BATTERY_START}); it always stops at {BATTERY_STOP}")
    start.add_argument("argv", nargs=argparse.REMAINDER, metavar="-- COMMAND")
    start.set_defaults(func=_run)

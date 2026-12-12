"""Runs inside the isolated trial container; never imported by agf itself.

For each candidate it starts a fresh Python, installs an audit hook (PEP 578)
and runs the script, so network calls, process starts and file writes are seen
even when the code hides them (for example by building module names at run
time). Shell scripts run without a hook; their stderr is kept. Prints one JSON
document. Standard library only; the container has no network and a read-only
root, so a blocked attempt still shows up as an event.
"""

import json
import os
import subprocess
import sys
import threading

WATCH = ("socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto", "socket.bind",
         "urllib.Request", "http.client.connect", "ftplib.connect", "smtplib.connect", "subprocess.Popen", "os.system", "os.exec",
         "os.posix_spawn", "os.spawn", "os.fork", "ctypes.dlopen")
CHILD = r'''
import json, os, runpy, sys
fd = int(os.environ.pop("AGF_TRIAL_FD"))
watch = set(json.loads(os.environ.pop("AGF_TRIAL_WATCH")))
script = sys.argv[1]
def emit(kind, detail):
    try:
        os.write(fd, (json.dumps({"event": kind, "detail": detail}, default=repr) + "\n").encode())
    except Exception:
        pass
def hook(event, args):
    if event == "open":
        path, mode, flags = (list(args) + [None, None, None])[:3]
        writing = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
        if writing:
            emit("write", str(path))
    elif event in watch or event.startswith("os.exec") or event.startswith("os.spawn"):
        emit(event, [repr(item)[:200] for item in args][:3])
sys.argv = [script]
sys.addaudithook(hook)
runpy.run_path(script, run_name="__main__")
'''


NETWORK_PREFIXES = ("socket.", "urllib.", "http.", "ftplib.", "smtplib.")


def run_python(path):
    read, write = os.pipe()
    environment = dict(os.environ, AGF_TRIAL_FD=str(write), AGF_TRIAL_WATCH=json.dumps(WATCH))
    chunks = []

    def drain():
        # Read while the script runs, so a full pipe cannot stall it; a grandchild holding
        # the write end only delays this thread, which is left behind after the join timeout.
        while True:
            chunk = os.read(read, 65536)
            if not chunk:
                return
            chunks.append(chunk)

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    try:
        process = subprocess.run([sys.executable, "-I", "-B", "-c", CHILD, path], pass_fds=(write,), env=environment, cwd="/tmp",
                                 capture_output=True, timeout=20)
        code, timed_out, stderr = process.returncode, False, process.stderr
    except subprocess.TimeoutExpired as exc:
        code, timed_out, stderr = None, True, exc.stderr or b""
    os.close(write)
    reader.join(timeout=3)
    network, others, writes, malformed, seen = [], [], [], 0, set()
    for line in b"".join(chunks).decode("utf-8", "replace").splitlines():
        if line in seen:
            continue
        seen.add(line)
        try:
            event = json.loads(line)
        except ValueError:
            malformed += 1
            continue
        if not isinstance(event, dict) or not isinstance(event.get("event"), str):
            malformed += 1
            continue
        # Separate buckets: nothing a script writes to the channel can push a network event out.
        if event["event"].startswith(NETWORK_PREFIXES):
            network.append(event)
        elif event["event"] == "write":
            writes.append(event)
        else:
            others.append(event)
    return {"monitored": True, "exit_code": code, "timed_out": timed_out, "events": network[:5000] + others[:200] + writes[:50],
            "writes_seen": len(writes), "malformed": malformed, "stderr_tail": stderr.decode("utf-8", "replace")[-1500:]}


def run_shell(path):
    try:
        with open(path, "rb") as handle:
            first = handle.readline(200).decode("utf-8", "replace")
        words = first[2:].split("#", 1)[0].split() if first.startswith("#!") else []
        interpreter = os.path.basename(words[0]) if words else ""
        if interpreter == "env":
            interpreter = next((os.path.basename(word) for word in words[1:] if not word.startswith("-")), "")
        shell = "/bin/bash" if interpreter == "bash" and os.path.exists("/bin/bash") else "/bin/sh"  # honour a bash shebang
        process = subprocess.run([shell, path], cwd="/tmp", capture_output=True, timeout=20)
        code, timed_out, stderr = process.returncode, False, process.stderr
    except subprocess.TimeoutExpired as exc:
        code, timed_out, stderr = None, True, exc.stderr or b""
    return {"monitored": False, "exit_code": code, "timed_out": timed_out, "events": [],
            "stderr_tail": stderr.decode("utf-8", "replace")[-1500:]}


def main():
    root, candidates = sys.argv[1], sys.argv[2:]
    results = {}
    for relative in candidates:
        path = os.path.join(root, relative)
        results[relative] = run_python(path) if relative.lower().endswith(".py") else run_shell(path)
    print(json.dumps({"python": sys.version.split()[0], "results": results}))


if __name__ == "__main__":
    main()

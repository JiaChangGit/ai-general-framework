"""What AGF does by itself when one of the programs that it downloaded has a serious published hole (user, 2026-12-26).

Only the programs in adapters/tools.json: they lie in AGF's own folder, nobody else uses them, and the old version stays beside
the new one. A repaired version is taken at once, as Dependabot does with security updates, but only after four checks: no notice
names it, its SHA-256 is the one its publisher shows, Trivy finds nothing serious in it, and it starts in a container without a
network. Where the last two cannot run, it has to be a week old. Otherwise the older version, and otherwise the program is off
until somebody judges whether AGF's use of it can reach the hole (the words for that are OpenVEX's)."""

from __future__ import annotations

import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import uuid

from . import alerts, gate, outside
from .common import AgfError, read_json


def _file() -> Path:
    return alerts.STATE.with_name("alerts-own.json")


def _notes() -> dict:
    try:
        value = json.loads(_file().read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return {"by_itself": "off"}  # nobody can tell what the user chose


def _write(value: dict) -> None:
    _file().parent.mkdir(parents=True, exist_ok=True)
    new = _file().with_suffix(f".{uuid.uuid4().hex[:8]}")
    new.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(new, _file())  # never half written: a broken file would lose the user's "off"


def by_itself() -> bool:
    """On unless the user turned it off; never on GitHub's computers, which only report."""
    return _notes().get("by_itself") != "off" and os.environ.get("GITHUB_ACTIONS") != "true"


def switch(value: str) -> None:
    _write({**_notes(), "by_itself": value})


def own() -> dict[str, str]:
    """{name in docs/third-party.json: name in adapters/tools.json}"""
    return {tool["listed"]: name for name, tool in read_json(outside.TABLE)["tools"].items() if tool.get("listed")}


def serious(item: dict) -> bool:
    return item["kind"] == "malicious" or alerts.LEVELS.get(item["level"], 0) >= alerts.LEVELS["HIGH"]


def judged(item: dict) -> dict | None:
    """What somebody wrote about exactly these notices; a new notice asks again."""
    note = _notes().get("judged", {}).get(item["tool"])
    return note if note and item["kind"] != "malicious" and {row["id"] for row in item["notices"]} <= set(note["notices"]) and note["version"] == item["version"] else None


def judge(tool: str, reason: str, why: str, findings: list[dict]) -> dict:
    item = next((item for item in findings if item["tool"].lower() == tool.lower()), None)
    if item is None:
        raise AgfError(f"Nothing is known against {tool}, so there is nothing to judge.")
    if item["kind"] == "malicious":
        raise AgfError(f"{tool} {item['version']} is a poisoned release; how it is used does not matter. {item['do']}")
    if reason not in alerts.REASONS or len(why.split()) < 3 and len(why) < 12:
        raise AgfError(f"Say why the hole cannot be reached: --cannot-reach {tool} --reason {'|'.join(alerts.REASONS)} --why \"which part has the hole, and how AGF uses the program\"")
    note = {"version": item["version"], "notices": [row["id"] for row in item["notices"]], "status": "not_affected", "justification": reason, "why": why,
            "at": datetime.datetime.now().isoformat(timespec="seconds")}
    value = _notes()
    _write({**value, "judged": {**value.get("judged", {}), item["tool"]: note}})
    return note


def stopped(name: str) -> str | None:
    """Before a program runs: why it is off, or None. Reads two small files."""
    if not by_itself():
        return None  # then AGF only reports
    listed = next((listed for listed, key in own().items() if key == name), None)
    for item in (alerts.last() or {}).get("findings", []) if listed else []:
        if item["tool"] == listed and item["version"] == outside.version(name) and serious(item) and not judged(item):
            return (f"{name} {item['version']} is off: {item['message']} {item['do']} Look again and repair it: agf check alerts. If the way AGF uses it cannot reach the "
                    f"hole, write that down: agf check alerts --cannot-reach \"{listed}\" --reason ... --why ...")
    return None


def _tried(folder: Path, program: str, version: str, old: Path | None = None) -> tuple[bool, str | None]:
    """(could it be tried, what speaks against it): scanned, then started once without a network, keys or the user's files.
    A weakness that the `old` copy has too is no reason to stay with it: a repaired version would otherwise be refused for its libraries."""
    scan = gate.run_scanner("trivy", folder)
    bad = [item for item in scan["findings"] if item["level"] == "BLOCK" or item["message"].startswith(("HIGH ", "CRITICAL "))]
    if old and any(item["level"] != "BLOCK" for item in bad):
        had = {item.get("rule") for item in gate.run_scanner("trivy", old)["findings"]}
        bad = [item for item in bad if item["level"] == "BLOCK" or item.get("rule") not in had]
    if bad:
        return True, f"Trivy: {bad[0]['message'][:200]}"
    entry = gate.definitions()["runtime"]
    ok, reason = gate.available(entry)
    if scan["status"] != "ran" or not ok or program.endswith((".exe", ".cmd")):
        return False, scan.get("reason") or reason or "a Windows program does not start in the container"
    name = f"agf-trial-{uuid.uuid4().hex[:12]}"
    command = [gate._docker(), "run", "--rm", "--pull", "never", "--name", name, "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt",
               "no-new-privileges", "--pids-limit", "128", "--memory", "1g", *(gate._user() or ["--user", "65534:65534"]), "--tmpfs", "/tmp:rw,size=64m,mode=1777",
               "-e", "HOME=/tmp", *gate._mount(folder, "/module"), "-w", "/tmp", gate._reference(entry), f"/module/{program}", "--version"]
    try:
        done = subprocess.run(command, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        subprocess.run([gate._docker(), "rm", "-f", name], capture_output=True, timeout=60)
        return True, f"it did not start in the container: {type(error).__name__}"
    said = (done.stdout + done.stderr).decode("utf-8", "replace")
    return True, None if done.returncode == 0 and version in said else f"started in the container it said {said.strip()[:120]!r} and not {version}"


def _one(item: dict, name: str) -> dict:
    against, choices = [], []
    # A version with a small notice left is better than none; one with another serious hole is not.
    if item.get("update_to") and "note" not in item and not item.get("still_serious", "still_open" in item):
        choices.append((item["update_to"], item.get("update_released"), item.get("still_open")))
    if item.get("go_back_to") and not item.get("go_back_still_serious", "go_back_still_open" in item):
        choices.append((item["go_back_to"], item.get("go_back_released"), item.get("go_back_still_open")))
    if item.get("unanswered"):  # what nobody answered about could be against the other versions too
        against, choices = [f"no other version was tried: {'; '.join(item['unanswered'])}"], []
    for release, day, left in choices:
        found = re.search(r"\d+(?:\.\d+)+", release)
        if not found:
            against.append(f"{release}: not a version that AGF can fetch")
            continue
        number, settled = found[0], bool(day) and (datetime.date.today() - datetime.date.fromisoformat(day)).days >= alerts.WAIT_DAYS

        if item["kind"] == "malicious" and not settled:
            against.append(f"{number}: younger than {alerts.WAIT_DAYS} days, and the last release was poisoned")
            continue

        def check(folder: Path, program: str) -> str | None:
            could, problem = _tried(folder, program, number, None if item["kind"] == "malicious" else outside.ready(name))
            return problem if could else None if settled else f"it could not be tried ({problem}) and is younger than {alerts.WAIT_DAYS} days"
        try:
            outside.move(name, number, check)
        except (AgfError, OSError) as error:
            against.append(f"{number}: {error}")
            continue
        return {"tool": item["tool"], "did": "changed", "from": item["version"], "to": number, "because": item["message"], **({"not_taken": against} if against else {}), **({"still_open": left} if left else {}),
                "undo": f"the old version is still in {outside.shelf()}; delete the entry of {name} in {outside.shelf() / outside.MOVED} to go back"}
    if note := judged(item):
        return {"tool": item["tool"], "did": "kept", "because": f"{note['justification']}: {note['why']}"}
    return {"tool": item["tool"], "did": "stopped", "because": item["message"], "not_taken": against or ["no version without this hole is known"]}


def repair(findings: list[dict]) -> list[dict]:
    names = own()
    return [_one(item, names[item["tool"]]) for item in findings if item["tool"] in names and "project" not in item and serious(item)]

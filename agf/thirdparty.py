"""Third-party modules: pin, vet, review, record, and re-verify at every use.

A third-party module is a Git checkout the user cloned themselves, with a
module.json, a LICENSE and skills/<name>/SKILL.md. agf never downloads it.
`module vet` pins the checkout's HEAD, hashes every tracked file, checks the
license and metadata, runs the pinned scanners, lists what can run, and runs
scripts once in the isolated trial. Anything that can run needs a person's
review (`module approve`). The result goes in the user's registry; every later
install, update and status hashes the files again, and a mismatch disables the
module until it is vetted again. Standard library only; Git and Docker are
used when present.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile
import time
import uuid

from . import gate, modules as catalog, profiles, skillspec
from .common import AgfError, json_text, read_json


LICENSE_FILES = ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING", "COPYING.md")
ONLY_SKILLS = ("rules", "guides", "runtime", "option", "evidence")
REQUIRED_SCANNERS = ("gitleaks", "trivy")
OPTIONAL_SCANNERS = ("semgrep",)


def registry_path() -> Path:
    """Per user, never in a project; AGF_REGISTRY points elsewhere (tests, a second profile)."""
    override = os.environ.get("AGF_REGISTRY")
    return Path(override) if override else profiles.user_path().parent / "registry.json"


def load_registry(path: Path | None = None) -> dict:
    path = path or registry_path()
    if not path.is_file():
        return {"version": 1, "modules": {}}
    value = read_json(path)
    if not isinstance(value, dict) or value.get("version") != 1 or not isinstance(value.get("modules"), dict):
        raise AgfError(f"Third-party registry {path} needs \"version\": 1 and a modules object; inspect it before continuing.")
    for entry in value["modules"].values():
        _upgrade_levels(entry)
    return value


OLD_LEVELS = {"WARN": "WARNING", "FAIL": "BLOCK"}


def _upgrade_levels(entry: dict) -> None:
    """Entries recorded before 2026-11-29 used WARN and FAIL; read them as WARNING and BLOCK."""
    if not isinstance(entry, dict):
        return
    upgrade = lambda value: OLD_LEVELS.get(value, value) if isinstance(value, str) else value  # a hand-edited entry may hold anything
    entry["status"] = upgrade(entry.get("status"))
    review = entry.get("review") if isinstance(entry.get("review"), dict) else {}
    if "verdict" in review:
        review["verdict"] = upgrade(review["verdict"])
    findings = review.get("findings")
    for item in findings if isinstance(findings, list) else []:
        if isinstance(item, dict):
            item["level"] = upgrade(item.get("level"))


def save_registry(value: dict, path: Path | None = None) -> Path:
    path = path or registry_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(json_text(value).encode("utf-8"))
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()
    return path


def _git(root: Path, *args: str) -> str:
    git = shutil.which("git")
    if not git:
        raise AgfError("Git is not on PATH; a third-party module must be a Git checkout so its commit can be pinned.")
    try:
        process = subprocess.run([git, "-C", str(root), *args], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AgfError(f"Git did not answer in {root}: {exc}") from exc
    if process.returncode:
        raise AgfError(f"{root} is not a usable Git checkout: {process.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return process.stdout.decode("utf-8", "replace")


def _pin(root: Path) -> tuple[str, list[str]]:
    """The checkout's HEAD and its tracked files; refuses uncommitted or untracked changes."""
    top = Path(_git(root, "rev-parse", "--show-toplevel").strip()).resolve()
    if top != root:
        raise AgfError(f"Pass the checkout's top directory {top}, not {root}.")
    dirty = _git(root, "status", "--porcelain", "--untracked-files=all").strip()
    if dirty:
        raise AgfError(f"{root} has uncommitted or untracked changes; commit or remove them so the reviewed content is one commit.")
    commit = _git(root, "rev-parse", "HEAD").strip()
    tracked = [name for name in _git(root, "ls-files", "-z").split("\0") if name]
    return commit, sorted(tracked)


def _hash(root: Path, names: list[str]) -> dict[str, str]:
    found = {}
    for name in names:
        path = root / name
        current = root
        for part in Path(name).parts:
            current = current / part
            if current.is_symlink():
                raise AgfError(f"{name} is a symlink; third-party modules may not contain symlinks.")
        if path.is_dir():
            raise AgfError(f"{name} is a Git submodule or a directory in the index; third-party modules may not contain submodules.")
        if not path.is_file():
            raise AgfError(f"{name} is in the Git index but not on disk (sparse or skip-worktree); check out every file first.")
        found[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


def installed(relative: str, skills) -> bool:
    """Whether project install copies this tracked file: only files under skills/<declared skill>/, no dot or cache parts."""
    parts = PurePosixPath(relative).parts
    return (len(parts) > 2 and parts[0] == "skills" and parts[1] in skills and relative.startswith(f"skills/{parts[1]}/")
            and not any(part.startswith(".") or part == "__pycache__" for part in parts[2:]) and not relative.endswith(".pyc"))


def _clean_copy(root: Path, files: dict, target: Path) -> None:
    """The tracked files without the scanners' own settings, so a module cannot silence the scan of itself."""
    for name in files:
        if name in gate.SCANNER_SETTINGS or Path(name).name in gate.SCANNER_SETTINGS:
            continue
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((root / name).read_bytes())


def _definition(root: Path) -> dict:
    path = root / "module.json"
    if not path.is_file():
        raise AgfError(f"{root} has no module.json at its top; a third-party module needs one with name, version, summary, license and skills.")
    module = catalog._validate(root, path, None, True, folder_name=False)
    missing = [field for field in ("version", "summary", "license") if not module.get(field)]
    if missing:
        raise AgfError(f"module.json of a third-party module needs {', '.join(missing)}.")
    extra = [field for field in ONLY_SKILLS if module.get(field)]
    if extra or module["default"]:
        raise AgfError(f"A third-party module may only carry skills; remove {', '.join(extra) or 'default'} from module.json.")
    if not module["skills"]:
        raise AgfError("A third-party module needs at least one skill under skills/<name>/SKILL.md.")
    return module


def vet(path: str, apply: bool = False, pull: bool = False, built_in: dict | None = None) -> dict:
    root = Path(path).resolve()
    if not root.is_dir():
        raise AgfError(f"Not a directory: {root}")
    commit, tracked = _pin(root)
    module = _definition(root)
    built_in = built_in if built_in is not None else catalog.load(gate.SOURCE, require_files=False)
    findings = []

    def add(level: str, rule: str, message: str, where: str | None = None) -> None:
        findings.append({"tool": "agf", "level": level, "rule": rule, "path": where, "message": message})

    if module["name"] in built_in:
        add("BLOCK", "name-collision", f"{module['name']} is a built-in module name")
    owners = catalog.skill_owners(built_in)
    for skill in module["skills"]:
        if skill in owners:
            add("BLOCK", "skill-collision", f"skill {skill} already comes with the framework (module {owners[skill]})", f"skills/{skill}")
    files = _hash(root, tracked)
    if not any(name in files for name in LICENSE_FILES):
        add("BLOCK", "license", "no LICENSE or COPYING file at the top; without one the module may not be used")
    for skill in module["skills"]:
        for item in skillspec.check(root / "skills" / skill / "SKILL.md"):
            findings.append({"tool": "skillspec", "level": item["level"], "rule": "agent-skills-spec", "path": f"skills/{item['path']}", "message": item["message"]})
    found = gate.inventory(root)
    for name in found["symlinks"]:
        add("BLOCK", "symlink", "symlinks are not allowed", name)
    for item in found["network_indicators"]:
        if installed(item["path"], module["skills"]):
            add("WARNING", "network-text", f"line {item['line']} looks like network use: {item['text']}", item["path"])
    for name in found["scanner_settings"]:
        add("WARNING", "scanner-settings", "scanner settings inside the module; they were left out so the scan uses the framework's own rules", name)
    for item in found["suppression_markers"]:
        add("WARNING", "suppression", f"line {item['line']} tells a scanner to skip something: {item['text']}", item["path"])
    tools = []
    with tempfile.TemporaryDirectory(prefix="agf-vet-") as clean:
        _clean_copy(root, files, Path(clean))
        for tool in REQUIRED_SCANNERS + OPTIONAL_SCANNERS:
            result = gate.run_scanner(tool, Path(clean), pull=pull)
            tools.append({key: result.get(key) for key in ("tool", "version", "digest", "status", "reason", "unparsed")})
            gate.by_location(result["findings"], True, lambda path: installed(path, module["skills"]))
            findings.extend(result["findings"])
            if result["status"] != "ran":
                add("BLOCK" if tool in REQUIRED_SCANNERS else "WARNING", "not-scanned", f"{tool} did not run: {result.get('reason')}")
    # Only what install copies reaches a project; the rest (eval harnesses, sites, plugin files for other hosts) is listed, not run.
    executables = [item for item in found["executables"] if installed(item["path"], module["skills"])]
    not_installed = [item for item in found["executables"] if not installed(item["path"], module["skills"])]
    if not_installed:
        examples = ", ".join(item["path"] for item in not_installed[:5])
        add("INFO", "not-installed", f"{len(not_installed)} files that can run sit outside skills/<name>/ and are never installed, so they were not run: {examples}"
            + (" ..." if len(not_installed) > 5 else ""))
    trial = {"status": "nothing_to_run"}
    if executables:
        trial = gate.trial(root, [item["path"] for item in executables], pull=pull)
        findings.extend(trial["findings"])
        if trial["status"] in ("unavailable", "error"):
            add("BLOCK", "not-trialed", f"the isolated trial did not run: {trial.get('reason')}")
        folders: dict = {}
        for name in trial.get("not_run", []):
            folders.setdefault(str(PurePosixPath(name).parent), []).append(PurePosixPath(name).name)
        for folder, names in sorted(folders.items()):
            listed = ", ".join(names[:6]) + (" ..." if len(names) > 6 else "")
            add("WARNING", "not-trialed", f"{len(names)} files of a kind the trial does not run; a person has to read them: {listed}", folder)
    verdict = gate.worst(item["level"] for item in findings)
    verdict = "PASS" if verdict == "INFO" else verdict  # INFO is a note, not a reason to stop
    status = verdict if verdict == "BLOCK" or not executables else "NEEDS_REVIEW"
    entry = {"path": str(root), "commit": commit, "version": module["version"], "license": module["license"], "files": files,
             "module": {key: module[key] for key in ("name", "version", "summary", "license", "skills", "requires", "conflicts", "hosts", "permissions", "maturity")},
             "review": {"verdict": verdict, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "findings": findings, "executables": executables,
                        "not_installed": not_installed, "tools": tools,
                        "trial": {key: trial.get(key) for key in ("status", "image", "digest", "ran", "not_run", "reason")}},
             "human": None, "status": status, "disabled_reason": None}
    registry = load_registry()
    previous = registry["modules"].get(module["name"])
    if (previous and previous.get("human") and previous.get("commit") == commit and previous.get("files") == files and status == "NEEDS_REVIEW"
            and previous["human"].get("files") == [item["path"] for item in executables]):
        entry["human"], entry["status"] = previous["human"], verdict
    report = {"command": "module vet", "name": module["name"], "path": str(root), "commit": commit, "status": entry["status"], "verdict": verdict,
              "executables": executables, "not_installed": not_installed, "findings": findings, "tools": tools, "trial": entry["review"]["trial"], "applied": False,
              "registry": str(registry_path()),
              "summary": f"{module['name']} {module['version']} at {commit[:12]}: {entry['status']} ({sum(1 for item in findings if item['level'] == 'BLOCK')} BLOCK, "
                         f"{sum(1 for item in findings if item['level'] == 'WARNING')} WARNING, {len(executables)} files that can run).",
              "next_steps": _next(entry["status"], module["name"], apply),
              "meaning": "Screening, not proof of safety. Declared permissions are self-reported; the trial sees only what runs when a script starts with no arguments.",
              "_exit_code": 1 if entry["status"] == "BLOCK" else 0}
    if apply:
        registry["modules"][module["name"]] = entry
        save_registry(registry)
        report["applied"] = True
    return report


def _next(status: str, name: str, applied: bool) -> list[str]:
    if not applied and status != "BLOCK":
        return [f"Run the same command with --apply to record the result for {name}."]
    if status == "NEEDS_REVIEW":
        return [f"Read every file listed under executables, then record who did: agf module approve {name} --by NAME --apply (NAME is the reader)"]
    if status == "WARNING":
        return [f"Read the warnings; to install anyway, pass --accept-warn {name} to project install or update."]
    if status == "BLOCK":
        return ["Fix or drop the module; BLOCK cannot be installed."]
    return []


def check(entry: dict) -> str | None:
    """Why an entry cannot be used now, or None: the files and commit must match what was reviewed."""
    root = Path(entry["path"])
    if entry.get("status") == "DISABLED":
        return entry.get("disabled_reason") or "disabled"
    if not root.is_dir():
        return f"the checkout {root} is gone"
    try:
        commit, tracked = _pin(root)
        if commit != entry["commit"]:
            return f"HEAD moved from {entry['commit'][:12]} to {commit[:12]}"
        files = _hash(root, tracked)
    except (AgfError, OSError) as exc:
        return str(exc)
    if files != entry["files"]:
        changed = sorted(name for name in set(files) | set(entry["files"]) if files.get(name) != entry["files"].get(name))
        return f"files changed since the review: {', '.join(changed[:5])}"
    return None


def vouches(name: str, commit: str | None = None, accept_warn: bool = True) -> str | None:
    """Why the registry does not vouch for this module (at this commit, when given) right now, or None."""
    entry = load_registry()["modules"].get(name)
    if entry is None:
        return f"{name} is not in this user's third-party registry; run agf module vet <checkout> --apply first"
    problem = check(entry)
    if problem:
        return f"{name} is disabled: {problem}; vet it again"
    if entry["status"] not in ("PASS", "WARNING"):
        return f"{name} is {entry['status']}" + ("; a person has to review what can run (agf module approve)" if entry["status"] == "NEEDS_REVIEW" else "")
    # The status string alone is not enough: anything that can run needs an approval for this commit.
    executables = entry.get("review", {}).get("executables") or []
    human = entry.get("human") or {}
    if executables and human.get("commit") != entry["commit"]:
        return f"{name} has files that can run but no approval recorded for commit {entry['commit'][:12]}"
    if entry["status"] == "WARNING" and not accept_warn:
        return f"{name} has warnings from its review; pass --accept-warn {name} after reading them"
    if commit and entry["commit"] != commit:
        return f"the registry vouches for {name} at {entry['commit'][:12]}, not at the installed {commit[:12]}; run project update"
    return None


def usable(name: str, accept_warn: bool = False) -> tuple[dict | None, str | None]:
    """The registry entry for an install, or the reason it is blocked."""
    problem = vouches(name, accept_warn=accept_warn)
    if problem:
        return None, problem
    return load_registry()["modules"][name], None


def approve(name: str, by: str, apply: bool = False) -> dict:
    registry = load_registry()
    entry = registry["modules"].get(name)
    if entry is None:
        raise AgfError(f"{name} is not in the third-party registry; vet it first.")
    if not by.strip():
        raise AgfError("--by names the person who read the files.")
    problem = check(entry)
    if problem:
        raise AgfError(f"{name} cannot be approved: {problem}. Vet it again.")
    if entry["review"]["verdict"] == "BLOCK":
        raise AgfError(f"{name} failed its review; BLOCK cannot be approved.")
    files = [item["path"] for item in entry["review"]["executables"]]
    report = {"command": "module approve", "name": name, "commit": entry["commit"], "files": files, "by": by, "applied": False,
              "status": entry["review"]["verdict"], "summary": f"{by} read {len(files)} files of {name} at {entry['commit'][:12]}.",
              "meaning": "This records that a person read these files at this commit. agf cannot check that they did."}
    if apply:
        entry["human"] = {"by": by, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "commit": entry["commit"], "files": files}
        entry["status"] = entry["review"]["verdict"]
        save_registry(registry)
        report["applied"] = True
    return report


def verify(name: str | None = None, apply: bool = False) -> dict:
    registry = load_registry()
    names = [name] if name else sorted(registry["modules"])
    results = []
    for item in names:
        entry = registry["modules"].get(item)
        if entry is None:
            raise AgfError(f"{item} is not in the third-party registry.")
        problem = check(entry) if entry.get("status") != "DISABLED" else None
        if problem and apply:
            entry["status"], entry["disabled_reason"] = "DISABLED", problem
        results.append({"name": item, "status": "DISABLED" if problem else entry["status"], "problem": problem or entry.get("disabled_reason")})
    if apply and any(result["problem"] for result in results):
        save_registry(registry)
    failed = [result for result in results if result["status"] in ("DISABLED", "BLOCK")]
    return {"command": "module verify", "modules": results, "applied": apply, "registry": str(registry_path()),
            "status": "BLOCK" if failed else "PASS",
            "summary": f"{len(results) - len(failed)} of {len(results)} third-party modules match their review.",
            "_exit_code": 1 if failed else 0}

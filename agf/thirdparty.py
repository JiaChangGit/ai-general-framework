"""Third-party modules: pin, vet, review, record, and re-verify at every use.

A third-party module is a Git checkout the user cloned themselves. With a
module.json it says what it brings; without one (most skill projects) vet finds
the skills itself: skills/<name>/, skills/<group>/<name>/, one SKILL.md at the
top, or the folders a Claude Code plugin manifest names (round 4, 2026-12-19).
agf never downloads it.
`agf install module vet` pins the checkout's HEAD, hashes every tracked file, checks the
license and metadata, runs the pinned scanners, lists what can run, and runs
scripts once in the isolated trial. Anything that can run needs a person's
review (`agf install module approve`). The result goes in the user's registry; every later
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
import re
import shutil
import subprocess
import tempfile
import time
import uuid

from . import gate, grants, modules as catalog, profiles, skillspec
from .common import AgfError, json_text, read_json


LICENSE_FILES = ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING", "COPYING.md")
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")  # a skill's name becomes a folder here; the specification also allows other letters
ONLY_SKILLS = ("rules", "guides", "runtime", "option", "evidence")
REQUIRED_SCANNERS = ("gitleaks", "trivy")
OPTIONAL_SCANNERS = ("semgrep",)
# The user's licence list (2026-12-15): permissive licences, MPL-2.0, CC0 and the GPL family. Order matters: the
# narrower text first (BSD-3 before BSD-2, AGPL and LGPL before GPL).
LICENSE_TEXT = (
    ("MIT", ("permission is hereby granted, free of charge", "mit license")),
    ("Apache-2.0", ("apache license", "www.apache.org/licenses/license-2.0")),
    ("BSD-3-Clause", ("neither the name", "bsd 3-clause")),
    ("BSD-2-Clause", ("redistribution and use in source and binary forms", "bsd 2-clause")),
    ("ISC", ("isc license", "permission to use, copy, modify, and/or distribute this software")),
    ("MPL-2.0", ("mozilla public license version 2.0", "mozilla public license, v. 2.0")),
    ("CC0-1.0", ("cc0 1.0 universal",)),
    ("AGPL-3.0", ("gnu affero general public license",)),
    ("LGPL", ("gnu lesser general public license",)),
    ("GPL", ("gnu general public license",)),
)
ALLOWED_LICENSE = re.compile(r"(?:MIT|Apache-2\.0|0?BSD(?:-[0-9]-Clause)?|ISC|MPL-2\.0|CC0-1\.0|(?:A|L)?GPL(?:-[0-9.]+(?:-only|-or-later|\+)?)?)", re.I)
# Agent Skills folders a top-level SKILL.md brings along; the rest of a repository top (README, tests, CI) is not the skill.
ROOT_PARTS = ("scripts", "references", "assets")
COMMAND_BLOCK = re.compile(r"^\s*```\s*(?:bash|sh|shell|zsh|console|powershell|pwsh|ps1)\b", re.M | re.I)
HOST_RUNS = re.compile(r"!`[^`\n]+`")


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


def paths_of(module: dict) -> dict[str, str]:
    """Each skill's folder in the checkout ("" for a SKILL.md at the top); modules recorded before round 4 use skills/<name>."""
    recorded = module.get("paths")
    return dict(recorded) if isinstance(recorded, dict) else {skill: f"skills/{skill}" for skill in module["skills"]}


def folder_of(value) -> str:
    """A paths value is a folder, or for a top-level skill ["", parts it uses...]."""
    return value if isinstance(value, str) else value[0]


def install_name(relative: str, paths: dict) -> str | None:
    """Where agf install exact puts this tracked file below .agents/skills/ (<skill>/<rest>), or None when it is not copied:
    only files inside a skill's folder, no dot or cache parts. A top-level skill brings its SKILL.md and only the
    scripts/, references/ or assets/ folders its SKILL.md mentions; the rest of a repository top is not the skill."""
    if relative.endswith(".pyc"):
        return None
    for skill, value in paths.items():
        folder = folder_of(value)
        if folder == "":
            parts = () if isinstance(value, str) else tuple(value[1:])
            rest = relative if relative == "SKILL.md" or PurePosixPath(relative).parts[0] in parts and "/" in relative else None
        else:
            rest = relative[len(folder) + 1:] if relative.startswith(folder + "/") else None
        if rest and not any(part.startswith(".") or part == "__pycache__" for part in PurePosixPath(rest).parts):
            return f"{skill}/{rest}"
    return None


def installed(relative: str, skills) -> bool:
    """Whether agf install exact copies this tracked file (skills: a list of names under skills/<name>/, or a paths mapping)."""
    return install_name(relative, skills if isinstance(skills, dict) else {skill: f"skills/{skill}" for skill in skills}) is not None


def license_kind(text: str) -> str | None:
    """The licence a LICENSE file's text names, from LICENSE_TEXT, or None when it is not recognised."""
    lowered = " ".join(text.lower().split())
    for kind, markers in LICENSE_TEXT:
        if any(marker in lowered for marker in markers):
            return kind
    return None


def allowed_license(kind) -> bool:
    return isinstance(kind, str) and bool(ALLOWED_LICENSE.fullmatch(kind.strip()))


def _license_file(root: Path, files: dict, folder: str) -> str | None:
    for name in LICENSE_FILES:
        relative = f"{folder}/{name}" if folder else name
        if relative in files:
            return relative
    return None


def _skill_folders(root: Path, tracked: list[str]) -> tuple[list[str], str | None]:
    """Candidate skill folders: what .claude-plugin/plugin.json names under "skills", or else the known layouts."""
    with_skill = {str(PurePosixPath(name).parent) if "/" in name else "" for name in tracked if PurePosixPath(name).name == "SKILL.md"}
    manifest = root / ".claude-plugin" / "plugin.json"
    named = None
    if ".claude-plugin/plugin.json" in tracked:
        try:
            value = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise AgfError(f".claude-plugin/plugin.json cannot be read: {exc}") from exc
        named = value.get("skills") if isinstance(value, dict) else None
        named = [named] if isinstance(named, str) else named
    if named:
        found = []
        for entry in named:
            if not isinstance(entry, str):
                raise AgfError(".claude-plugin/plugin.json lists a skill path that is not text.")
            folder = PurePosixPath(entry.strip()).as_posix()
            folder = "" if folder in (".", "./", "") else folder.removeprefix("./").rstrip("/")
            if folder.startswith("/") or ".." in PurePosixPath(folder).parts:
                raise AgfError(f".claude-plugin/plugin.json names {entry}, outside the checkout.")
            if folder in with_skill:
                found.append(folder)
            else:  # a folder of skill folders
                found += sorted(item for item in with_skill if item.startswith(folder + "/" if folder else "") and item.count("/") == folder.count("/") + (1 if folder else 0))
        return sorted(set(found)), ".claude-plugin/plugin.json"
    layout = [item for item in with_skill if item == "" or (item.startswith("skills/") and item.count("/") in (1, 2))]
    return sorted(layout), None


def _skill_text(root: Path, folder: str) -> str:
    return (root / folder / "SKILL.md").read_text(encoding="utf-8-sig", errors="replace")


def discover(root: Path, tracked: list[str], files: dict, selected=None, name: str | None = None) -> tuple[dict, list[dict]]:
    """A module definition for a checkout without module.json, and the findings about how it was found."""
    findings = []
    folders, manifest = _skill_folders(root, tracked)
    if not folders:
        raise AgfError(f"{root} has no module.json and no SKILL.md in skills/<name>/, skills/<group>/<name>/ or at its top.")
    by_name: dict[str, list[str]] = {}
    for folder, answer in zip(folders, skillspec.read([_skill_text(root, folder) for folder in folders])):
        fields = answer["fields"]
        skill = str((fields or {}).get("name") or PurePosixPath(folder or root.name).name)
        if not NAME.fullmatch(skill) or len(skill) > 64:  # the name becomes a folder under .agents/skills/
            findings.append({"tool": "agf", "level": "BLOCK", "rule": "skill-name", "path": f"{folder}/SKILL.md" if folder else "SKILL.md",
                             "message": f"the skill name {skill[:80]!r} is not 1-64 lowercase letters, digits and hyphens; it is left out"})
            continue
        by_name.setdefault(skill, []).append(folder)
    paths = {}
    for skill, places in sorted(by_name.items()):
        if len(places) > 1:
            contents = {place: {install_name(item, {skill: place}): files[item] for item in files if install_name(item, {skill: place})} for place in places}
            if len({json.dumps(value, sort_keys=True) for value in contents.values()}) > 1:
                findings.append({"tool": "agf", "level": "BLOCK", "rule": "skill-duplicate", "path": ", ".join(places),
                                 "message": f"two different skills are both named {skill}"})
            places = sorted(places, key=lambda place: (place == "", place))  # identical copies: the one in a skills folder
        paths[skill] = places[0]
        if places[0] == "":  # the folders a top-level SKILL.md names; README images and repository tools are not the skill
            text = (root / "SKILL.md").read_text(encoding="utf-8", errors="replace")
            paths[skill] = [""] + [part for part in ROOT_PARTS if f"{part}/" in text]
    if selected:
        unknown = sorted(set(selected) - set(paths))
        if unknown:
            raise AgfError(f"No skill named {', '.join(unknown)} here; found: {', '.join(sorted(paths))}.")
        paths = {skill: folder for skill, folder in paths.items() if skill in selected}
    plugin = {}
    if manifest:
        plugin = json.loads((root / manifest).read_text(encoding="utf-8"))
    label = name or (plugin.get("name") if isinstance(plugin.get("name"), str) else None) or root.name
    label = re.sub(r"[^a-z0-9-]+", "-", label.lower()).strip("-") or "third-party"
    module = {"name": label, "version": None, "summary": plugin.get("description") if isinstance(plugin.get("description"), str) else
              f"{len(paths)} skills from {root.name}", "license": None, "skills": sorted(paths), "paths": paths, "requires": [],
              "conflicts": [], "hosts": list(catalog.HOSTS), "permissions": [], "maturity": "Draft", "default": False}
    return module, findings


def _declared_tools(fields: dict | None) -> set[str] | None:
    """The tool names a SKILL.md's allowed-tools field declares, or None when it declares nothing."""
    value = (fields or {}).get("allowed-tools")
    if value is None or value == "":
        return None
    text = " ".join(value) if isinstance(value, list) else str(value)
    return {token.split("(")[0] for token in re.findall(r"[A-Za-z_][\w-]*(?:\([^)]*\))?", text)}


def permissions_check(root: Path, paths: dict, found: dict) -> tuple[list[dict], list[str], list[str]]:
    """Compare each skill's declared allowed-tools with what it ships: scripts, commands for the model or the host, and
    network lines. Returns findings, the SKILL.md files a person has to read, and the module permissions that follow."""
    findings, to_read, permissions = [], [], set()
    for skill, value in sorted(paths.items()):
        folder = folder_of(value)
        skill_md = f"{folder}/SKILL.md" if folder else "SKILL.md"
        text = _skill_text(root, folder)
        declared = _declared_tools(skillspec.read([text])[0]["fields"])
        scripts = [item["path"] for item in found["executables"] if item["path"] != skill_md and install_name(item["path"], {skill: value})]
        commands = bool(COMMAND_BLOCK.search(text) or HOST_RUNS.search(text))
        network = [item for item in found["network_indicators"] if install_name(item["path"], {skill: value})]
        runs = bool(scripts) or commands
        if runs:
            permissions.add("run_commands")
        if network:
            permissions.add("network")
        if declared is None:  # the user's rule (2026-12-19): scripts or commands without a declaration need a person; network
            if runs:          # lines alone stay the network-text warning that --accept-warn covers
                what = " and ".join(part for part, present in (("scripts", scripts), ("commands for the model or the host", commands)) if present)
                findings.append({"tool": "agf", "level": "INFO", "rule": "undeclared-permissions", "path": skill_md,  # the approval covers it
                                 "message": f"{skill} declares no allowed-tools but ships {what}; a person has to read it"})
                to_read.append(skill_md)
            continue
        if runs and "Bash" not in declared:
            findings.append({"tool": "agf", "level": "BLOCK", "rule": "declared-permissions", "path": skill_md,
                             "message": f"{skill} declares allowed-tools {', '.join(sorted(declared))} without Bash, but ships scripts or commands"})
        if network and not declared & {"Bash", "WebFetch", "WebSearch"}:
            findings.append({"tool": "agf", "level": "BLOCK", "rule": "declared-permissions", "path": skill_md,
                             "message": f"{skill} declares allowed-tools {', '.join(sorted(declared))} without network tools, but has network lines"})
    return findings, to_read, sorted(permissions)


SKILLSPECTOR_LEVELS = {"CRITICAL": "BLOCK", "HIGH": "WARNING"}


def skillspector(copy: Path, paths: dict) -> dict:
    """Run NVIDIA SkillSpector on each skill's installed files when a locally built image is there (round 4: optional,
    NVIDIA publishes no image pinned by digest). Offline, read-only, no capabilities; --no-llm."""
    docker = shutil.which("docker")
    image = os.environ.get("AGF_SKILLSPECTOR_IMAGE")
    if docker and not image:
        try:
            listed = subprocess.run([docker, "images", "--format", "{{.Repository}}:{{.Tag}}", "agf-vet/skillspector"], capture_output=True, text=True, timeout=30)
            image = next((line for line in listed.stdout.split() if line and not line.endswith(":<none>")), None)
        except (OSError, subprocess.TimeoutExpired):
            image = None
    if not docker or not image:
        return {"status": "skipped", "reason": "no local SkillSpector image (build agf-vet/skillspector from NVIDIA/SkillSpector to use it)", "findings": []}
    results, findings = {}, []
    for skill in sorted(paths):
        folder = copy / skill
        try:
            # The invocation verified on 2026-12-15, see studies/records/vetting-2026-12-15.md.
            process = subprocess.run([docker, "run", "--rm", "--pull", "never", "--network", "none", "--read-only", "--tmpfs", "/tmp", "--tmpfs", "/home/skillspector",
                                      "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "-v", f"{folder}:/scan/target:ro", image,
                                      "scan", "/scan/target", "--no-llm", "--format", "json"],
                                     capture_output=True, timeout=600)
            report = json.loads(process.stdout.decode("utf-8", "replace"))
            severity = str(report.get("risk_assessment", {}).get("severity", "")).upper()
        except (OSError, subprocess.TimeoutExpired, ValueError, AttributeError) as exc:
            findings.append({"tool": "skillspector", "level": "WARNING", "rule": "not-scanned", "path": skill, "message": f"SkillSpector did not finish: {exc}"})
            continue
        results[skill] = {"severity": severity, "recommendation": report.get("risk_assessment", {}).get("recommendation"), "issues": len(report.get("issues") or [])}
        if severity in SKILLSPECTOR_LEVELS:
            findings.append({"tool": "skillspector", "level": SKILLSPECTOR_LEVELS[severity], "rule": "skillspector", "path": skill,
                             "message": f"SkillSpector rates {skill} {severity} ({results[skill]['issues']} issues, {results[skill]['recommendation']})"})
    return {"status": "ran", "image": image, "skills": results, "findings": findings}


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


def vet(path: str, apply: bool = False, pull: bool = False, built_in: dict | None = None, skills=None, name: str | None = None) -> dict:
    root = Path(path).resolve()
    if not root.is_dir():
        raise AgfError(f"Not a directory: {root}")
    commit, tracked = _pin(root)
    files = _hash(root, tracked)
    findings = []
    if (root / "module.json").is_file():
        if skills or name:
            raise AgfError("This checkout has a module.json, which already says what it brings; drop --skill and --name.")
        module = _definition(root)
    else:
        module, findings = discover(root, tracked, files, skills, name)
        module["version"] = commit[:12]
    paths = paths_of(module)
    built_in = built_in if built_in is not None else catalog.load(gate.SOURCE, require_files=False)

    def add(level: str, rule: str, message: str, where: str | None = None) -> None:
        findings.append({"tool": "agf", "level": level, "rule": rule, "path": where, "message": message})

    if module["name"] in built_in:
        add("BLOCK", "name-collision", f"{module['name']} is a built-in module name")
    owners = catalog.skill_owners(built_in)
    for skill in module["skills"]:
        if skill in owners:
            add("BLOCK", "skill-collision", f"skill {skill} already comes with the framework (module {owners[skill]})", f"skills/{skill}")
    if "paths" not in module:  # module.json declares its licence; the file must be there and the kind on the user's list
        if not any(item in files for item in LICENSE_FILES):
            add("BLOCK", "license", "no LICENSE or COPYING file at the top; without one the module may not be used")
        elif not allowed_license(module["license"]):
            add("BLOCK", "license", f"licence {module['license']} is not on the list (MIT, Apache-2.0, BSD, ISC, MPL-2.0, CC0, GPL family)")
    else:  # no module.json: the licence file at the top, or else each skill folder's own
        kinds = set()
        top = _license_file(root, files, "")
        for skill, value in sorted(paths.items()):
            folder = folder_of(value)
            found_file = top or (_license_file(root, files, folder) if folder else None)
            kind = license_kind((root / found_file).read_text(encoding="utf-8", errors="replace")) if found_file else None
            if not found_file:
                add("BLOCK", "license", f"{skill}: no LICENSE or COPYING file at the top or in its folder; it may not be used", folder or "SKILL.md")
            elif not allowed_license(kind):
                add("BLOCK", "license", f"{skill}: {found_file} is {'not a recognised licence' if kind is None else kind}, which is not on the list "
                    "(MIT, Apache-2.0, BSD, ISC, MPL-2.0, CC0, GPL family)", found_file)
            kinds.add(kind or "unknown")
        module["license"] = ", ".join(sorted(kinds))
    for skill, value in sorted(paths.items()):
        folder = folder_of(value)
        skill_md = f"{folder}/SKILL.md" if folder else "SKILL.md"
        for item in skillspec.check(_skill_text(root, folder), skill if "paths" in module and not folder else PurePosixPath(folder).name or root.name):  # a top-level SKILL.md installs as <skill>/
            findings.append({"tool": "skills-ref", "level": item["level"], "rule": "agent-skills-spec", "path": skill_md, "message": item["message"]})
    found = gate.inventory(root)
    for item in found["symlinks"]:
        add("BLOCK", "symlink", "symlinks are not allowed", item)
    declared_findings, to_read, actual = permissions_check(root, paths, found)
    findings.extend(declared_findings)
    if "paths" in module:
        module["permissions"] = actual
    for item in found["network_indicators"]:
        if installed(item["path"], paths):
            add("WARNING", "network-text", f"line {item['line']} looks like network use: {item['text']}", item["path"])
    for item in found["scanner_settings"]:
        add("WARNING", "scanner-settings", "scanner settings inside the module; they were left out so the scan uses the framework's own rules", item)
    for item in found["suppression_markers"]:
        add("WARNING", "suppression", f"line {item['line']} tells a scanner to skip something: {item['text']}", item["path"])
    tools = []
    with tempfile.TemporaryDirectory(prefix="agf-vet-") as clean:
        _clean_copy(root, files, Path(clean))
        for tool in REQUIRED_SCANNERS + OPTIONAL_SCANNERS:
            result = gate.run_scanner(tool, Path(clean), pull=pull)
            tools.append({key: result.get(key) for key in ("tool", "version", "digest", "status", "reason", "unparsed")})
            gate.by_location(result["findings"], True, lambda path: installed(path, paths))
            findings.extend(result["findings"])
            if result["status"] != "ran":
                add("BLOCK" if tool in REQUIRED_SCANNERS else "WARNING", "not-scanned", f"{tool} did not run: {result.get('reason')}")
        for relative in files:  # what install would copy, laid out as the installed skill folders
            target = install_name(relative, paths)
            if target:
                (Path(clean) / "installed" / target).parent.mkdir(parents=True, exist_ok=True)
                (Path(clean) / "installed" / target).write_bytes((root / relative).read_bytes())
        spector = skillspector(Path(clean) / "installed", paths)
        findings.extend(spector.pop("findings"))
    # Only what install copies reaches a project; the rest (eval harnesses, sites, plugin files for other hosts) is listed, not run.
    executables = [item for item in found["executables"] if installed(item["path"], paths)]
    not_installed = [item for item in found["executables"] if not installed(item["path"], paths)]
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
    read = sorted({item["path"] for item in executables} | set(to_read))
    status = verdict if verdict == "BLOCK" or not read else "NEEDS_REVIEW"
    entry = {"path": str(root), "commit": commit, "version": module["version"], "license": module["license"], "files": files,
             "module": {**{key: module[key] for key in ("name", "version", "summary", "license", "skills", "requires", "conflicts", "hosts", "permissions", "maturity")},
                        "paths": paths},
             "review": {"verdict": verdict, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "findings": findings, "executables": executables,
                        "to_read": read, "skillspector": spector, "not_installed": not_installed, "tools": tools,
                        "trial": {key: trial.get(key) for key in ("status", "image", "digest", "ran", "not_run", "reason")}},
             "human": None, "status": status, "disabled_reason": None}
    registry = load_registry()
    previous = registry["modules"].get(module["name"])
    if (previous and previous.get("human") and previous.get("commit") == commit and previous.get("files") == files and status == "NEEDS_REVIEW"
            and previous["human"].get("files") == read):
        entry["human"], entry["status"] = previous["human"], verdict
    report = {"command": "module vet", "name": module["name"], "path": str(root), "commit": commit, "status": entry["status"], "verdict": verdict,
              "skills": {skill: {"folder": folder_of(value) or ".", "license": module["license"]} for skill, value in sorted(paths.items())},
              "permissions": module["permissions"], "to_read": read, "skillspector": spector,
              "executables": executables, "not_installed": not_installed, "findings": findings, "tools": tools, "trial": entry["review"]["trial"], "applied": False,
              "registry": str(registry_path()),
              "summary": f"{module['name']} {module['version']} at {commit[:12]}: {entry['status']} ({sum(1 for item in findings if item['level'] == 'BLOCK')} BLOCK, "
                         f"{sum(1 for item in findings if item['level'] == 'WARNING')} WARNING, {len(read)} files a person has to read).",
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
        return [f"Read every file listed under to_read, then record who did: agf install module approve {name} --by NAME --apply (NAME is the reader). "
                "It needs an install grant for the checkout, which the user opens: sudo agf-grant add <checkout> install <time>"]
    if status == "WARNING":
        return [f"Read the warnings; to install anyway, pass --accept-warn {name} to agf install exact or update."]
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
        return f"{name} is not in this user's third-party registry; run agf install module vet <checkout> --apply first"
    problem = check(entry)
    if problem:
        return f"{name} is disabled: {problem}; vet it again"
    if entry["status"] not in ("PASS", "WARNING"):
        return f"{name} is {entry['status']}" + ("; a person has to review what can run (agf install module approve)" if entry["status"] == "NEEDS_REVIEW" else "")
    # The status string alone is not enough: anything that can run needs an approval for this commit.
    review = entry.get("review", {})
    executables = review.get("to_read") or review.get("executables") or []
    human = entry.get("human") or {}
    if executables and human.get("commit") != entry["commit"]:
        return f"{name} has files that can run but no approval recorded for commit {entry['commit'][:12]}"
    if entry["status"] == "WARNING" and not accept_warn:
        return f"{name} has warnings from its review; pass --accept-warn {name} after reading them"
    if commit and entry["commit"] != commit:
        return f"the registry vouches for {name} at {entry['commit'][:12]}, not at the installed {commit[:12]}; run agf install update"
    return None


def usable(name: str, accept_warn: bool = False) -> tuple[dict | None, str | None]:
    """The registry entry for an install, or the reason it is blocked."""
    problem = vouches(name, accept_warn=accept_warn)
    if problem:
        return None, problem
    return load_registry()["modules"][name], None


def _install_grant(path: Path) -> dict | None:
    return grants.active(path, "install", session=os.environ.get("AGF_SESSION"), directory=grants.GRANT_DIR, owner_uid=0)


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
    review = entry["review"]
    files = review.get("to_read") or [item["path"] for item in review["executables"]]
    report = {"command": "module approve", "name": name, "commit": entry["commit"], "files": files, "by": by, "applied": False,
              "status": entry["review"]["verdict"], "summary": f"{by} read {len(files)} files of {name} at {entry['commit'][:12]}.",
              "meaning": "This records that a person read these files at this commit. agf cannot check that they did."}
    grant = _install_grant(Path(entry["path"]))
    if apply and not grant:  # round 4: a model must not approve code for itself; agf-grant files are root-owned
        report.update(status="NO_GRANT", _exit_code=5,
                      meaning=grants.meaning(f"Approving needs an active install grant for {entry['path']}; the user opens it with "
                                             f"`sudo agf-grant add {entry['path']} install <time>`. Nothing was recorded."))
        return report
    if apply:
        grants.record_use(grant, tool="agf install module approve", command=f"agf install module approve {name}", session=os.environ.get("AGF_SESSION"))
        entry["human"] = {"by": by, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "commit": entry["commit"], "files": files,
                          "grant": grant.get("id")}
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

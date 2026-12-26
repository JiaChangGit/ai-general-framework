"""Module registry: what each installable unit contains and declares.

A module groups rules, guides, skills and the tools snapshot so a project
installs only what it uses. Declared permissions are self-reported and are
compared with a project policy before install or update; nothing here enforces
them at run time. No subprocesses or writes.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path, PurePosixPath
import re

from .common import AgfError, read_json


HOSTS = ("codex", "claude", "gemini", "opencode")
HOST_NAMES = {"antigravity": "gemini", "agy": "gemini", "claude-code": "claude", "codex-cli": "codex"}


def host_name(word: str) -> str:
    """The name AGF uses for an AI tool; each tool may also be called what its maker calls it."""
    return HOST_NAMES.get(word.lower(), word)
SCHEMA = 1
BASIC = "basic"
# What a module's own files may do. Skill text asks the AI to act; the host's
# permissions govern that, so a text-only skill declares nothing.
PERMISSIONS = {
    "project_files": "writes files inside the project when asked",
    "git_metadata": "writes .git/info/exclude or a Git hook",
    "network": "connects to the network when asked",
    "run_commands": "runs commands when asked",
    "read_secrets": "reads credentials or secret files",
}
MATURITY = ("Draft", "Tested", "Stable", "Verified")
# Project options that turn a module on, instead of naming it.
OPTIONS = ("--exclude-ai-traces", "--data-mode")
FIELDS = {"schema", "name", "version", "summary", "default", "option", "rules", "guides", "runtime", "skills",
          "requires", "conflicts", "hosts", "permissions", "maturity", "evidence", "license", "components", "scope", "pack"}
# A module is installed into projects ("project") or only describes the framework repo itself ("framework").
SCOPES = ("project", "framework")
# Every part a module ships, described the same way: why it exists, when it runs, what goes in and out,
# what it needs and may do, how it fails, how it is checked, and how to take it out.
COMPONENT_FIELDS = ("name", "kind", "paths", "purpose", "trigger", "io", "dependencies", "permissions", "failure", "validation", "removal")
COMPONENT_KINDS = ("rules", "reference", "skill", "cli", "script", "adapter", "hook", "config", "ci", "data", "test")
# Files that must belong to some component (checked by agf check framework and the tests).
COVERED = ("skills/*/SKILL.md", "docs/*.md", "docs/details/*.md", "docs/packs/*.md", "agf/*.py", "adapters/*.json", "templates/*", ".github/workflows/*", "scripts/*",
           "profiles/*", "modules/*/module.json")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
# A pack is a module with guides that only some projects need. "when" finishes the sentence "read these when you ...";
# "signs" are file or folder names that show a project is of this kind (agf install looks for them); a pack without signs
# is only added when the work needs it. "read" says for each guide of an installed pack when to open it: with one line for the whole
# pack, a model opened a guide about GDB and PDF tables to write one C file, paid for it, and did no better (measured 2026-12-25).
PACK_FIELDS = {"title", "title_en", "when", "signs", "read", "try"}


def _relative(value, where: str, field: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        raise AgfError(f"{where}: {field} must be a relative path with forward slashes: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise AgfError(f"{where}: {field} must stay inside the framework source: {value!r}")
    return value


def _names(value, where: str, field: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) and NAME.fullmatch(item) for item in value):
        raise AgfError(f"{where}: {field} must be a list of lowercase names")
    if len(set(value)) != len(value):
        raise AgfError(f"{where}: {field} has duplicates")
    return list(value)


def _file(source: Path, relative: str, where: str, field: str, directory: bool = False) -> None:
    current = source
    for part in PurePosixPath(relative).parts:
        current = current / part
        if current.is_symlink():
            raise AgfError(f"{where}: {field} must not use symlinks: {relative}")
    if not (current.is_dir() if directory else current.is_file()):
        raise AgfError(f"{where}: {field} is missing from the framework source: {relative}")


def _description(skill_file: Path) -> str | None:
    try:
        text = skill_file.read_text(encoding="utf-8-sig")
    except OSError:
        return None
    found = re.search(r"^description:[ \t]*(?:[>|][-+]?[ \t]*\n((?:[ \t]+\S.*\n)+)|(\S.*)$)", text, re.M)  # agf check package makes sure of one line for the skills of AGF
    value = " ".join((found[1] or found[2]).split()) if found else ""
    try:
        return json.loads(value) if value.startswith('"') else value.strip("'").replace("''", "'") or None
    except ValueError:
        return value


def _validate(source: Path, path: Path, version: str | None, require_files: bool, folder_name: bool = True) -> dict:
    """folder_name=False is for a third-party checkout, whose folder can be called anything."""
    where = path.relative_to(source).as_posix()
    value = read_json(path)
    if not isinstance(value, dict) or value.get("schema") != SCHEMA:
        raise AgfError(f"{where}: requires \"schema\": {SCHEMA}")
    unknown = sorted(set(value) - FIELDS)
    if unknown:
        raise AgfError(f"{where}: unknown fields {unknown}; allowed: {sorted(FIELDS)}")
    name = value.get("name")
    if not isinstance(name, str) or not NAME.fullmatch(name) or (folder_name and name != path.parent.name):
        raise AgfError(f"{where}: name must be the folder name in lowercase letters, digits and hyphens")
    module = {
        "name": name,
        "version": value.get("version", version),
        "summary": value.get("summary"),
        "default": value.get("default", False),
        "option": value.get("option"),
        "rules": value.get("rules"),
        "guides": value.get("guides", []),
        "runtime": value.get("runtime", []),
        "skills": _names(value.get("skills", []), where, "skills"),
        "requires": _names(value.get("requires", []), where, "requires"),
        "conflicts": _names(value.get("conflicts", []), where, "conflicts"),
        "hosts": value.get("hosts", list(HOSTS)),
        "permissions": value.get("permissions", []),
        "maturity": value.get("maturity", "Draft"),
        "evidence": value.get("evidence", []),
        "license": value.get("license"),
        "components": value.get("components", []),
        "scope": value.get("scope", "project"),
        "path": where,
        "pack": value.get("pack"),
    }
    if module["pack"] is not None:
        _pack(module, where)
    if module["version"] is not None and (not isinstance(module["version"], str) or not module["version"]):
        raise AgfError(f"{where}: version must be a non-empty string")
    if not isinstance(module["default"], bool):
        raise AgfError(f"{where}: default must be true or false")
    if module["option"] is not None and module["option"] not in OPTIONS:
        raise AgfError(f"{where}: option must be one of {list(OPTIONS)}")
    if not isinstance(module["hosts"], list) or not module["hosts"] or any(host not in HOSTS for host in module["hosts"]):
        raise AgfError(f"{where}: hosts must be a non-empty subset of {list(HOSTS)}")
    if not isinstance(module["permissions"], list) or any(item not in PERMISSIONS for item in module["permissions"]):
        raise AgfError(f"{where}: permissions must come from {sorted(PERMISSIONS)}")
    if module["scope"] not in SCOPES:
        raise AgfError(f"{where}: scope must be one of {list(SCOPES)}")
    if module["scope"] == "framework" and (module["default"] or module["option"] or module["skills"]):
        raise AgfError(f"{where}: a framework-scope module is never installed, so it has no default, option or skills")
    _components(source, module["components"], where, require_files)
    if module["license"] is not None and (not isinstance(module["license"], str) or not module["license"].strip()):
        raise AgfError(f"{where}: license must be a non-empty string such as an SPDX identifier")
    if module["maturity"] not in MATURITY:
        raise AgfError(f"{where}: maturity must be one of {list(MATURITY)}")
    if module["rules"] is not None:
        _relative(module["rules"], where, "rules")
    for field in ("guides", "runtime", "evidence"):
        if not isinstance(module[field], list):
            raise AgfError(f"{where}: {field} must be a list")
    for guide in module["guides"]:
        _relative(guide, where, "guides")
    for directory in module["runtime"]:
        if not isinstance(directory, str) or not NAME.fullmatch(directory):
            raise AgfError(f"{where}: runtime entries are top-level folder names: {directory!r}")
    for item in module["evidence"]:
        if not (isinstance(item, str) and item.startswith("https://")):
            _relative(item, where, "evidence")
    if require_files:
        if module["rules"]:
            _file(source, module["rules"], where, "rules")
        for guide in module["guides"]:
            _file(source, guide, where, "guides")
        for directory in module["runtime"]:
            _file(source, directory, where, "runtime", directory=True)
        for skill in module["skills"]:
            _file(source, f"skills/{skill}/SKILL.md", where, "skills")
    if module["summary"] is None and len(module["skills"]) == 1:
        module["summary"] = _description(source / "skills" / module["skills"][0] / "SKILL.md")
    if require_files and (not isinstance(module["summary"], str) or not module["summary"].strip()):
        raise AgfError(f"{where}: summary is required unless the module holds exactly one skill")
    return module


def title(module: dict) -> str:
    """The name of a pack for a person."""
    from .commands import say
    return say(module["pack"]["title"], module["pack"]["title_en"])


def _pack(module: dict, where: str) -> None:
    pack = module["pack"]
    if not isinstance(pack, dict) or set(pack) - PACK_FIELDS or not all(isinstance(pack.get(key), str) and pack[key].strip() and len(pack[key].splitlines()) == 1
                                                                        for key in ("title", "when")):
        raise AgfError(f"{where}: pack needs one-line texts title and when, and may have title_en, signs, read and try; allowed: {sorted(PACK_FIELDS)}")
    pack.setdefault("title_en", module.get("name") or pack["title"])
    trial = pack.setdefault("try", {})  # one thing to ask an AI right after installing, and what it does differently now
    if not isinstance(trial, dict) or trial and (set(trial) != {"zh", "en"} or not all(isinstance(pair, list) and len(pair) == 2 and all(isinstance(text, str) and text.strip() for text in pair)
                                                                                      for pair in trial.values())):
        raise AgfError(f"{where}: pack try needs zh and en, each [what to ask, what one sees]")
    read = pack.setdefault("read", {})
    if not isinstance(read, dict) or read and set(read) != set(module["guides"]) or not all(isinstance(text, str) and text.strip() and len(text.splitlines()) == 1 for text in read.values()):
        raise AgfError(f"{where}: pack read needs one line for each of its guides")
    signs = pack.setdefault("signs", [])
    if not isinstance(signs, list) or not all(isinstance(item, str) and item.strip("/") for item in signs):
        raise AgfError(f"{where}: pack signs must be a list of file names or, with a slash at the end, folder names")
    if module["default"] or module["scope"] == "framework" or not module["guides"]:
        raise AgfError(f"{where}: a pack is an optional project module with at least one guide")


def _components(source: Path, components, where: str, require_files: bool) -> None:
    if not isinstance(components, list):
        raise AgfError(f"{where}: components must be a list")
    for item in components:
        if not isinstance(item, dict) or set(item) != set(COMPONENT_FIELDS):
            missing = sorted(set(COMPONENT_FIELDS) - set(item)) if isinstance(item, dict) else list(COMPONENT_FIELDS)
            extra = sorted(set(item) - set(COMPONENT_FIELDS)) if isinstance(item, dict) else []
            raise AgfError(f"{where}: each component needs exactly {list(COMPONENT_FIELDS)}; missing {missing}, unknown {extra}")
        label = f"{where}: component {item.get('name')!r}"
        for key in ("name", "purpose", "trigger", "io", "failure", "validation", "removal"):
            if not isinstance(item[key], str) or not item[key].strip():
                raise AgfError(f"{label}: {key} must be a non-empty sentence")
        if item["kind"] not in COMPONENT_KINDS:
            raise AgfError(f"{label}: kind must be one of {list(COMPONENT_KINDS)}")
        if not isinstance(item["dependencies"], list) or not all(isinstance(d, str) and d for d in item["dependencies"]):
            raise AgfError(f"{label}: dependencies must be a list of names")
        if not isinstance(item["permissions"], list) or any(p not in PERMISSIONS for p in item["permissions"]):
            raise AgfError(f"{label}: permissions must come from {sorted(PERMISSIONS)}")
        if not isinstance(item["paths"], list) or not item["paths"]:
            raise AgfError(f"{label}: paths must list at least one file or folder")
        for path in item["paths"]:
            _relative(path, label, "paths")


def uncovered(source: str | Path, registry: dict) -> list[str]:
    """Files that should be described by a component and are not."""
    source = Path(source)
    covered = [PurePosixPath(path) for module in registry.values() for item in module["components"] for path in item["paths"]]
    missing = []
    for pattern in COVERED:
        for file in sorted(source.glob(pattern)):
            if not file.is_file() or file.name.startswith(".") or file.suffix == ".pyc":
                continue
            relative = PurePosixPath(file.relative_to(source).as_posix())
            if not any(relative == path or path in relative.parents for path in covered):
                missing.append(relative.as_posix())
    return missing


def load(source: str | Path, require_files: bool = True) -> dict[str, dict]:
    """Read every modules/<name>/module.json. require_files=False reads a tools
    snapshot, which has the module definitions but not the skills and guides."""
    source = Path(source).resolve()
    directory = source / "modules"
    if not directory.is_dir():
        raise AgfError(f"Framework source has no modules/ directory: {source}. It predates ai-general-framework 0.3.0; "
                       "pass --source with a checkout of 0.3.0 or later.")
    version_file = source / "VERSION"
    version = (version_file.read_text(encoding="utf-8").strip() or None) if version_file.is_file() else None
    registry = {}
    for path in sorted(directory.glob("*/module.json")):
        module = _validate(source, path, version, require_files)
        registry[module["name"]] = module
    seen: dict[str, str] = {}
    for module in registry.values():
        for item in module["components"]:
            if item["name"] in seen:
                raise AgfError(f"{module['path']}: component {item['name']} is already in module {seen[item['name']]}")
            seen[item["name"]] = module["name"]
    owners: dict[str, str] = {}
    for module in registry.values():
        for field in ("requires", "conflicts"):
            missing = [name for name in module[field] if name not in registry]
            if missing:
                raise AgfError(f"{module['path']}: {field} names unknown modules {missing}")
        for skill in module["skills"]:
            if skill in owners:
                raise AgfError(f"{module['path']}: skill {skill} is already in module {owners[skill]}")
            owners[skill] = module["name"]
    if BASIC not in registry or not registry[BASIC]["default"] or [m for m in registry if registry[m]["default"]] != [BASIC]:
        raise AgfError(f"{directory}: exactly one default module is required, and it is {BASIC}")
    options = [module["option"] for module in registry.values() if module["option"]]
    if len(options) != len(set(options)):
        raise AgfError(f"{directory}: each project option turns on at most one module")
    return registry


def missing_evidence(source: str | Path, registry: dict) -> list[str]:
    """Evidence is for maintainers (agf check package); a partial checkout can still install."""
    source = Path(source)
    return [f"{module['path']}: evidence is missing from the framework source: {item}" for module in registry.values()
            for item in module["evidence"] if not item.startswith("https://") and not (source / item).is_file()]


def missing_component_paths(source: str | Path, registry: dict) -> list[str]:
    """Component paths that do not exist; for agf check package, so a partial checkout can still install."""
    source = Path(source)
    return [f"{module['path']}: component {item['name']} names {path}, which is missing" for module in registry.values()
            for item in module["components"] for path in item["paths"] if not (source / path).exists()]


def skill_owners(registry: dict) -> dict[str, str]:
    return {skill: module["name"] for module in registry.values() for skill in module["skills"]}


def packs(registry: dict) -> dict[str, dict]:
    return {name: module for name, module in registry.items() if module.get("pack")}


def by_option(registry: dict, option: str) -> str | None:
    return next((module["name"] for module in registry.values() if module["option"] == option), None)


def resident_bytes(source: str | Path, module: dict) -> int | None:
    """Text a host loads every session: the rules template, and each skill's description."""
    source = Path(source)
    total = 0
    if module["rules"]:
        rules = source / module["rules"]
        if not rules.is_file():
            return None
        total += rules.stat().st_size
    for skill in module["skills"]:
        description = _description(source / "skills" / skill / "SKILL.md")
        if description is None:
            return None
        total += len(description.encode("utf-8"))
    return total


def selection_errors(registry: dict, names: list[str]) -> list[str]:
    chosen = set(names)
    errors = [f"unknown module {name}" for name in names if name not in registry]
    for name in sorted(chosen & set(registry)):
        module = registry[name]
        errors += [f"{name} requires {other}" for other in module["requires"] if other not in chosen]
        errors += [f"{name} conflicts with {other}" for other in module["conflicts"] if other in chosen]
    return errors


def validate_policy(value, where: str) -> dict:
    if not isinstance(value, dict) or value.get("version") != 1:
        raise AgfError(f"{where}: a policy is an object with \"version\": 1")
    unknown = sorted(set(value) - {"version", "deny", "note"})
    if unknown:
        raise AgfError(f"{where}: unknown policy fields {unknown}; allowed: deny, note")
    deny = value.get("deny", [])
    if not isinstance(deny, list) or any(item not in PERMISSIONS for item in deny):
        raise AgfError(f"{where}: deny lists permissions from {sorted(PERMISSIONS)}")
    return {"version": 1, "deny": list(deny), "note": value.get("note")}


def policy_violations(registry: dict, names: list[str], policy: dict | None) -> list[dict]:
    if not policy:
        return []
    denied = set(policy["deny"])
    return [{"module": name, "permission": permission} for name in sorted(names) if name in registry
            for permission in registry[name]["permissions"] if permission in denied]


def _public(source: Path, module: dict) -> dict:
    value = {key: module[key] for key in ("name", "version", "summary", "scope", "default", "option", "skills", "guides", "requires",
                                          "conflicts", "hosts", "permissions", "maturity", "evidence", "components", "pack")}
    value["resident_bytes"] = resident_bytes(source, module)
    return value


def _view(value: dict) -> list[str]:
    """For a person: what each module is for, and which of its skills a project can choose."""
    rows = []
    for module in value["modules"]:
        note = ("always installed" if module["name"] == "basic" else "not for projects" if module.get("scope") == "framework" else
                f"pack: {module['pack']['title']}" if module.get("pack") else "")
        rows.append(f"{module['name']}{f'  ({note})' if note else ''}")
        if module.get("skills") and module["skills"] != [module["name"]]:
            rows.append(f"    skills: {', '.join(module['skills'])}")
        rows.append(f"    {module['summary']}")
    return [*rows, "", "A pack goes into a project with: install --add NAME", "A skill goes into a project with: agf install exact --skill NAME"]


def list_modules(source: str | None = None) -> dict:
    root = Path(source).resolve() if source else Path(__file__).resolve().parents[1]
    registry = load(root, require_files=False)
    return {"command": "module list", "source": str(root),
            "modules": [_public(root, module) for module in registry.values()],
            "summary": f"{len(registry)} modules",
            "meaning": "Declared permissions are self-reported and only compared with a project policy at install and update; "
                       "resident_bytes is the source text a host loads every session (rules template, skill descriptions)."}


def show_module(source: str | None, name: str) -> dict:
    root = Path(source).resolve() if source else Path(__file__).resolve().parents[1]
    registry = load(root, require_files=False)
    if name not in registry:
        raise AgfError(f"Unknown module {name}; known: {', '.join(registry)}")
    return {"command": "module show", "source": str(root), "module": _public(root, registry[name]),
            "permission_meanings": {item: PERMISSIONS[item] for item in registry[name]["permissions"]}}


def register(subparsers) -> None:
    group = subparsers.add_parser("module", help="List the installable modules and what each declares")
    children = group.add_subparsers(dest="module_action", required=True)
    item = children.add_parser("list")
    item.add_argument("--source", help="Framework checkout; defaults to this package")
    item.set_defaults(func=lambda args: list_modules(args.source), terminal_view=_view)
    item = children.add_parser("show")
    item.add_argument("name")
    item.add_argument("--source", help="Framework checkout; defaults to this package")
    item.set_defaults(func=lambda args: show_module(args.source, args.name))
    from . import thirdparty
    item = children.add_parser("vet", help="Review a third-party module checkout: pin, scan, trial; --apply records it")
    item.add_argument("path")
    item.add_argument("--skill", action="append", help="Without module.json: review and record only these skills (repeatable)")
    item.add_argument("--name", help="Without module.json: the module name to record (default: the plugin manifest's name or the folder name)")
    item.add_argument("--apply", action="store_true")
    item.add_argument("--pull", action="store_true", help="Fetch missing pinned scanner images (network)")
    item.set_defaults(func=lambda args: thirdparty.vet(args.path, args.apply, args.pull, skills=args.skill, name=args.name))
    item = children.add_parser("approve", help="Record that a person read a third-party module's files that can run")
    item.add_argument("name")
    item.add_argument("--by", required=True)
    item.add_argument("--apply", action="store_true")
    item.set_defaults(func=lambda args: thirdparty.approve(args.name, args.by, args.apply))
    item = children.add_parser("verify", help="Hash third-party modules again; --apply disables the ones that changed")
    item.add_argument("name", nargs="?")
    item.add_argument("--apply", action="store_true")
    item.set_defaults(func=lambda args: thirdparty.verify(args.name, args.apply))

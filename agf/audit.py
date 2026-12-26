"""Static package checks. Behavioral evals are deliberately separate."""

from __future__ import annotations

import ast
import json
from pathlib import Path
import re

from . import commands, doccheck, ecosystem, modules, profiles
from .common import AgfError


def _description(value):
    """Validate this package's deliberately small one-line YAML subset."""
    if value.startswith('"'):
        try:
            parsed = json.loads(value)
        except ValueError:
            return False
        return isinstance(parsed, str) and bool(parsed.strip())
    if value.startswith("'"):
        return bool(re.fullmatch(r"'(?:[^']|'')+'", value))
    return bool(value.strip()) and not (re.search(r":\s|\s#", value) or value[0] in "[{}]*&!|>#?" or value.lower() in {"true", "false", "null", "~"})


THIRD_PARTY_FIELDS = ("name", "url", "license", "use", "tier", "checked", "status", "covers")
THIRD_PARTY_USES = {"reference", "container", "tool", "ci", "vendored"}


def third_party_errors(directory):
    """docs/third-party.json must list, with license and tier, every third party the repository runs:
    the scanners and runtime image in adapters/scanners.json, the programs in adapters/tools.json, what
    templates/site asks npm for, and the GitHub Actions in workflows
    (docs/details/security-process.md, Phase 6)."""
    path = directory / "docs/third-party.json"
    errors, covered, items = [], set(), []
    if path.is_file():
        try:
            items = json.loads(path.read_text(encoding="utf-8"))["items"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return [f"{path}: cannot read the third-party list ({exc})"]
    for index, item in enumerate(items):
        where = f"{path}: item {index} ({item.get('name', '?') if isinstance(item, dict) else '?'})"
        if not isinstance(item, dict):
            errors.append(f"{where}: not an object")
            continue
        errors += [f"{where}: missing {key}" for key in THIRD_PARTY_FIELDS if key not in item]
        license_ = item.get("license")
        if not isinstance(license_, dict) or not license_.get("spdx") or not license_.get("basis"):
            errors.append(f"{where}: license needs spdx and basis")
        if item.get("use") not in THIRD_PARTY_USES or item.get("tier") not in (1, 2, 3):
            errors.append(f"{where}: use must be one of {sorted(THIRD_PARTY_USES)} and tier 1, 2 or 3")
        if item.get("status") == "in use" and isinstance(item.get("covers"), list):
            covered.update(item["covers"])
    needed = set()
    if (directory / "adapters/scanners.json").is_file():
        try:
            scanners = json.loads((directory / "adapters/scanners.json").read_text(encoding="utf-8"))
            needed |= {f"scanner:{name}" for name in scanners.get("scanners", {})}
            if scanners.get("runtime", {}).get("image"):
                needed.add(f"runtime:{scanners['runtime']['image']}")
        except (OSError, ValueError) as exc:
            errors.append(f"adapters/scanners.json: {exc}")
    for name, key, kind in (("adapters/tools.json", "tools", "tool"), ("templates/site/package.json", "devDependencies", "npm")):
        if (directory / name).is_file():
            try:
                needed |= {f"{kind}:{item}" for item in json.loads((directory / name).read_text(encoding="utf-8"))[key]}
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errors.append(f"{name}: {exc!r}")
    for workflow in sorted((directory / ".github/workflows").glob("*.y*ml")):
        needed |= {f"action:{name}" for name in re.findall(r"uses:\s*['\"]?([\w.-]+/[\w.-]+)(?:/[^@'\"\s]*)?@", workflow.read_text(encoding="utf-8"))}
    errors += [f"{path}: nothing in use covers {name}; add it with its license and tier" for name in sorted(needed - covered)]
    return errors


def audit(root):
    directory = Path(root).resolve()
    errors = []
    warnings = []
    names = set()
    skills = []
    for path in sorted((directory / "skills").glob("*/SKILL.md")):
        text = path.read_text(encoding="utf-8-sig")
        if not text.startswith("---\n") or "\n---\n" not in text[4:]:
            errors.append(f"{path}: missing frontmatter")
            continue
        header, body = text[4:].split("\n---\n", 1)
        name = re.search(r"^name:\s*([a-z0-9-]+)\s*$", header, re.M)
        description = re.search(r"^description:\s*(\S.*)$", header, re.M)
        if not name or not description or not _description(description.group(1)):
            errors.append(f"{path}: name and one-line description required")
            continue
        value = name.group(1)
        if value != path.parent.name or value in names:
            errors.append(f"{path}: duplicate name or name/folder mismatch")
        names.add(value)
        skills.append({"name": value, "entry_characters": len(body), "description_characters": len(description.group(1))})
        if len(body) > 10000:
            warnings.append(f"{value}: consider moving conditional detail to references")
        for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", text):
            target = target.strip("<>")
            if target.startswith(("http:", "https:", "#", "mailto:")):
                continue
            local = target.split("#", 1)[0]
            if local and not (path.parent / local).is_file():
                errors.append(f"{path}: missing linked file {local}")
    if not skills:
        errors.append("No valid skills found.")
    if (directory / "modules").is_dir():
        try:
            registry = modules.load(directory)
            errors.extend(modules.missing_evidence(directory, registry))
            errors.extend(modules.missing_component_paths(directory, registry))
            errors.extend(f"{path}: no module component describes this file; add it to a module's components" for path in modules.uncovered(directory, registry))
            owners = modules.skill_owners(registry)
            for skill in sorted(names - owners.keys()):
                errors.append(f"skills/{skill}: no module installs this skill; add modules/{skill}/module.json with \"skills\": [\"{skill}\"]")
        except AgfError as exc:
            errors.append(f"modules: {exc}")
    else:
        warnings.append("No modules/ directory: agf install exact cannot install these skills (it needs 0.3.0 module definitions).")
    owner = directory / "profiles" / "owner.json"
    if owner.is_file():
        try:
            profiles.load_owner(owner)
        except AgfError as exc:
            errors.append(str(exc))
    python_files = 0
    json_files = 0
    for folder in ("agf", "scripts", "tests"):
        for path in (directory / folder).rglob("*.py"):
            python_files += 1
            try:
                ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
            except (SyntaxError, UnicodeError) as exc:
                errors.append(str(exc))
    for folder in ("templates", "adapters", "evals"):
        for path in (directory / folder).rglob("*.json"):
            json_files += 1
            try:
                json.loads(path.read_text(encoding="utf-8-sig"))
            except (ValueError, UnicodeError) as exc:
                errors.append(f"{path}: {exc}")
    markdown = [directory / name for name in ("README.md", "README.en.md", "AGENTS.md", "HANDOFF.md", "CHANGELOG.md")]
    for folder in ("skills", "docs", "examples", "evals", "templates"):
        markdown.extend((directory / folder).rglob("*.md"))
    for path in markdown:
        if not path.is_file() or path.name == "SKILL.md":
            continue
        for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", path.read_text(encoding="utf-8-sig")):
            target = target.strip("<>")
            if target.startswith(("https:", "http:", "#", "mailto:")):
                continue
            local = target.split("#", 1)[0]
            if local and not (path.parent / local).is_file():
                errors.append(f"{path}: missing linked file {local}")
    errors.extend(doccheck.check(directory))
    if (directory / "agf" / "commands.py").is_file() and (directory / "docs/cli.md").is_file():
        errors.extend(commands.stale(directory))
    errors.extend(third_party_errors(directory))
    catalog = ecosystem.check(directory)
    errors.extend(catalog["errors"])
    warnings.extend(catalog["warnings"])
    return {"status": "PASS" if not errors else "FAIL", "skills": skills,
            "python_files": python_files, "json_files": json_files, "errors": errors, "warnings": warnings,
            "meaning": "Static structure, supported frontmatter fields, local links and Python/JSON syntax only. Does not measure routing, reasoning, prose or learning.",
            "_exit_code": 1 if errors else 0}


def register(subparsers):
    parser = subparsers.add_parser("audit", help="Check package structure, syntax and skill links")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    parser.set_defaults(func=lambda args: audit(args.root))

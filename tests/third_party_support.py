"""A third-party module checkout for tests, and scanner stand-ins that do not need Docker."""

import json
import os
from pathlib import Path
import subprocess

from agf import gate


def git(root, *args):
    subprocess.run(["git", "-C", str(root), "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false", *args],
                   check=True, capture_output=True)


def make_checkout(root, name="tp-demo", skill="tp-skill", permissions=(), script=None, license_file=True, outside=None, **fields):
    """script lands in the skill folder, which install copies; outside lands in scripts/, which install never copies."""
    root = Path(root)
    (root / "skills" / skill).mkdir(parents=True)
    (root / "skills" / skill / "SKILL.md").write_text(f"---\nname: {skill}\ndescription: Do the {skill} task when asked.\nlicense: MIT\n---\nSteps.\n",
                                                      encoding="utf-8")
    (root / "skills" / skill / "reference.md").write_text("More detail.\n", encoding="utf-8")
    value = {"schema": 1, "name": name, "version": "1.0.0", "summary": f"{name} fixture", "license": "MIT", "skills": [skill],
             "permissions": list(permissions), **fields}
    (root / "module.json").write_text(json.dumps(value), encoding="utf-8")
    if license_file:
        (root / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    if script:
        (root / "skills" / skill / "scripts").mkdir()
        (root / "skills" / skill / "scripts" / "helper.py").write_text(script, encoding="utf-8")
    for relative, text in (outside or {}).items():
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        (root / relative).write_text(text, encoding="utf-8")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "fixture")
    return root


def scanners_ran(tool, target, history=False, pull=False, source=gate.SOURCE):
    return {"tool": tool, "version": "fixture", "digest": "fixture", "status": "ran", "findings": [], "unparsed": []}


def scanners_missing(tool, target, history=False, pull=False, source=gate.SOURCE):
    return {"tool": tool, "version": "fixture", "digest": "fixture", "status": "unavailable", "reason": "docker is not on PATH", "findings": [], "unparsed": []}


def trial_clean(root, candidates, source=gate.SOURCE, pull=False):
    return {"status": "ran", "image": "fixture", "digest": "fixture", "ran": candidates, "not_run": [], "findings": []}


def skillspector_skipped(copy, paths):
    return {"status": "skipped", "reason": "fixture: no image", "findings": []}


GRANT = {"id": "fixture-grant", "project": "fixture", "action": "install"}


class Registry:
    """Point AGF_REGISTRY at a temporary file for the duration of a test."""

    def __init__(self, path):
        self.path = Path(path)

    def __enter__(self):
        self.before = os.environ.get("AGF_REGISTRY")
        os.environ["AGF_REGISTRY"] = str(self.path)
        return self.path

    def __exit__(self, *args):
        if self.before is None:
            os.environ.pop("AGF_REGISTRY", None)
        else:
            os.environ["AGF_REGISTRY"] = self.before

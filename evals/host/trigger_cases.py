#!/usr/bin/env python3
"""Write `claude plugin eval` cases for the trigger scenarios in evals/scenarios.json.

    python evals/host/trigger_cases.py [--ids ID[,ID...]] [--out evals/host/cases]
    claude plugin eval . --eval-dir evals/host/cases --ablation none --scaffold --trust-plugin --no-publish \
        --model MODEL --runs 2 --max-cost-usd 3 --json RESULT.json --output-dir RESULT_DIR

This replaced evals/host/trigger.py on 2026-12-18. On the same six scenarios with the same rules both gave the
expected result 12 times out of 12; plugin eval cost 0.81 USD and trigger.py 1.20 USD.

Each case is one scenario that carries its materials. Its scaffold script does three things. It runs
`agf project install` with every skill, so the session gets the CLAUDE.md, AGENTS.md and .agf/managed rules of an
installed project. It then removes the installed skill copies, because the plugin (this checkout's
.claude-plugin/plugin.json) supplies the skills. Last, it copies the materials. The prompt is the startup text
from evals/paired/tasks.json followed by the request.

The graders read the event stream:
- the expected skill was called at least once;
- skills in negative_for were never called;
- with neither, no skill was called at least once.

A call the host refuses, such as a skill only the user may call, is still a Skill call in the event stream, so
plugin eval probably counts it (not tested); trigger.py counted refused calls apart. Reading SKILL.md with Read
does not count.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = Path("evals/host/cases")
CASE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")  # one folder name: an absolute or ../ id would escape --out


def _inside(name: str) -> bool:
    """A material name is a relative path with no `..`, on POSIX and Windows alike."""
    return all(not path.is_absolute() and not path.anchor and ".." not in path.parts
               for path in (PurePosixPath(name), PureWindowsPath(name)))


def _grader(skill: str | None, never: bool) -> str:
    match = f"input_match: '\"skill\"\\s*:\\s*\"(?:[\\w-]+:)?{skill}\"'\n" if skill else ""
    limits = "min: 0\nmax: 0" if never else "min: 1"
    what = skill or "a skill"
    return f"---\ntype: tool_used\ntool: Skill\n{match}{limits}\n---\n\n{what} was {'not ' if never else ''}used.\n"


def _scaffold(depth: int, skills: list[str]) -> str:
    up = "/".join([".."] * depth)
    picks = " ".join(f"--skill {skill}" for skill in skills)
    return "\n".join([
        "#!/usr/bin/env bash",
        "# Written by evals/host/trigger_cases.py: the rules of an installed project, then this scenario's materials.",
        "set -euo pipefail",
        'case_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"',
        f'framework="$(cd "$case_dir/{up}" && pwd)"',
        f'python3 -B "$framework/scripts/agf.py" project install --target . --host claude {picks} --apply > /dev/null',
        "rm -rf .claude/skills .agents/skills  # the plugin supplies the skills",
        'cp -R "$case_dir/materials/." .',
        "",
    ])


def write(root: Path, out: Path, ids: list[str] | None) -> list[str]:
    scenarios = json.loads((root / "evals/scenarios.json").read_text(encoding="utf-8"))["scenarios"]
    startup = json.loads((root / "evals/paired/tasks.json").read_text(encoding="utf-8"))["startup"]
    skills = sorted(path.parent.name for path in (root / "skills").glob("*/SKILL.md"))
    chosen = [item for item in scenarios if item.get("materials") and (ids is None or item["id"] in ids)]
    missing = sorted(set(ids or []) - {item["id"] for item in chosen})
    if missing:
        raise SystemExit(f"no scenario with materials for: {', '.join(missing)}")
    target = out if out.is_absolute() else root / out
    if root.resolve() not in target.resolve().parents:
        raise SystemExit("--out must be a folder inside the checkout: claude plugin eval reads cases only inside the plugin")
    for item in chosen:
        if not CASE_ID.fullmatch(item["id"]):
            raise SystemExit(f"scenario id {item['id']!r} must be one folder name (letters, digits, '.', '_', '-')")
        for name in item["materials"]:
            if not _inside(name):
                raise SystemExit(f"{item['id']}: material {name!r} must stay inside the run directory")
    if target.exists():
        shutil.rmtree(target)
    for item in chosen:
        case = target / item["id"]
        (case / "graders").mkdir(parents=True)
        for name, text in item["materials"].items():
            path = case / "materials" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
        depth = len(case.resolve().relative_to(root.resolve()).parts)
        (case / "fixture.sh").write_text(_scaffold(depth, skills), encoding="utf-8", newline="\n")
        (case / "fixture.sh").chmod(0o755)
        (case / "case.yaml").write_text(f'schema_version: "1.1"\nname: {item["id"]}\ncontext:\n  scaffold_script: fixture.sh\n',
                                        encoding="utf-8", newline="\n")
        (case / "prompt.md").write_text("---\nmax_turns: 12\nallowed_tools: [Read, Glob, Grep, Skill]\n---\n\n"
                                        f"{startup}\n\n{item['request']}\n", encoding="utf-8", newline="\n")
        expected, negative = item.get("expected_skill_if_available"), item.get("negative_for") or []
        if expected:
            (case / "graders" / "skill-used.md").write_text(_grader(expected, False), encoding="utf-8", newline="\n")
        for skill in negative:
            (case / "graders" / f"not-{skill}.md").write_text(_grader(skill, True), encoding="utf-8", newline="\n")
        if not expected and not negative:
            (case / "graders" / "no-skill.md").write_text(_grader(None, True), encoding="utf-8", newline="\n")
    return [item["id"] for item in chosen]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ids", action="append", help="scenario ids, comma-separated or repeated (default: every one with materials)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="folder inside the checkout; replaced on every run")
    args = parser.parse_args()
    ids = [part for value in args.ids for part in value.split(",") if part] if args.ids else None
    written = write(ROOT, args.out, ids)
    print(json.dumps({"cases": written, "out": str(args.out)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

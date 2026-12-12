"""Module definitions for the fixture framework sources that tests build."""

import json
from pathlib import Path


GUIDES = ("workflow.md", "writing.md", "writing-short.md", "tools.md", "delivery.md", "practices.md")
RUNTIME = ("agf", "scripts", "templates", "adapters", "modules", "profiles")


def write_module(source, name, **fields):
    path = Path(source) / "modules" / name / "module.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": 1, "name": name, **fields}, indent=2) + "\n", encoding="utf-8")
    return path


def write_modules(source, skills, guides=GUIDES):
    """basic, no-ai-traces and one module per skill, shaped like the framework's own."""
    source = Path(source)
    for directory in RUNTIME:
        (source / directory).mkdir(parents=True, exist_ok=True)
    write_module(source, "basic", summary="fixture core", default=True, rules="templates/project-rules.md",
                 guides=[f"docs/{name}" for name in guides], runtime=list(RUNTIME),
                 permissions=["project_files", "network", "run_commands"], maturity="Stable")
    write_module(source, "no-ai-traces", summary="fixture no-trace", option="--exclude-ai-traces",
                 requires=["basic"], permissions=["git_metadata"], maturity="Tested")
    for skill in skills:
        write_module(source, skill, summary=f"fixture {skill}", skills=[skill], requires=["basic"])

"""The format of a SKILL.md, judged by the official checker of the Agent Skills specification (skills-ref, agentskills.io).

Its maintainers call it a demonstration, so it only judges and nothing is built on it. It runs in a Python of its own, because it
reads text that strangers wrote. AGF adds one thing: the checker ends the settings at the first `---`, wherever it stands, while the
hosts end them at a line `---`. A description with `---` in it could hide an `allowed-tools: Bash` that way (found 2026-12-26)."""

from __future__ import annotations

import json
import re
import subprocess
import sys

from . import outside
from .common import AgfError

# Claude Code's documented extensions (code.claude.com/docs/en/skills): the specification does not know them, and other hosts ignore them.
CLAUDE_CODE_FIELDS = ("when_to_use", "argument-hint", "arguments", "disable-model-invocation", "user-invocable", "disallowed-tools",
                      "model", "effort", "context", "agent", "background", "hooks", "paths", "shell")
HEAD = re.compile(r"---[ \t]*\n(.*?)^---[ \t]*$", re.S | re.M)
ASK = """
import json, pathlib, sys
folder = pathlib.Path(sys.argv[1])
sys.path[:0] = [str(folder), *map(str, sorted(folder.glob("*.whl")))]
from skills_ref.errors import SkillError
from skills_ref.parser import parse_frontmatter
from skills_ref.validator import ALLOWED_FIELDS, validate_metadata
answers = []
for text in json.load(sys.stdin):
    try:
        fields, _ = parse_frontmatter(text)
        answers.append({"fields": fields, "unknown": sorted(set(fields) - ALLOWED_FIELDS), "errors": validate_metadata({key: fields[key] for key in fields if key in ALLOWED_FIELDS})})
    except SkillError as error:
        answers.append({"fields": None, "unknown": [], "errors": [str(error)]})
json.dump(answers, sys.stdout)
"""
_known: dict[str, dict] = {}


def head(text: str) -> str | None:
    """The settings at the top of a SKILL.md, up to the line `---`, as the hosts read them."""
    found = HEAD.match(text)
    return found[1] if found else None


def read(texts: list[str]) -> list[dict]:
    """For each text {"fields", "unknown", "errors"} from the official checker; one process for all of them."""
    new = [text for text in dict.fromkeys(texts) if text not in _known]
    if new:
        try:
            done = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", ASK, str(outside.folder("skills-ref"))], input=json.dumps(new).encode(),
                                  capture_output=True, timeout=120, env=outside.environment())
            answers = json.loads(done.stdout)
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            raise AgfError(f"The official skill checker did not answer: {exc}") from exc
        _known.update(zip(new, answers, strict=True))
    return [_known[text] for text in texts]


def check(text: str, folder: str) -> list[dict]:
    """What is wrong with a SKILL.md that will lie in `folder`."""
    where, answer, settings = f"{folder}/SKILL.md", read([text])[0], head(text)
    found = [("BLOCK", problem) for problem in answer["errors"]]
    if settings is None:
        found.append(("BLOCK", "SKILL.md must start with a line --- and close its settings with another"))
    elif "---" in settings:
        found.append(("BLOCK", "there is a --- inside the settings, before the line that closes them: programs disagree on where they end, so one of them can miss what follows"))
    for key in answer["fields"] or {}:  # YAML can also write "ho\x6fks" or `? hooks`; then nobody who reads the text finds it (review 2026-12-26)
        if settings is not None and not re.search(rf"^{re.escape(str(key))}[ \t]*:", settings, re.M):
            found.append(("BLOCK", f"the setting {str(key)[:40]!r} is written in an unusual way; every setting starts its own line, as in `name: value`"))
    name = (answer["fields"] or {}).get("name")
    if isinstance(name, str) and name != folder:
        found.append(("BLOCK", f"name {name} must match the folder name {folder}"))
    for key in answer["unknown"]:
        found.append(("INFO", f"{key} is a Claude Code extension: other hosts ignore it, and claude.ai uploads and the Skills API reject it") if key in CLAUDE_CODE_FIELDS
                     else ("WARNING", f"{key} is not an Agent Skills field; put tool-specific data under metadata"))
    return [{"level": level, "path": where, "message": message} for level, message in found]

"""Check that the framework's own documentation names things that exist (S18).

A narrow, deterministic version of a "doc gardening" pass: every `agf` subcommand and
option written in inline code or a code block must exist in the CLI, and every path in
inline code that starts with one of the framework's top-level folders must exist. It
cannot tell whether a described behaviour is right; it only catches names that went stale.
"""

from __future__ import annotations

from pathlib import Path
import re

from . import cli, commands

FOLDERS = ("docs/", "templates/", "skills/", "evals/", "agf/", "scripts/", "adapters/", "examples/", "tests/")
CODE = re.compile(r"```[^\n]*\n(.*?)```|`([^`\n]+)`", re.S)
COMMAND = re.compile(r"(?:scripts/agf\.(?:py|sh|ps1)|(?<![\w./-])agf)[\"']?[ \t]+([a-z][a-z-]*(?:[ \t]*[^\s`|;&]+)*)")
OPTION = re.compile(r"(?<![\w-])(--[a-z][a-z0-9-]*)")
# Named in the docs as paths of a user's project. These folders exist in projects and in the framework,
# so each such path is listed here; everything else must exist.
PROJECT_PATHS = {"docs/HANDOFF.md", "skills/microkernel-engineering", "docs/bugs.md"}
CONTINUED = re.compile(r"\\\r?\n[ \t]*")
SKIP_PATH = re.compile(r"[<>*{}…$\s]|\.\.\.")
# Dated records describe the state when they were written; since Phase 6 they live in studies/records/,
# which is not checked, so docs/ holds only guides that must stay in step with the code.


def _options() -> dict[str, set[str]]:
    """The options of every command, by its new name."""
    root = cli.parser()
    return {row[0]: {option for action in commands.leaf(root, row, "en")._actions for option in action.option_strings} for row in commands.TABLE}


def _documents(root: Path) -> list[Path]:
    files = [root / "README.md", root / "README.en.md", root / "AGENTS.md"]
    files += sorted((root / "docs").glob("*.md")) + sorted((root / "docs/en").glob("*.md"))
    files += [file for folder in ("docs/details", "docs/en/details", "docs/packs", "docs/cli", "docs/en/cli") for file in sorted((root / folder).glob("*.md"))]
    for folder in ("skills", "templates"):
        files += sorted((root / folder).rglob("*.md"))
    return [path for path in files if path.is_file()]


def _check_command(text: str, options: dict[str, set[str]]) -> str | None:
    typed = text.split()
    words = [re.match(r"[a-z-]*", word).group() if re.match(r"[a-z-]+[／、，。)）]", word) else word for word in typed]
    if tuple(words[:2]) in commands.SHARED:
        return None
    row, rest, old = commands.resolve(words)
    if row is None:
        if words[0] in commands.GROUPS and not (words[1:] and re.fullmatch(r"[a-z][a-z-]+", words[1])):
            return None  # the group itself, or the group with a placeholder
        return f"agf has no command `{' '.join(words[:2])}`"
    if old and " ".join(row[1].split()) != row[0]:
        return f"`agf {row[1]}` is the name from before 2026-12-25; write `agf {row[0]}`"
    known = options[row[0]] | {"--json"}
    given = f" {' '.join(rest)}".split(" -- ", 1)[0]
    wrong = [option for option in OPTION.findall(given) if option not in known]
    return f"`agf {row[0]}` has no option {', '.join(wrong)}" if wrong else None


def check(root) -> list[str]:
    directory = Path(root).resolve()
    if not (directory / "agf" / "cli.py").is_file():
        return []
    options = _options()
    problems = []
    for path in _documents(directory):
        text = path.read_text(encoding="utf-8-sig")
        relative = path.relative_to(directory).as_posix()
        for match in CODE.finditer(text):
            code = match.group(1) or match.group(2) or ""  # an empty block has neither
            line = text.count("\n", 0, match.start()) + 1
            for command in COMMAND.finditer(CONTINUED.sub(" ", code)):
                problem = _check_command(command.group(1), options)
                if problem:
                    problems.append(f"{relative}:{line}: {problem}")
            if match.group(2):
                candidate = code.strip().split("#", 1)[0].rstrip(":,.;")
                if candidate.startswith(FOLDERS) and not SKIP_PATH.search(candidate) and not (directory / candidate).exists():
                    if candidate.rstrip("/") in PROJECT_PATHS:
                        continue
                    problems.append(f"{relative}:{line}: path `{candidate}` does not exist "
                                    "(if it is a path of the user's project, add it to PROJECT_PATHS in agf/doccheck.py)")
    return problems

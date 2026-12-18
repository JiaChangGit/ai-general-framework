"""Check SKILL.md frontmatter against the Agent Skills specification (agentskills.io).

Spec fields: name, description, license, allowed-tools, metadata, compatibility.
The reference validator rejects any other field; Claude Code accepts its own
extensions and ignores unknown ones, while claude.ai uploads and the Skills API
reject them. So a known host extension is INFO, an unknown field is WARNING, and a
broken required field is BLOCK. Only a small YAML subset is read: one-line
scalars and a one-level metadata mapping. Standard library only.
"""

from __future__ import annotations

import json
from pathlib import Path
import re


SPEC_FIELDS = ("name", "description", "license", "allowed-tools", "metadata", "compatibility")
# Claude Code's documented extensions (Phase 0 research, code.claude.com/docs/en/skills).
CLAUDE_CODE_FIELDS = ("when_to_use", "argument-hint", "arguments", "disable-model-invocation", "user-invocable", "disallowed-tools",
                      "model", "effort", "context", "agent", "background", "hooks", "paths", "shell")
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
LINE_LIMIT = 500


def _scalar(value: str) -> str:
    value = value.strip()
    if value.startswith('"'):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, str):
                return parsed
        except ValueError:
            pass
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value


BLOCK_SCALAR = re.compile(r"[>|](?:[-+]?[1-9]?|[1-9][-+])")


def _block(lines: list[str], folded: bool) -> str:
    """The value of a YAML block scalar (> or |) from its indented lines."""
    indent = min((len(line) - len(line.lstrip()) for line in lines if line.strip()), default=0)
    lines = [line[indent:] for line in lines]
    if not folded:
        return "\n".join(lines).strip()
    paragraphs, current = [], []
    for line in lines:
        if line.strip():
            current.append(line.strip())
        elif current:
            paragraphs.append(" ".join(current))
            current = []
    if current:
        paragraphs.append(" ".join(current))
    return "\n".join(paragraphs)


def parse(text: str) -> tuple[dict | None, str]:
    """Frontmatter fields, or None when the file has no frontmatter in the supported subset.

    The subset: top-level key: value lines, one level of mapping (metadata) with string
    values, folded (>) and literal (|) block scalars, and plain or quoted values that
    continue on indented lines.
    """
    if not text.startswith("---\n") or "\n---\n" not in text[4:]:
        return None, "SKILL.md must start with a --- frontmatter block that ends with ---"
    lines = text[4:].split("\n---\n", 1)[0].split("\n")
    fields: dict = {}
    raw: dict = {}  # the source text of each top-level value, so a continued quoted value is unquoted once
    current, nested_indent = None, None
    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0] in " \t":
            if current is None:
                return None, f"indented line outside a mapping: {line.strip()[:60]}"
            if isinstance(fields[current], str):
                raw[current] = f"{raw[current]} {line.strip()}".strip()  # a plain or quoted value continued on the next line
                fields[current] = _scalar(raw[current])
                continue
            indent = len(line) - len(line.lstrip())
            if nested_indent is not None and indent > nested_indent:
                return None, f"{current} may only hold string values; nested mappings are not supported: {line.strip()[:60]}"
            match = re.fullmatch(r"\s+([^\s#][^:]*?):(?:\s+(.*)|\s*)", line)
            if not match and fields[current] == {}:
                raw[current] = line.strip()
                fields[current] = _scalar(line)  # a plain value that starts on the line after its key
                continue
            if not match:
                return None, f"unsupported line in {current}: {line.strip()[:60]}"
            nested_indent = indent if nested_indent is None else nested_indent
            fields[current][match.group(1)] = _scalar(match.group(2) or "")
            continue
        match = re.fullmatch(r"([A-Za-z0-9_-]+):\s*(.*)", line)
        if not match:
            return None, f"unsupported frontmatter line: {line[:60]}"
        key, value = match.groups()
        if key in fields:
            return None, f"duplicate field {key}"
        current, nested_indent = key, None
        header = re.sub(r"\s+#.*$", "", value.strip())  # `> # note` is still a block header
        if BLOCK_SCALAR.fullmatch(header):
            block = []
            while index < len(lines) and (not lines[index].strip() or lines[index][0] in " \t"):
                block.append(lines[index])
                index += 1
            fields[key] = _block(block, header.startswith(">"))
        else:
            raw[key] = value.strip()
            fields[key] = _scalar(value) if value.strip() else {}
    return fields, ""


def check(path: str | Path, folder: str | None = None) -> list[dict]:
    """folder: the folder name the skill gets once installed, when it differs from where it sits now (a third-party
    SKILL.md at the top of its checkout is installed as .agents/skills/<name>/)."""
    path = Path(path)
    folder = folder or path.parent.name
    where = f"{folder}/SKILL.md"

    def finding(level: str, message: str) -> dict:
        return {"level": level, "path": where, "message": message}

    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        return [finding("BLOCK", f"cannot read: {exc}")]
    fields, problem = parse(text)
    if fields is None:
        return [finding("BLOCK", problem)]
    found = []
    name = fields.get("name")
    if not isinstance(name, str) or not name:
        found.append(finding("BLOCK", "name is required"))
    elif len(name) > 64 or not NAME.fullmatch(name):
        found.append(finding("BLOCK", "name must be 1-64 lowercase letters, digits and single hyphens, not starting or ending with a hyphen"))
    elif name != folder:
        found.append(finding("BLOCK", f"name {name} must match the folder name {folder}"))
    description = fields.get("description")
    if not isinstance(description, str) or not description.strip():
        found.append(finding("BLOCK", "description is required and must say what the skill does and when to use it"))
    elif len(description) > 1024:
        found.append(finding("BLOCK", f"description is {len(description)} characters; the limit is 1024"))
    compatibility = fields.get("compatibility")
    if compatibility is not None and (not isinstance(compatibility, str) or not 1 <= len(compatibility) <= 500):
        found.append(finding("BLOCK", "compatibility must be 1-500 characters"))
    for key in ("license", "allowed-tools"):
        if key in fields and not isinstance(fields[key], str):
            found.append(finding("BLOCK", f"{key} must be a single-line string"))
    if "metadata" in fields and not isinstance(fields["metadata"], dict):
        found.append(finding("BLOCK", "metadata must be a mapping of string keys to string values"))
    for key in fields:
        if key in SPEC_FIELDS:
            continue
        if key in CLAUDE_CODE_FIELDS:
            found.append(finding("INFO", f"{key} is a Claude Code extension: other hosts ignore it, and claude.ai uploads and the Skills API reject it"))
        else:
            found.append(finding("WARNING", f"{key} is not an Agent Skills field; put tool-specific data under metadata"))
    lines = text.count("\n") + 1
    if lines > LINE_LIMIT:
        found.append(finding("WARNING", f"SKILL.md has {lines} lines; the spec suggests under {LINE_LIMIT} and moving detail to references"))
    return found

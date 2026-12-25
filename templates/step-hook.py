#!/usr/bin/env python3
"""One hook for Claude Code, Codex, Antigravity and OpenCode: a new conversation gets the page of `agf start step`, and a turn that
changed files is not over before that step is recorded. In the first turn, tools that change files wait for the user's nod.

    python3 -B step-hook.py claude|codex|antigravity|opencode

Connect it to SessionStart, Stop and, for a shell and the tools that change files, PreToolUse; `agf install` writes the
settings files where the project has none; OpenCode calls it from opencode-step-plugin.js. In the first turn a shell may only look: told in words alone to stop after three
lines, Codex wrote the file with Python in its shell. It reads the event on stdin and prints that host's own answer (Claude Code 2.1.347, Codex 0.177.4, Antigravity 1.6.4; read in their
documents on 2026-12-25). At the end it also asks when the last message says that something is fixed and `agf check bug` has not proved it;
Antigravity gives no last message, so there only the recorded step is checked. It asks once for each turn, so a model that cannot run the command is not held for ever, and
whatever goes wrong here never stops the conversation. {"hooks": "off"} in .agf/steps.json silences it.
"""

import json
import os
from pathlib import Path
import sys

FRAMEWORK = Path(__file__).resolve().parents[1]


def answer(host: str, event: dict) -> dict | None:
    from agf import steps
    name = event.get("hook_event_name") or event.get("hookEventName")
    folders = event.get("workspacePaths") if isinstance(event.get("workspacePaths"), list) else []
    start = os.environ.get("CLAUDE_PROJECT_DIR") if host == "claude" else None
    root = steps.find_root(start or (folders[0] if folders else None) or event.get("cwd") or os.getcwd())
    if root is None:
        return None
    session = str(event.get("session_id") or event.get("conversationId") or "")
    command = f'"{sys.executable}" -B "{FRAMEWORK / "scripts" / "agf.py"}"'
    if name == "SessionStart":
        text = steps.opening(root, session, str(event.get("source") or "startup"), host, command)
        if not text:
            return None
        if host == "antigravity":
            return {"injectSteps": [{"systemMessage": {"systemMessage": text}}]}
        return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
    if name == "PreToolUse":
        call = event.get("toolCall") if isinstance(event.get("toolCall"), dict) else {}
        given = event.get("tool_input") or call.get("args") or {}
        tool = event.get("tool_name") or call.get("name")
        line = str(given.get("command") or given.get("CommandLine") or "") if tool in ("Bash", "PowerShell", "run_command") and isinstance(given, dict) else None
        text = steps.too_early(root, session, line, tool == "PowerShell" or os.name == "nt" and host != "claude")
        if not text:
            return None
        if host == "antigravity":
            return {"decision": "deny", "reason": text}
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": text}}
    if name == "TextComplete":  # OpenCode: a text is complete, and nobody knows yet whether the turn is
        text = steps.missing(root, session, command, str(event.get("last_assistant_message") or ""), over=False)
        return {"decision": "block", "reason": text} if text else None
    if name == "Stop":
        steps.spoken(root, session)
        if event.get("stop_hook_active") or event.get("continuationActive"):
            return None  # it was asked once in this turn
        if host == "antigravity" and (event.get("fullyIdle") is False or event.get("terminationReason") not in (None, "", "NO_TOOL_CALL")):
            return None  # still running, stopped by the user, or broken off
        text = steps.missing(root, session, command, str(event.get("last_assistant_message") or ""))
        return {"decision": "continue" if host == "antigravity" else "block", "reason": text} if text else None
    return None


def main() -> int:
    for stream, errors in ((sys.stdin, "surrogateescape"), (sys.stdout, "backslashreplace"), (sys.stderr, "backslashreplace")):
        try:
            stream.reconfigure(encoding="utf-8", errors=errors)
        except (AttributeError, ValueError):
            pass
    sys.path.insert(0, str(FRAMEWORK))
    try:
        host = sys.argv[1] if len(sys.argv) > 1 else "claude"
        event = json.load(sys.stdin)
        result = answer(host, event) if isinstance(event, dict) else None
    except Exception as error:  # a helper must not break a conversation
        print(f"agf step hook: {type(error).__name__}: {error}", file=sys.stderr)
        result = None
    if result:
        print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

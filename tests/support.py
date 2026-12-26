"""Module definitions for the fixture framework sources that tests build, and what an agent's sandbox cannot run."""

import json
import os
from pathlib import Path
import socket
import unittest


def _sockets() -> bool:
    try:
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).close()
    except PermissionError:
        return False
    return True


# The command sandboxes of Codex CLI and Antigravity's agy map only the user's own account, so files of root look like
# nobody's and no grant is trusted; Codex's also refuses sockets. There a skip means "not verified": whoever runs outside
# the sandbox runs the whole suite before a merge (2026-12-13).
needs_owners = unittest.skipIf(os.name == "posix" and os.stat("/").st_uid != 0, "a sandbox hides who owns the files; run this outside it")
needs_sockets = unittest.skipUnless(_sockets(), "a sandbox refuses sockets; run this outside it")

GUIDES = ("workflow.md", "writing.md", "tools.md", "delivery.md", "practices.md")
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


def isolate_user_settings(case):
    """Point the user settings folder at an empty temporary folder for one test (2026-12-15).

    Installs append the rules from the user's own profile; without this, a developer's real profile
    changes install results, and a malformed one fails every install test.

    The home folder and the backups are temporary too: on 2026-12-26 a test that answers yes at a pretended terminal reached the
    new question about the guard, and wrote it into the developer's real settings of Claude Code and OpenCode. The language is fixed, so
    that a test does not depend on the computer it runs on."""
    import os
    import tempfile
    from unittest import mock
    from agf import backup
    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    home = Path(folder.name).resolve() / "home"
    home.mkdir()
    for patcher in (mock.patch.dict(os.environ, {"AGF_LANG": "zh", "XDG_CONFIG_HOME": folder.name, "APPDATA": folder.name, "HOME": str(home), "USERPROFILE": str(home)}),
                    mock.patch.object(backup, "BACKUPS", home / "backups")):
        patcher.start()
        case.addCleanup(patcher.stop)
    return home

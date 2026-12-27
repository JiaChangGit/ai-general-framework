"""The list in docs/details/network.md stays true: a new command, program start or network library that nobody classified fails here."""
import ast
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from agf import cli, commands, gate

ROOT = Path(__file__).resolve().parents[1]
CODE = [*sorted((ROOT / "agf").glob("*.py")), *sorted((ROOT / "scripts").glob("*.py")), *sorted((ROOT / "templates").rglob("*.py"))]
STARTERS = {"run", "Popen", "call", "check_call", "check_output", "system", "popen", "startfile", "posix_spawn", "posix_spawnp"}
LIBRARIES = {"socket", "ssl", "http", "http.client", "urllib", "urllib.request", "ftplib", "smtplib", "imaplib", "poplib", "xmlrpc", "xmlrpc.client", "webbrowser",
             "asyncio", "requests", "httpx", "aiohttp", "websocket", "websockets"}
LOCAL = "local"
DOCUMENT = (ROOT / "docs/details/network.md").read_text(encoding="utf-8")
# The first column of the table: every command that contacts another computer.
LISTED = {name.removeprefix("agf ") for line in DOCUMENT.splitlines() if line.startswith("| `") for name in re.findall(r"`([^`]+)`", line.split("|")[1])}
OFFLINE = {"install", "start", "read", "make", "limits", "check tools", "check framework", "check package", "check traces", "safe delete", "safe backups", "safe restore",
           "safe prune"}  # and what is below them, apart from the commands in the table
# file:function -> the command in the table that explains it, or LOCAL: the program it starts contacts nobody.
KNOWN = {
    "agf/alerts.py:": "check alerts", "agf/alerts.py:project": "check alerts", "agf/ask.py:": "ask", "agf/ask.py:visibility": "ask", "agf/ask.py:call_claude": "ask", "agf/ask.py:call_codex": "ask", "agf/ask.py:_git": LOCAL,
    "agf/review.py:_run": "ask review", "agf/review.py:_raw": LOCAL,
    "agf/gate.py:available": "safe scan", "agf/gate.py:run_scanner": "safe scan", "agf/gate.py:trial": LOCAL,
    "agf/fresh.py:_docker": "limits fresh", "agf/film.py:_runner": LOCAL, "agf/web.py:": "make page site", "agf/web.py:_lychee": "make page site", "agf/pages.py:_run": "make page", "agf/pages.py:_node": LOCAL, "agf/outside.py:": "make page", "agf/recall.py:_make_code": "read callers", "agf/recall.py:Place.__init__": LOCAL, "agf/repair.py:_tried": LOCAL, "agf/recall.py:_git": LOCAL, "agf/recall.py:_top": LOCAL, "agf/recall.py:Place.state": LOCAL, "agf/skillspec.py:read": LOCAL,
    "agf/backup.py:_git": "safe push", "agf/backup.py:safe_remote": "safe push", "agf/backup.py:_still_named": LOCAL,
    "agf/steps.py:_git": LOCAL, "agf/execution.py:run_command": "check run", "agf/execution.py:_terminate": LOCAL, "agf/limits.py:run": "limits run", "agf/limits.py:_ask": LOCAL,
    "agf/ecosystem.py:_gh": "python -m agf.ecosystem refresh, candidate", "agf/ecosystem.py:_scorecard": "python -m agf.ecosystem refresh, candidate",
    "agf/citations.py:_readings.read": LOCAL, "agf/citations.py:_facts": LOCAL, "agf/sources.py:_open_pdf.run": LOCAL, "agf/integrations.py:hook": LOCAL, "agf/integrations.py:interpreter": LOCAL,
    "agf/leave.py:_precious.ask": LOCAL, "agf/leave.py:_in_git": LOCAL,
    "agf/connect.py:_refuses": LOCAL,  # the hook that was just written; the push it is asked about is text and never runs
    "agf/natural.py:page": LOCAL, "agf/thirdparty.py:_git": LOCAL, "agf/thirdparty.py:skillspector": LOCAL, "agf/traces.py:_git": LOCAL,
    "agf/trial_harness.py:run_python": LOCAL, "agf/trial_harness.py:run_shell": LOCAL,
    "scripts/run_tests.py:git": LOCAL, "scripts/run_tests.py:one": LOCAL, "scripts/run_tests.py:main.run": LOCAL,
    "templates/steps/record.py:record": LOCAL,
    "templates/claude-guard-hook.py:judge_apart": LOCAL,  # itself, for a long command
}
NETWORK_WORDS = {"push", "pull", "fetch", "clone", "ls-remote", "submodule"}
# Words of git and docker that reach another computer, by file. review.py fetches from a folder on this computer, run_tests.py clones one;
# gate.py and fresh.py download an image only with --pull; the others name the words without running them.
WORDS = {"agf/gate.py": {"pull"}, "agf/backup.py": {"push", "ls-remote", "clone"}, "agf/review.py": {"fetch"}, "scripts/run_tests.py": {"clone"}, "agf/fresh.py": {"clone", "pull"},
             "agf/grants.py": {"push"}, "agf/overview.py": {"push", "pull"}}

NO_NETWORK = r"""
import sys, contextlib, io
seen = []
def stop(text):
    seen.append(text)  # a command may turn the error into an ordinary answer
    raise PermissionError(text)
def watch(event, details):
    if event in ("socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.sendto", "urllib.Request", "http.client.connect"):
        stop(f"NETWORK {event} {details[-1]!r}")
    if event == "subprocess.Popen":
        words = [str(word) for word in details[1]] if isinstance(details[1], (list, tuple)) else str(details[1]).split()
        name = words[0].replace("\\", "/").split("/")[-1].lower()
        if name in ("gh", "curl", "wget", "npx", "pip", "ssh", "codex", "claude") or name.startswith("git") and set(words) & {"push", "pull", "fetch", "ls-remote"} or "pull" in words[1:2]:
            stop(f"NETWORK starts {' '.join(words[:6])}")
sys.addaudithook(watch)
from agf import cli
for words in json_commands:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(words)
    print(code, *words[:3])
print(*seen, sep="\n", file=sys.stderr)
"""


def found(paths=CODE, root=ROOT) -> dict[str, set[str]]:
    """file:function -> what it starts or loads there."""
    places: dict[str, set[str]] = {}

    def walk(node, name: str, inside: tuple[str, ...]) -> None:
        for child in ast.iter_child_nodes(node):
            here = (*inside, child.name) if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else inside
            what = None
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute) and isinstance(child.func.value, ast.Name):
                owner, attribute = child.func.value.id, child.func.attr
                if owner in ("subprocess", "os") and (attribute in STARTERS or owner == "os" and attribute.startswith(("exec", "spawn"))):
                    what = f"{owner}.{attribute}"
            elif isinstance(child, ast.Import):
                what = next((alias.name for alias in child.names if alias.name in LIBRARIES), None)
            elif isinstance(child, ast.ImportFrom):
                loaded = [f"{child.module}.{alias.name}" for alias in child.names] + [child.module] if child.module else []
                what = next((name for name in loaded if name in LIBRARIES and name != "urllib"), None)  # urllib.parse contacts nobody
                if child.module in ("subprocess", "os") and {alias.name for alias in child.names} & STARTERS:
                    what = f"a renamed {child.module} call"
            if what:
                places.setdefault(f"{name}:{'.'.join(inside)}", set()).add(what)
            walk(child, name, here)

    for path in paths:
        walk(ast.parse(path.read_text(encoding="utf-8")), path.relative_to(root).as_posix(), ())
    return places


class ListTest(unittest.TestCase):
    def test_every_command_is_classified(self):
        names = {row[0] for row in commands.TABLE}
        self.assertLessEqual({name for name in LISTED if not name.startswith("python")}, names)
        self.assertEqual([name for name in names - LISTED if not any(f"{name} ".startswith(f"{known} ") for known in OFFLINE)], [])

    def test_every_start_and_library_is_classified(self):
        self.assertEqual(set(found()), set(KNOWN), "classify the new place in KNOWN; when it can contact another computer, describe it in docs/details/network.md")
        self.assertLessEqual(set(KNOWN.values()) - {LOCAL}, LISTED)

    def test_a_new_connection_would_be_seen(self):
        with tempfile.TemporaryDirectory() as folder:
            sample = Path(folder) / "new.py"
            sample.write_text("import subprocess\nfrom os import system\nfrom urllib import parse\ndef f():\n    from urllib import request\n    subprocess.run(['curl'])\n", encoding="utf-8")
            self.assertEqual(found([sample], Path(folder)), {"new.py:": {"a renamed os call"}, "new.py:f": {"urllib.request", "subprocess.run"}})

    def test_words_that_reach_another_computer(self):
        seen: dict[str, set[str]] = {}
        for path in CODE:
            name = path.relative_to(ROOT).as_posix()
            if name == "templates/claude-guard-hook.py":
                continue  # it reads such words in the commands of others and starts nothing
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                values = node.args if isinstance(node, ast.Call) else node.elts if isinstance(node, (ast.List, ast.Tuple)) else []
                words = {value.value for value in values if isinstance(value, ast.Constant) and isinstance(value.value, str)} & NETWORK_WORDS
                if words:
                    seen.setdefault(name, set()).update(words)
        self.assertEqual({name: words for name, words in seen.items() if not words <= WORDS.get(name, set())}, {})

    def test_containers_do_not_download_images_by_themselves(self):
        for path in [*CODE, *sorted((ROOT / "templates").rglob("*.sh"))]:
            for line in path.read_text(encoding="utf-8").splitlines():
                if re.search(r'"run", "(--rm|-d)"|docker run (--rm|-d)', line) and not line.lstrip().startswith("#"):
                    self.assertRegex(line, r'"--pull", "never"|--pull never', path.name)

    def test_scanners_send_no_statistics(self):
        trivy, semgrep = gate._argv("trivy", False), gate._argv("semgrep", False)
        for word in ("--disable-telemetry", "--skip-version-check", "--offline-scan"):
            self.assertIn(word, trivy)
        for word in ("--metrics=off", "--disable-version-check"):
            self.assertIn(word, semgrep)
        self.assertIn("--offline", gate._argv("zizmor", False))


class OfflineTest(unittest.TestCase):
    def test_common_commands_work_without_a_network(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder) / "project"
            other = Path(folder) / "other"
            project.mkdir()
            other.mkdir()
            subprocess.run(["git", "init", "-q", str(project)], check=True)
            (project / "note.md").write_text("# 標題\n\n一句話。\n", encoding="utf-8")
            commands = [["install", str(other)], ["check", "tools"], ["limits"], ["install", "module", "list"], ["start", "lesson", "list"], ["start", folder], ["install", "profile", "show", "--root", str(project)],
                        ["install", "plan", "--target", str(project), "--host", "claude"], ["install", "exact", "--target", str(project), "--host", "claude", "--apply"],
                        ["install", "status", "--target", str(project)], ["make", "natural", "text", str(project / "note.md")], ["check", "traces", "--target", str(project)]]
            program = "json_commands = " + json.dumps(commands) + NO_NETWORK
            done = subprocess.run([sys.executable, "-B", "-c", program], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr[-1500:])
            self.assertNotIn("NETWORK", done.stdout + done.stderr)
            self.assertEqual([line.split()[1] for line in done.stdout.splitlines()], [words[0] for words in commands], done.stdout)
            self.assertLess(max(int(line.split()[0]) for line in done.stdout.splitlines()), 2, done.stdout)


if __name__ == "__main__":
    unittest.main()

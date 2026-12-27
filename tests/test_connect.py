"""agf install guard, and the question about it in the installer: only in a temporary home folder."""

import argparse
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from agf import cli, connect, install, integrations
from tests.support import isolate_user_settings
from tests.test_guard_bypasses import Base

HOSTS = ["claude", "codex", "gemini", "opencode"]


class Terminal(io.StringIO):
    def isatty(self):
        return True


class Home(unittest.TestCase):
    def setUp(self):
        self.home = isolate_user_settings(self)
        state = patch.dict(os.environ, {"XDG_STATE_HOME": str(self.home / "state")})
        state.start()
        self.addCleanup(state.stop)
        os.environ.pop("AGF_GUARD_CONFIG", None)
        found = patch.object(connect, "hosts", return_value=list(HOSTS))
        self.found = found.start()
        self.addCleanup(found.stop)

    def file(self, host):
        return connect.place(host)

    def put(self, host, value):
        self.file(host).parent.mkdir(parents=True, exist_ok=True)
        self.file(host).write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")

    def guard(self, *words):
        out = io.StringIO()
        with patch("sys.stdout", out):
            code = cli.main(["install", "guard", *words])
        return {**json.loads(out.getvalue()), "code": code}

    def states(self):
        return {item["host"]: item["state"] for item in self.guard()["tools"]}


class ConnectTests(Home):
    def test_the_test_cannot_reach_the_real_settings(self):
        for host in HOSTS:
            self.assertIn(self.home, self.file(host).parents)

    def test_it_only_shows_until_apply(self):
        result = self.guard()
        self.assertEqual((result["status"], result["code"]), ("PLAN", 0))
        self.assertIn("install guard --apply", result["next_steps"][0])
        self.assertEqual([path for path in self.home.rglob("*") if path.is_file()], [])

    def test_every_tool_gets_a_guard_that_was_tried(self):
        result = self.guard("--apply")
        self.assertEqual((result["status"], result["code"]), ("CONNECTED", 0), result["summary"])
        self.assertTrue(all(item["tried"] for item in result["tools"]))
        self.assertEqual(self.states(), dict.fromkeys(HOSTS, "connected"))
        self.assertTrue(any("按 t" in step for step in result["next_steps"]))  # Codex skips a hook that nobody trusted
        before = {host: self.file(host).read_bytes() for host in HOSTS}
        self.assertEqual(self.guard("--apply")["summary"], "守衛都接上了，不用做什麼。")
        self.assertEqual({host: self.file(host).read_bytes() for host in HOSTS}, before)

    def test_what_the_person_has_stays_and_comes_back(self):
        mine = {"theme": "dark", "語言": "中文", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "a"}]}],
                                                          "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "mine"}]}]}}
        self.put("claude", mine)
        self.put("gemini", {"other": {"PreToolUse": []}})
        if os.name != "nt":
            self.file("claude").chmod(0o600)
        self.guard("--apply")
        now = json.loads(self.file("claude").read_text(encoding="utf-8"))
        self.assertEqual((now["theme"], now["hooks"]["Stop"], now["hooks"]["PreToolUse"][0]), ("dark", mine["hooks"]["Stop"], mine["hooks"]["PreToolUse"][0]))
        self.assertEqual(len(now["hooks"]["PreToolUse"]), 2)
        if os.name != "nt":
            self.assertEqual(self.file("claude").stat().st_mode & 0o777, 0o600)
        result = self.guard("--remove", "--apply")
        self.assertEqual(result["status"], "REMOVED")
        self.assertEqual(json.loads(self.file("claude").read_text(encoding="utf-8")), mine)
        self.assertEqual(json.loads(self.file("gemini").read_text(encoding="utf-8")), {"other": {"PreToolUse": []}})
        self.assertFalse(self.file("codex").exists())  # it held nothing but the guard
        self.assertFalse(self.file("opencode").exists())
        copies = [json.loads(path.read_text(encoding="utf-8")) for path in (self.home / "backups").rglob("settings.json")]
        self.assertIn(mine, copies)

    def test_a_hook_in_the_same_group_as_the_guard_stays(self):
        self.put("claude", {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 /gone/claude-guard-hook.py"}, {"type": "command", "command": "mine"}]}]}})
        self.guard("--host", "claude", "--remove", "--apply")
        self.assertEqual(json.loads(self.file("claude").read_text(encoding="utf-8")),
                         {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "mine"}]}]}})

    def test_settings_that_cannot_be_read_are_left_alone(self):
        for text in ("{ // a comment\n}", "[]", '{"hooks": '):
            self.put("claude", text)
            result = self.guard("--host", "claude", "--apply")
            self.assertEqual((result["status"], result["code"]), ("BLOCKED", 1), text)
            self.assertEqual(self.file("claude").read_text(encoding="utf-8"), text)

    def test_a_guard_that_cannot_start_is_not_called_connected(self):
        """What the plugin did on a computer without python3: named in the settings, never run."""
        for command, why in ((f'"{Path(sys.executable).as_posix()}" /gone/claude-guard-hook.py', "找不到 /gone/claude-guard-hook.py"),
                             (f'no-such-python "{(integrations.SOURCE / "templates/claude-guard-hook.py").as_posix()}"', "這台電腦沒有 no-such-python")):
            self.put("claude", {"hooks": {"PreToolUse": [{"matcher": "", "hooks": [{"type": "command", "command": command}]}]}})
            item = self.guard("--host", "claude")["tools"][0]
            self.assertEqual((item["state"], item["why"]), ("broken", why))
        self.assertEqual(self.guard("--host", "claude", "--apply")["status"], "CONNECTED")
        self.assertEqual(len(json.loads(self.file("claude").read_text(encoding="utf-8"))["hooks"]["PreToolUse"]), 1)  # replaced, not added

    def test_on_windows_a_guard_that_does_not_see_powershell_is_not_enough(self):
        self.guard("--host", "claude", "--apply")
        value = json.loads(self.file("claude").read_text(encoding="utf-8"))
        value["hooks"]["PreToolUse"][0]["matcher"] = "Bash|Edit|Write"
        self.put("claude", value)
        self.assertEqual(connect.look("claude")["state"], "broken" if os.name == "nt" else "connected")
        self.assertTrue(connect._sees("Bash|PowerShell|Edit", "PowerShell") and connect._sees(".*", "PowerShell") and connect._sees("", "PowerShell"))
        self.assertFalse(connect._sees("Bash|Edit", "PowerShell") or connect._sees("(", "PowerShell"))

    def test_when_it_does_not_refuse_the_settings_go_back(self):
        self.put("claude", '{"theme":   "dark"}')
        with patch.object(connect, "_refuses", return_value=(False, "no answer")):
            result = self.guard("--host", "claude", "--host", "codex", "--apply")
        self.assertEqual((result["status"], result["code"]), ("FAILED", 1))
        self.assertEqual(self.file("claude").read_text(encoding="utf-8"), '{"theme":   "dark"}')
        self.assertFalse(self.file("codex").exists())

    def test_the_plugin_and_the_other_folder_of_opencode_count(self):
        self.put("claude", {"enabledPlugins": {"agf-guard@ai-general-framework": True}})
        self.assertEqual(self.states()["claude"], "connected")
        self.assertIn("/plugin uninstall agf-guard", str(self.guard("--host", "claude", "--remove", "--apply")["next_steps"]))
        self.put("claude", {"enabledPlugins": {"agf-guard@ai-general-framework": False}})
        self.assertEqual(self.states()["claude"], "missing")
        self.guard("--host", "opencode", "--apply")
        folder = self.file("opencode").parent
        folder.rename(folder.with_name("plugins"))
        self.assertEqual(self.states()["opencode"], "connected")

    @unittest.skipIf(os.name == "nt", "links need a right on Windows")
    def test_a_linked_settings_file_stays_a_link(self):
        real = self.home / "dotfiles.json"
        real.write_text("{}", encoding="utf-8")
        self.file("claude").parent.mkdir(parents=True)
        self.file("claude").symlink_to(real)
        self.guard("--host", "claude", "--apply")
        self.assertTrue(self.file("claude").is_symlink())
        self.assertIn("claude-guard-hook", real.read_text(encoding="utf-8"))

    def test_the_folders_to_protect_come_along(self):
        config = self.home / "my guard.json"
        config.write_text("{}", encoding="utf-8")
        self.assertEqual(self.guard("--host", "codex", "--guard-config", str(config), "--apply")["status"], "CONNECTED")
        self.assertIn("my guard.json", self.file("codex").read_text(encoding="utf-8"))

    def test_connecting_again_keeps_the_folders_to_protect(self):
        config = self.home / "my guard.json"
        config.write_text('{"protected_paths": ["/x"]}', encoding="utf-8")
        self.guard("--guard-config", str(config), "--apply")
        for host in HOSTS:
            text = self.file(host).read_text(encoding="utf-8")
            self.assertIn("my guard.json", text, host)
            self.put(host, text.replace((integrations.SOURCE / "templates").as_posix(), "/gone"))  # the framework was moved
        self.assertEqual(self.states(), dict.fromkeys(HOSTS, "broken"))
        self.assertEqual(self.guard("--apply")["status"], "CONNECTED")
        for host in HOSTS:
            self.assertIn("my guard.json", self.file(host).read_text(encoding="utf-8"), host)

    def test_settings_of_another_shape_are_left_alone_and_the_others_go_on(self):
        for text in ('{"hooks": [1]}', '{"hooks": {"PreToolUse": {"mine": 1}}}', '{"hooks": "x"}'):
            self.put("codex", text)
            result = self.guard("--host", "claude", "--host", "codex", "--apply")
            self.assertEqual({item["host"]: item["state"] for item in result["tools"]}, {"claude": "connected", "codex": "unreadable"}, text)
            self.assertEqual(self.file("codex").read_text(encoding="utf-8"), text)

    def test_what_goes_wrong_with_one_tool_does_not_stop_the_others(self):
        real = connect._save

        def full(path, text):
            if ".codex" in path.parts:
                raise OSError("disk full")
            return real(path, text)
        with patch.object(connect, "_save", full):
            result = self.guard("--host", "codex", "--host", "claude", "--apply")
        self.assertEqual((result["status"], result["code"]), ("FAILED", 1))
        self.assertIn("disk full", result["summary"])
        self.assertEqual({item["host"]: item["state"] for item in result["tools"]}, {"claude": "connected", "codex": "failed"})

    def test_a_computer_without_an_ai_tool(self):
        self.found.return_value = []
        self.assertEqual(self.guard("--apply")["status"], "NO_TOOL")


class InterpreterTests(unittest.TestCase):
    def test_a_python_that_does_not_run_is_not_named(self):
        """On a new Windows `python` is a shortcut to the Microsoft Store; on a new Debian there is no python3."""
        own = Path(sys.executable).as_posix()
        with patch("shutil.which", return_value=None):
            self.assertEqual(integrations.interpreter(), own)
        with patch("shutil.which", return_value="/x/python3"), patch("subprocess.run", return_value=argparse.Namespace(returncode=9009)):
            self.assertEqual(integrations.interpreter(), own)
        with patch("shutil.which", return_value="/x/python3"), patch("subprocess.run", return_value=argparse.Namespace(returncode=0)):
            self.assertEqual(integrations.interpreter(), "python" if os.name == "nt" else "python3")


class QuestionTests(Home):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.found.return_value = ["claude"]
        tools = patch.object(install, "_hosts", return_value=["claude"])
        tools.start()
        self.addCleanup(tools.stop)
        self.projects = iter(Path(folder.name).resolve() / name for name in "abcdef")

    def project(self):
        root = next(self.projects)
        root.mkdir()
        (root / "boot.S").write_text("", encoding="utf-8")
        return root

    def at_terminal(self, *answers, words=()):
        given, asked = iter(("", *answers)), []  # the first question is loose or strict: Enter

        def answer(question):
            asked.append(question)
            return next(given)
        with patch("sys.stdin.isatty", return_value=True, create=True), patch("builtins.input", answer), patch("sys.stdout", Terminal()) as out:
            cli.main(["install", str(self.project()), *words])
        return out.getvalue(), asked[1:]

    def test_enter_connects_it_and_the_file_is_named_before(self):
        text, asked = self.at_terminal("", "")
        self.assertIn("要接上守衛嗎？", asked[1])
        self.assertLess(text.index(str(self.file("claude"))), text.index("守衛接上了"))
        self.assertEqual(connect.look("claude")["state"], "connected")
        text, asked = self.at_terminal("")
        self.assertEqual(len(asked), 1)  # nothing left to ask

    def test_no_is_remembered_on_this_computer(self):
        text, asked = self.at_terminal("", "n")
        self.assertIn("以後也不再問", text)
        self.assertFalse(self.file("claude").exists())
        text, asked = self.at_terminal("")
        self.assertEqual(len(asked), 1)
        self.assertIn("install guard --apply", text)

    def test_a_closed_terminal_is_no_answer(self):
        def answer(question, given=iter(["", ""])):
            try:
                return next(given)
            except StopIteration:
                raise EOFError from None
        with patch("sys.stdin.isatty", return_value=True, create=True), patch("builtins.input", answer), patch("sys.stdout", Terminal()):
            cli.main(["install", str(self.project())])
        self.assertEqual((connect.said_no(), self.file("claude").exists()), (False, False))

    def test_a_project_that_is_already_there_can_get_it_too(self):
        root = self.project()
        for words, exists in ((["--yes"], False), (["--yes"], False), (["--yes", "--guard"], True)):
            with patch("sys.stdout", io.StringIO()) as out:
                cli.main(["install", str(root), *words])
            self.assertEqual(self.file("claude").exists(), exists)
        self.assertTrue(json.loads(out.getvalue())["guard"]["connected"])

    def test_without_a_person_the_question_goes_back(self):
        """An AI that installs with --yes has an answer for the project, not for the settings of the person."""
        out = io.StringIO()
        with patch("sys.stdout", out):
            cli.main(["install", str(self.project()), "--yes"])
        result = json.loads(out.getvalue())
        self.assertEqual((result["status"], result["guard"]["connected"]), ("INSTALLED", False))
        self.assertTrue(any("問使用者" in step for step in result["next_steps"]))
        self.assertFalse(self.file("claude").exists())
        text, asked = self.at_terminal(words=("--yes",))
        self.assertEqual((asked, self.file("claude").exists()), ([], False))

    def test_it_can_be_said_on_the_command_line(self):
        text, asked = self.at_terminal("", words=("--no-guard",))
        self.assertEqual((len(asked), self.file("claude").exists(), connect.said_no()), (1, False, False))
        text, asked = self.at_terminal("", words=("--guard",))
        self.assertEqual((len(asked), connect.look("claude")["state"]), (1, "connected"))

    def test_removing_the_framework_from_a_project_says_that_the_guard_stays(self):
        self.guard("--host", "claude", "--apply")
        root, out = self.project(), io.StringIO()
        with patch("sys.stdout", out):
            cli.main(["install", str(root), "--yes"])
        with patch("sys.stdout", io.StringIO()) as out:
            cli.main(["install", "uninstall", "--target", str(root), "--apply"])
        self.assertIn("install guard --remove --apply", json.loads(out.getvalue())["next_steps"][0])


class GuardedTests(Base):
    """The guard and the command that switches it."""

    def test_an_ai_does_not_take_the_guard_out(self):
        self.refused(["agf install guard --remove --apply", "python3 -B /x/agf.py install guard --host claude --remove", "sh /x/agf.sh install guard --rem --apply",
                      "agf --json install guard --remove", "agf integration guard --remove --apply"])
        self.passes(["agf install guard", "agf install guard --host codex", "agf install --remove web", "agf install . --no-guard", "agf install guard --apply",
                     "agf install . --yes --guard"])

    def test_a_protected_settings_file_needs_the_grant(self):
        self.config.write_text(json.dumps({"protected_paths": [str(self.home / ".claude")]}), encoding="utf-8")
        self.refused(["agf install guard --apply", "agf install . --yes --guard", "agf install guard --app"])
        self.passes(["agf install guard", "agf install . --yes"])


if __name__ == "__main__":
    unittest.main()

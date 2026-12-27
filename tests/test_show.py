"""What a person sees at a terminal, and that programs still get the JSON (agf/show.py)."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from agf import ask, cli, grants, manage, overview, show


class Terminal(io.StringIO):
    def isatty(self):
        return True


def run(argv, stream):
    with contextlib.redirect_stdout(stream):
        code = cli.main(argv)
    return code, stream.getvalue()


class ShowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        tongue = mock.patch.dict("os.environ", {"AGF_LANG": "zh"})
        tongue.start()
        self.addCleanup(tongue.stop)
        self.project = Path(temp.name).resolve() / "my project"
        self.project.mkdir()

    def test_a_pipe_gets_json_and_a_terminal_gets_text(self):
        code, piped = run(["install", "module", "list"], io.StringIO())
        self.assertEqual((code, json.loads(piped)["command"]), (0, "install module list"))
        code, shown = run(["install", "module", "list"], Terminal())
        self.assertEqual(code, 0)
        self.assertTrue(shown.startswith("agf install module list: OK\n"), shown[:80])
        self.assertIn("review-sql", shown)
        self.assertNotIn("{", shown)
        for argv in (["--json", "install", "module", "list"], ["install", "module", "list", "--json"]):
            self.assertEqual(json.loads(run(argv, Terminal())[1]), json.loads(piped))

    def test_json_after_two_dashes_belongs_to_the_other_program(self):
        self.assertEqual(cli._wants_json(["check", "run", "--", "tool", "--json"]), (["check", "run", "--", "tool", "--json"], False))

    def test_every_view_keeps_errors_findings_and_exit_codes(self):
        code, shown = run(["install", "status", "--target", str(self.project / "absent")], Terminal())
        self.assertEqual(code, 2)
        self.assertIn("ERROR", shown)
        self.assertIn("absent", shown)

    def test_a_first_install_says_what_comes_next_and_the_commands_can_be_pasted(self):
        with mock.patch.object(show.shutil, "which", side_effect=lambda name: None):
            code, shown = run(["install", "exact", "--target", str(self.project), "--host", "claude", "--apply"], Terminal())
        self.assertEqual(code, 0, shown)
        following = shown.split("接著：")[1]
        self.assertIn("Explain what this project does", following)
        self.assertIn("then claude)", following)
        self.assertIn(str(Path(show.__file__).resolve().parents[1] / "scripts" / "agf.py"), following)
        self.assertNotIn("agf install status", following.replace("agf.py install status", ""))
        self.assertRegex(following, "install uninstall --target ['\"].*my project['\"]")
        again = manage._after(self.project, ["claude"], [], False)
        self.assertEqual(len(again), 1, "an update only names the check")

    def test_long_lists_are_shortened_and_said_to_be(self):
        value = cli.envelope({"files": [f"file {number}" for number in range(40)], "sha256": "ab" * 32, "note": "one\ntwo"}, 0, "x")
        shown = show.text(value, ["project"])
        self.assertIn("... and 28 more", shown)
        self.assertIn("加 --json 看全部", shown)
        self.assertNotIn("abab", shown)
        self.assertIn("note:\n  one\n  two", shown)
        notice = "word " * 100 + "end"
        self.assertIn(notice, show.text(cli.envelope({"notices": [notice]}, 0, "x"), []))

    def test_the_end_of_a_problem_is_never_cut(self):
        """Codex review 2026-12-22: a finding was shortened like any other entry of a list."""
        message = "Privacy notice: " + "x" * 250 + " END"
        self.assertIn(message, show.text(cli.envelope({"findings": [{"kind": "privacy", "message": message}]}, 1, "x"), []))

    def test_a_python_path_with_spaces_starts_in_powershell(self):
        self.assertEqual(show._windows("C:\\Program Files\\Python\\python.exe", "C:\\agf\\scripts\\agf.py"),
                         '& "C:\\Program Files\\Python\\python.exe" C:\\agf\\scripts\\agf.py')
        self.assertEqual(show._windows("python", "C:\\my agf\\scripts\\agf.py"), 'python "C:\\my agf\\scripts\\agf.py"')

    def test_the_overview_shows_what_waits_and_the_command_whole(self):
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.project)], check=True)
        (self.project / "new.txt").write_text("x", encoding="utf-8")
        shown = run(["start", str(self.project)], Terminal())[1]
        self.assertIn("my project  (main, no remote branch)", shown)
        rows = overview._view({"projects": [{"project": "p", "branch": "main", "waiting": [{"kind": "merge", "what": "w", "command": "c" * 300}]}]})
        self.assertIn("c" * 300, rows[-1])


class GrantsOffTests(unittest.TestCase):
    def test_an_answer_without_a_grant_names_the_lock_and_how_the_user_lifts_it(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(grants, "STATE", Path(temp)):
            self.assertEqual(grants.meaning("Open one."), "Open one.")
            for _ in range(3):
                grants.note_sudo("s")
            self.assertIn("Every temporary grant is off", grants.meaning("Open one."))
            self.assertIn(str(Path(temp) / "sudo-attempts.json"), grants.why_off())
            with tempfile.TemporaryDirectory() as empty:
                self.assertIn("Every temporary grant is off", overview.overview([empty])["grants_off"])


class NoGatewayTests(unittest.TestCase):
    def test_without_a_key_the_list_says_that_the_helper_is_optional(self):
        real = ask.load_models(None)
        with mock.patch.object(ask, "load_models", return_value={**real, "gateway": {**real["gateway"], "key_file": "/nonexistent/key"}}), \
                mock.patch.object(ask, "_gateway_up", return_value=False):
            listed = ask._list(None)
        self.assertFalse(listed["gateway_key"])
        self.assertIn("agf ask is optional", listed["summary"])
        shown = show.text(cli.envelope(dict(listed), 0, "ask"), ["ask"], "ask", ask._view)
        self.assertIn("its key is not on this machine", shown)
        self.assertNotIn("gpt-oss", shown, "a list of models that cannot be reached only fills the screen")
        self.assertIsNone(ask._view({"text": "an answer"}), "an answer keeps the usual view")
        self.assertIn("an answer", show.text(cli.envelope({"text": "an answer"}, 0, "ask"), ["ask"], "ask", ask._view))


if __name__ == "__main__":
    unittest.main()

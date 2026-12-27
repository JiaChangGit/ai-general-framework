import argparse
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from agf import cli, manage
from tests.support import isolate_user_settings


COMMON = ("schema_version", "command", "status", "exit_code", "summary", "findings", "changes", "paths", "next_steps")


def run(*argv):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        code = cli.main(list(argv))
    return code, json.loads(output.getvalue())


class ResultTests(unittest.TestCase):
    def setUp(self):
        isolate_user_settings(self)

    def test_every_result_has_the_common_fields_and_keeps_its_own(self):
        code, value = run("check", "tools", "--host", "opencode")
        self.assertEqual(code, 0)
        for key in COMMON:
            self.assertIn(key, value)
        self.assertEqual((value["schema_version"], value["exit_code"], value["command"]), (1, 0, "check tools"))
        self.assertIn("hosts", value)
        self.assertEqual(list(value)[:len(COMMON)], list(COMMON), "common fields come first")

    def test_existing_fields_win_over_the_defaults(self):
        code, value = run("install", "module", "list")
        self.assertEqual(code, 0)
        self.assertEqual(value["command"], "install module list")
        self.assertTrue(value["summary"].endswith("modules"))
        with tempfile.TemporaryDirectory() as temp:
            code, value = run("install", "status", "--target", temp)
        self.assertEqual((code, value["command"], value["status"]), (0, "install status", "NOT_INSTALLED"))

    def test_the_command_path_is_filled_in_when_a_tool_does_not_name_itself(self):
        code, value = run("install", "profile", "show", "--no-user")
        self.assertEqual((code, value["command"], value["status"]), (0, "install profile show", "RESOLVED"))

    def test_an_operation_error_keeps_exit_code_2(self):
        code, value = run("install", "status", "--target", str(Path(tempfile.gettempdir()) / "agf-missing-target-for-test"))
        self.assertEqual((code, value["exit_code"], value["status"]), (2, 2, "ERROR"))
        self.assertIn("error", value)
        self.assertEqual(value["findings"][0]["kind"], "error")

    def test_a_policy_block_exits_5_with_the_report(self):
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / ".agf").mkdir()
            (Path(temp) / ".agf/policy.json").write_text(json.dumps({"version": 1, "deny": ["network"]}), encoding="utf-8")
            code, value = run("install", "plan", "--target", temp, "--data-mode", "off")  # model-routing also needs network
            self.assertEqual((code, value["status"]), (5, "POLICY_BLOCKED"))
            code, value = run("install", "exact", "--target", temp, "--data-mode", "off", "--apply")
            self.assertEqual((code, value["exit_code"], value["status"]), (5, 5, "POLICY_BLOCKED"))
            self.assertEqual(value["policy"]["violations"], [{"module": "basic", "permission": "network"}])
            self.assertIn("error", value)
            self.assertFalse((Path(temp) / ".agf/manifest.json").exists())
            code, value = run("install", "plan", "--target", temp)  # personal mode, the default, adds model-routing
            self.assertIn({"module": "other-models", "permission": "network"}, value["policy"]["violations"])


class CallerContractTests(unittest.TestCase):
    """Deployed callers that 0.3.0 must not break: the Git hook runner and the
    OpenCode plugin read check's status, checks and exit code, and the hook reads
    the shared source from the manifest."""
    def setUp(self):
        isolate_user_settings(self)


    def config(self, root, argv):
        path = Path(root) / "quality.json"
        path.write_text(json.dumps({"version": 1, "checks": [{"name": "probe", "argv": argv, "cwd": ".", "timeout": 30, "profiles": ["quick"]}]}), encoding="utf-8")
        return path

    def test_check_keeps_status_checks_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as temp:
            config = self.config(temp, ["{python}", "-c", "pass"])
            code, value = run("check", "--root", temp, "--config", str(config), "--profile", "quick")
            self.assertEqual((code, value["status"]), (0, "PASS"))
            self.assertEqual(value["checks"][0]["status"], "PASS")
            config = self.config(temp, ["{python}", "-c", "raise SystemExit(4)"])
            code, value = run("check", "--root", temp, "--config", str(config), "--profile", "quick")
            self.assertEqual((code, value["status"]), (1, "FAIL"))

    def test_the_git_hook_runner_reads_a_schema_2_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            manage.project(argparse.Namespace(operation="install", target=str(root), source=str(manage.SOURCE), host=None,
                                              skill=[], tools="shared", apply=True, ai_traces="keep"))
            self.assertEqual(json.loads((root / ".agf/manifest.json").read_text(encoding="utf-8"))["version"], 2)
            config = self.config(root, ["{python}", "-c", "pass"])
            runner = (manage.SOURCE / "templates/git-hook.py").read_text(encoding="utf-8")
            process = subprocess.run([sys.executable, "-X", "utf8", "-c", runner, str(root), str(config)],
                                     capture_output=True, encoding="utf-8", timeout=60, check=False)
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertEqual(json.loads(process.stdout)["status"], "PASS")


if __name__ == "__main__":
    unittest.main()

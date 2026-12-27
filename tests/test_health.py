import json
from pathlib import Path
import shutil
import tempfile
import unittest

from agf import health

ROOT = Path(__file__).resolve().parents[1]


class HealthTests(unittest.TestCase):
    def test_a_project_is_told_that_this_is_for_the_framework(self):
        with tempfile.TemporaryDirectory() as folder:
            result = health.health(folder)
        self.assertEqual((result["status"], result["_exit_code"], result["findings"]), ("NOT_THE_FRAMEWORK", 2, []))
        self.assertIn("agf install status", result["next_steps"][0])

    def test_the_framework_has_no_blocking_finding(self):
        result = health.health(ROOT)
        self.assertNotEqual(result["verdict"], "BLOCK", [item for item in result["findings"] if item["level"] == "BLOCK"])
        names = {check["name"] for check in result["checks"]}
        for name in ("audit", "hooks", "ci", "memory", "research", "scan", "triggers"):
            self.assertIn(name, names)
        self.assertEqual(next(c for c in result["checks"] if c["name"] == "scan")["status"], "skipped")

    def test_ci_actions_must_be_pinned_and_scoped(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".github/workflows").mkdir(parents=True)
            (root / ".github/workflows/ci.yml").write_text(
                "on: push\njobs:\n  t:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n", encoding="utf-8")
            findings = health.check_ci(root)
            rules = {item["rule"] for item in findings}
            self.assertIn("unpinned-action", rules)
            self.assertIn("no-permissions", rules)
            self.assertIn("persist-credentials", rules)

    def test_hook_settings_need_timeouts_and_no_duplicates(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "templates").mkdir()
            hook = {"type": "command", "command": "python3 x.py"}
            (root / "templates/claude-x-settings.example.json").write_text(json.dumps(
                {"hooks": {"Stop": [{"hooks": [hook]}, {"hooks": [hook]}]}}), encoding="utf-8")
            (root / "templates/claude-x-hook.py").write_text("import subprocess\nsubprocess.run(['claude', '-p', 'x'])\n", encoding="utf-8")
            rules = {item["rule"] for item in health.check_hooks(root)}
            self.assertEqual(rules, {"no-timeout", "duplicate-hook", "calls-claude"})
            for text, found in (("cmd = ['claude', '-p', 'x']\nsubprocess.run(cmd)\n", True), ("subprocess.run(args=[\"claude\", \"-p\"])\n", True),
                                ("cmd = ['claude', f'--model={m}', '-p']\n", True), ("cmd = ['claude', *flags]\n", True),
                                ("HOSTS = ['claude', 'codex']\nsubprocess.run(['git', 'status'])\n", False)):
                with self.subTest(text=text):
                    (root / "templates/claude-x-hook.py").write_text(text, encoding="utf-8")
                    self.assertEqual("calls-claude" in {item["rule"] for item in health.check_hooks(root)}, found)

    def test_duplicate_memory_entries_are_found(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "profiles").mkdir()
            (root / "profiles/owner.json").write_text(json.dumps({"version": 1, "writing": {"preferences": ["a", "a", "b"]}}), encoding="utf-8")
            self.assertEqual([item["rule"] for item in health.check_memory(root)], ["duplicate-entry"])

    def test_a_project_with_two_handoff_files_is_flagged(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".ai").mkdir()
            (root / ".ai/HANDOFF.md").write_text("x", encoding="utf-8")
            (root / "HANDOFF.md").write_text("y", encoding="utf-8")
            self.assertEqual([item["rule"] for item in health.check_memory(root)], ["several-handoffs"])


    def test_broken_inputs_become_findings_instead_of_stopping_the_run(self):
        # Phase 4 review, M9: a bad date, a malformed hook group and invalid JSON stopped agf check framework.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "docs/ecosystem").mkdir(parents=True)
            (root / "docs/ecosystem/entries.json").write_text(json.dumps({"entries": [{"id": "x", "checked": "2026-13-45"}]}), encoding="utf-8")
            (root / "templates").mkdir()
            (root / "templates/claude-x-settings.example.json").write_text(json.dumps({"hooks": {"PreToolUse": ["x"]}}), encoding="utf-8")
            (root / "profiles").mkdir()
            (root / "profiles/owner.json").write_text("{not json", encoding="utf-8")
            result = health.health(root)
            failed = {item["check"] for item in result["findings"] if item["rule"] == "check-failed"}
            self.assertEqual(failed, {"research", "hooks", "memory"})
            self.assertEqual(result["verdict"], "BLOCK")

    def test_studied_projects_that_are_due_are_named(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "docs/ecosystem").mkdir(parents=True)
            entry = {"id": "demo", "name": "Demo", "category": "tools", "type": "cli", "urls": {"source": "https://github.com/example/demo"}, "summary": "示範。",
                     "license": {"label": "usable"}, "tier": 1, "evidence": "docs", "confidence": "medium", "checked": "2099-01-01",
                     "references": [{"url": "https://github.com/example/demo", "level": "READ"}],
                     "study": {"on": "2026-01-01", "version": "abc1234", "took": ["一件事。"], "next": "看新版。", "every": 30}}
            data = {"categories": {"tools": {"title": "工具", "page": "tools.md"}}, "entries": [entry],
                    "topics": {"demo": {"title": "示範", "best": [{"id": "demo", "why": "清楚。"}]}}}
            (root / "docs/ecosystem/entries.json").write_text(json.dumps(data), encoding="utf-8")
            found = health.check_research(root)
            self.assertEqual([(item["rule"], item["examples"]) for item in found], [("study-due", ["demo"])])
            self.assertIn("due --news", found[0]["message"])

    def test_ci_checks_ignore_comments_and_look_at_every_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".github/workflows").mkdir(parents=True)
            sha = "a" * 40
            (root / ".github/workflows/ci.yml").write_text(
                "on: push\npermissions: {}\njobs:\n  t:\n    runs-on: ubuntu-latest\n    steps:\n"
                f"      # - uses: actions/setup-python@v5\n      - uses: actions/checkout@{sha}\n        with:\n          persist-credentials: false\n"
                f"      - name: second\n        uses: actions/checkout@{sha}\n", encoding="utf-8")
            rules = [item["rule"] for item in health.check_ci(root)]
            self.assertEqual(rules, ["persist-credentials"])


if __name__ == "__main__":
    unittest.main()

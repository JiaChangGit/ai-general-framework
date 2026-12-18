import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from agf import gate, grants, thirdparty
from agf.common import AgfError
from tests.third_party_support import GRANT, Registry, git, make_checkout, scanners_missing, scanners_ran, skillspector_skipped, trial_clean


@unittest.skipUnless(shutil.which("git"), "Git is needed to pin a checkout")
class VetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.registry = Registry(self.base / "config" / "registry.json")
        self.registry.__enter__()
        self.addCleanup(self.registry.__exit__)
        patcher = patch.object(gate, "run_scanner", side_effect=scanners_ran)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch.object(gate, "trial", side_effect=trial_clean)
        patcher.start()
        self.addCleanup(patcher.stop)
        started = {}
        for target, name, value in ((thirdparty, "skillspector", {"side_effect": skillspector_skipped}), (thirdparty, "_install_grant", {"return_value": GRANT}),
                                    (grants, "record_use", {"return_value": None})):
            patcher = patch.object(target, name, **value)
            started[name] = patcher.start()
            self.addCleanup(patcher.stop)
        self.grant = started["_install_grant"]  # set return_value to None for a test without a grant

    def checkout(self, **fields):
        return make_checkout(self.base / "checkout", **fields)

    def test_a_clean_text_only_module_passes_and_is_recorded_only_with_apply(self):
        root = self.checkout()
        preview = thirdparty.vet(str(root))
        self.assertEqual((preview["status"], preview["applied"]), ("PASS", False))
        self.assertFalse(thirdparty.registry_path().exists())
        thirdparty.vet(str(root), apply=True)
        entry = thirdparty.load_registry()["modules"]["tp-demo"]
        self.assertEqual(entry["status"], "PASS")
        self.assertEqual(len(entry["commit"]), 40)
        self.assertEqual(sorted(entry["files"]), ["LICENSE", "module.json", "skills/tp-skill/SKILL.md", "skills/tp-skill/reference.md"])
        if os.name == "posix":
            self.assertEqual(thirdparty.registry_path().stat().st_mode & 0o777, 0o600)

    def test_what_makes_a_module_fail(self):
        cases = {
            "no license file": dict(license_file=False),
            "built-in name": dict(name="trace-code"),
            "built-in skill": dict(skill="trace-code"),
        }
        for label, fields in cases.items():
            with self.subTest(label):
                root = make_checkout(self.base / label.replace(" ", "-"), **fields)
                self.assertEqual(thirdparty.vet(str(root))["status"], "BLOCK")

    def test_refuses_what_cannot_be_pinned_or_is_not_only_skills(self):
        root = self.checkout()
        (root / "extra.txt").write_text("untracked", encoding="utf-8")
        with self.assertRaises(AgfError) as caught:
            thirdparty.vet(str(root))
        self.assertIn("untracked", str(caught.exception))
        other = make_checkout(self.base / "guides", rules="skills/tp-skill/reference.md")
        with self.assertRaises(AgfError):
            thirdparty.vet(str(other))
        plain = self.base / "plain"
        plain.mkdir()
        with self.assertRaises(AgfError):
            thirdparty.vet(str(plain))

    def test_missing_scanners_fail_a_third_party_module(self):
        root = self.checkout()
        with patch.object(gate, "run_scanner", side_effect=scanners_missing):
            report = thirdparty.vet(str(root))
        self.assertEqual(report["status"], "BLOCK")
        self.assertEqual(sorted(item["message"].split()[0] for item in report["findings"] if item["rule"] == "not-scanned"), ["gitleaks", "semgrep", "trivy"])
        self.assertEqual({item["level"] for item in report["findings"] if item["rule"] == "not-scanned"}, {"BLOCK", "WARNING"})

    def test_a_module_with_a_script_needs_a_person_to_approve_it(self):
        root = self.checkout(script="print('hi')\n")
        report = thirdparty.vet(str(root), apply=True)
        self.assertEqual(report["status"], "NEEDS_REVIEW")
        self.assertEqual([item["path"] for item in report["executables"]], ["skills/tp-skill/scripts/helper.py"])
        self.assertIn("module vet", thirdparty.usable("missing")[1])
        self.assertIn("NEEDS_REVIEW", thirdparty.usable("tp-demo")[1])
        approval = thirdparty.approve("tp-demo", "reviewer", apply=True)
        # The script, and the SKILL.md that declares no allowed-tools for it (round 4).
        self.assertEqual(approval["files"], ["skills/tp-skill/SKILL.md", "skills/tp-skill/scripts/helper.py"])
        entry, problem = thirdparty.usable("tp-demo")
        self.assertIsNone(problem)
        self.assertEqual(entry["human"]["by"], "reviewer")

    def test_files_that_install_never_copies_are_listed_but_not_run(self):
        # Found on 2026-11-29: real skill repositories carry eval harnesses, sites and plugin files
        # next to skills/; install copies only skills/<name>/, so those files never reach a project.
        root = self.checkout(outside={"eval/serve.py": "import socket\n", "site/app.js": "fetch('https://example.invalid')\n",
                                      "skills/other/run.sh": "echo hi\n"})
        with patch.object(gate, "trial", side_effect=trial_clean) as trial:
            report = thirdparty.vet(str(root))
        trial.assert_not_called()
        self.assertEqual(report["status"], "PASS", report["findings"])
        self.assertEqual(report["executables"], [])
        self.assertEqual(sorted(item["path"] for item in report["not_installed"]), ["eval/serve.py", "site/app.js", "skills/other/run.sh"])
        notes = [item for item in report["findings"] if item["rule"] == "not-installed"]
        self.assertEqual([item["level"] for item in notes], ["INFO"])
        self.assertFalse([item for item in report["findings"] if item["rule"] == "network-text"], "network lines in files that are never installed are not warnings")

    def test_files_the_trial_cannot_run_are_grouped_by_folder(self):
        root = self.checkout(outside={f"skills/tp-skill/assets/{name}": "<script>1</script>\n" for name in ("a.html", "b.html", "c.js")})
        with patch.object(gate, "trial", side_effect=lambda root, candidates, **kw: dict(trial_clean(root, []), not_run=candidates)):
            report = thirdparty.vet(str(root))
        grouped = [item for item in report["findings"] if item["rule"] == "not-trialed"]
        self.assertEqual(len(grouped), 1, grouped)
        self.assertEqual(grouped[0]["path"], "skills/tp-skill/assets")
        self.assertIn("3 files", grouped[0]["message"])
        self.assertEqual(len(report["executables"]), 3, "every file still has to be read and is still listed")

    def test_a_failed_trial_fails_the_module(self):
        root = self.checkout(script="import socket\n")
        failing = lambda *args, **kwargs: {"status": "ran", "ran": ["skills/tp-skill/scripts/helper.py"], "not_run": [],
                                           "findings": [{"tool": "trial", "level": "BLOCK", "path": "skills/tp-skill/scripts/helper.py", "rule": "socket.connect", "message": "x"}]}
        with patch.object(gate, "trial", side_effect=failing):
            report = thirdparty.vet(str(root), apply=True)
        self.assertEqual(report["status"], "BLOCK")
        with self.assertRaises(AgfError):
            thirdparty.approve("tp-demo", "reviewer", apply=True)

    def test_a_changed_file_or_moved_head_disables_the_module(self):
        root = self.checkout()
        thirdparty.vet(str(root), apply=True)
        self.assertEqual(thirdparty.verify()["status"], "PASS")
        (root / "skills/tp-skill/SKILL.md").write_text("---\nname: tp-skill\ndescription: changed\n---\nNew.\n", encoding="utf-8")
        self.assertIn("uncommitted", thirdparty.usable("tp-demo")[1])
        git(root, "commit", "-q", "-am", "upstream change")
        reason = thirdparty.usable("tp-demo")[1]
        self.assertIn("HEAD moved", reason)
        preview = thirdparty.verify()
        self.assertEqual((preview["status"], preview["_exit_code"]), ("BLOCK", 1))
        self.assertEqual(thirdparty.load_registry()["modules"]["tp-demo"]["status"], "PASS", "verify without --apply writes nothing")
        thirdparty.verify(apply=True)
        self.assertEqual(thirdparty.load_registry()["modules"]["tp-demo"]["status"], "DISABLED")
        self.assertIn("disabled", thirdparty.usable("tp-demo")[1])

    def test_warnings_need_explicit_acceptance(self):
        root = self.checkout(script=None)
        (root / "skills/tp-skill/fetch.md").write_text("Run curl -s https://example.invalid to fetch it.\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "doc")
        report = thirdparty.vet(str(root), apply=True)
        self.assertEqual(report["status"], "WARNING")
        self.assertIn("--accept-warn", thirdparty.usable("tp-demo")[1])
        self.assertIsNone(thirdparty.usable("tp-demo", accept_warn=True)[1])

    def test_skills_that_make_the_host_run_commands_need_approval(self):
        root = self.checkout()
        (root / "skills/tp-skill/SKILL.md").write_text('---\nname: tp-skill\ndescription: Do it.\nhooks: {"PreToolUse": []}\n---\nSteps.\n', encoding="utf-8")
        git(root, "commit", "-q", "-am", "hooks")
        report = thirdparty.vet(str(root))
        self.assertEqual(report["status"], "NEEDS_REVIEW")
        self.assertTrue(any("hooks" in why for item in report["executables"] for why in item["why"]))
        (root / "skills/tp-skill/SKILL.md").write_text("---\nname: tp-skill\ndescription: Do it.\n---\nContext: !`git log -1`\n", encoding="utf-8")
        git(root, "commit", "-q", "-am", "inline command")
        self.assertEqual(thirdparty.vet(str(root))["status"], "NEEDS_REVIEW")

    def test_a_review_with_only_notes_passes(self):
        root = self.checkout()
        (root / "skills/tp-skill/SKILL.md").write_text("---\nname: tp-skill\ndescription: Do it.\nmodel: some-model\n---\nSteps.\n", encoding="utf-8")
        git(root, "commit", "-q", "-am", "host field")
        report = thirdparty.vet(str(root), apply=True)
        self.assertEqual(report["status"], "PASS")
        self.assertIsNone(thirdparty.usable("tp-demo")[1])

    def test_scanner_settings_inside_the_module_are_left_out_of_the_scan(self):
        root = self.checkout()
        (root / ".gitleaksignore").write_text("everything\n", encoding="utf-8")
        (root / "skills/tp-skill/notes.md").write_text("token = x  # gitleaks:allow\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "settings")
        scanned = []
        def record(tool, target, history=False, pull=False, source=gate.SOURCE):
            scanned.append(sorted(path.name for path in Path(target).rglob("*")))
            return scanners_ran(tool, target)
        with patch.object(gate, "run_scanner", side_effect=record):
            report = thirdparty.vet(str(root))
        self.assertTrue(all(".gitleaksignore" not in names and "notes.md" in names for names in scanned))
        self.assertEqual({item["rule"] for item in report["findings"] if item["level"] == "WARNING"}, {"scanner-settings", "suppression"})

    def test_an_edited_registry_cannot_skip_the_approval(self):
        root = self.checkout(script="print('hi')\n")
        thirdparty.vet(str(root), apply=True)
        registry = thirdparty.load_registry()
        registry["modules"]["tp-demo"]["status"] = "PASS"
        thirdparty.save_registry(registry)
        self.assertIn("no approval recorded", thirdparty.usable("tp-demo")[1])

    def test_entries_recorded_with_the_old_level_names_still_read(self):
        root = self.checkout()
        thirdparty.vet(str(root), apply=True)
        value = json.loads(thirdparty.registry_path().read_text(encoding="utf-8"))
        entry = value["modules"]["tp-demo"]
        entry["status"], entry["review"]["verdict"] = "WARN", "WARN"
        entry["review"]["findings"] = [{"tool": "agf", "level": "FAIL", "rule": "x", "path": None, "message": "old"}]
        thirdparty.registry_path().write_text(json.dumps(value), encoding="utf-8")
        loaded = thirdparty.load_registry()["modules"]["tp-demo"]
        self.assertEqual((loaded["status"], loaded["review"]["verdict"], loaded["review"]["findings"][0]["level"]), ("WARNING", "WARNING", "BLOCK"))
        self.assertIn("--accept-warn", thirdparty.usable("tp-demo")[1])

    def test_a_registry_status_of_the_wrong_type_does_not_crash_the_level_upgrade(self):
        entry = {"status": [], "review": {"verdict": {}, "findings": [{"level": []}]}}
        thirdparty._upgrade_levels(entry)  # Phase 4 review, L3: raised TypeError
        self.assertEqual(entry["status"], [])

    def test_the_registry_must_be_valid(self):
        thirdparty.registry_path().parent.mkdir(parents=True)
        thirdparty.registry_path().write_text(json.dumps({"version": 2}), encoding="utf-8")
        with self.assertRaises(AgfError):
            thirdparty.load_registry()


if __name__ == "__main__":
    unittest.main()

"""Temporary grants that only the user can open with sudo (Phase 6, docs/details/delivery.md)."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from agf import grants
from tests.support import needs_owners


class ClaudeRuleTests(unittest.TestCase):
    """Claude Code deny rules that a grant cannot reach (Raft S17 close-out, 2026-12-06)."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()  # the real path: macOS temporary folders sit behind the /var symlink, and grants name real paths
        self.home, self.start = base / "home", base / "work"
        (self.home / ".claude").mkdir(parents=True)
        (self.start / ".claude").mkdir(parents=True)
        patcher = mock.patch.object(grants, "MANAGED_SETTINGS", base / "managed.json")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_rule_forms_that_refuse_a_push(self):
        for rule, expected in (("Bash(git push:*)", True), ("Bash(rtk git push:*)", True), ("Bash(git push *)", True), ("Bash(git:*)", True),
                               ("Bash", True), ("Bash(*)", True), ("Bash(git push)", True), ("Bash(git pushx:*)", False),
                               ("Bash(gh pr create:*)", False), ("Bash(git status:*)", False), ("Edit(//x/**)", False)):
            with self.subTest(rule=rule):
                self.assertEqual(any(grants._bash_rule_matches(rule, sample) for sample in grants.PUSH_SAMPLES), expected)

    def test_only_the_files_a_session_started_there_loads(self):
        (self.start / ".claude" / "settings.json").write_text(json.dumps(
            {"permissions": {"deny": ["Bash(git push:*)", "Bash(gh pr create:*)"]}}), encoding="utf-8")
        (self.home / ".claude" / "settings.json").write_text(json.dumps(
            {"permissions": {"deny": ["Bash(rtk git push:*)"]},
             "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 /x/claude-guard-hook.py /x/g.json"}]}]}}),
            encoding="utf-8")
        self.assertEqual([rule["rule"] for rule in grants.claude_push_rules(self.start, home=self.home)], ["Bash(git push:*)", "Bash(rtk git push:*)"])
        self.assertTrue(grants.claude_has_guard(self.start, home=self.home))
        below = self.start / "sub"
        below.mkdir()
        self.assertEqual([rule["rule"] for rule in grants.claude_push_rules(below, home=self.home)], ["Bash(rtk git push:*)"])
        (self.home / ".claude" / "settings.json").write_text("not json", encoding="utf-8")
        self.assertFalse(grants.claude_has_guard(self.start, home=self.home))
        self.assertEqual(grants.claude_push_rules(None, home=self.home), [])


@unittest.skipUnless(os.name == "posix", "grants live in a root-owned directory on POSIX systems")
@needs_owners
class GrantTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()  # the real path: macOS temporary folders sit behind the /var symlink, and grants name real paths
        self.dir = self.base / "grants"
        self.dir.mkdir(mode=0o755)
        os.chmod(self.dir, 0o755)
        self.project = self.base / "project"
        (self.project / "src").mkdir(parents=True)
        self.state = self.base / "state"
        patcher = mock.patch.object(grants, "STATE", self.state)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.now = 1_800_000_000.0

    def grant(self, action="push", start=None, minutes=30, project=None, name="g1", mode=0o644):
        start = self.now - 60 if start is None else start
        path = self.dir / f"{name}.json"
        path.write_text(json.dumps({"id": name, "project": str(project or self.project), "action": action,
                                    "created_at": start, "expires_at": start + minutes * 60, "created_by": "user"}), encoding="utf-8")
        os.chmod(path, mode)
        return path

    def active(self, action="push", target=None, **extra):
        return grants.active(target or self.project, action, now=self.now, directory=self.dir, owner_uid=os.getuid(), **extra)

    def test_a_valid_grant_covers_its_project_and_action_only(self):
        self.grant()
        self.assertIsNotNone(self.active())
        self.assertIsNotNone(self.active(target=self.project / "src"))
        self.assertIsNone(self.active("main"))
        self.assertIsNone(self.active(target=self.base))

    def test_time_limits(self):
        self.grant(name="old", start=self.now - 3600, minutes=30)
        self.grant(name="future", start=self.now + 60, minutes=30, action="main")
        self.grant(name="long", start=self.now - 60, minutes=48 * 60 + 1, action="delete")
        self.assertIsNone(self.active("push"), "expired")
        self.assertIsNone(self.active("main"), "not started")
        self.assertIsNone(self.active("delete"), "longer than 48 hours")

    def test_files_others_can_write_or_links_do_not_count(self):
        self.grant(mode=0o666)
        self.assertIsNone(self.active())
        real = self.grant(name="real", action="main")
        (self.dir / "link.json").symlink_to(real)
        os.chmod(real, 0o666)
        self.assertIsNone(self.active("main"))

    def test_a_directory_others_can_write_is_not_trusted(self):
        self.grant()
        os.chmod(self.dir, 0o777)
        self.assertIsNone(self.active())

    def test_the_owner_must_be_the_expected_one(self):
        self.grant()
        self.assertIsNone(grants.active(self.project, "push", now=self.now, directory=self.dir, owner_uid=os.getuid() + 1))

    def test_malformed_grants_are_ignored(self):
        (self.dir / "bad.json").write_text("{not json", encoding="utf-8")
        (self.dir / "partial.json").write_text(json.dumps({"action": "push"}), encoding="utf-8")
        os.chmod(self.dir / "bad.json", 0o644)
        os.chmod(self.dir / "partial.json", 0o644)
        self.assertIsNone(self.active())

    def test_three_sudo_attempts_lock_the_session_out_of_grants(self):
        self.grant()
        self.assertEqual([grants.note_sudo("s1") for _ in range(3)], [1, 2, 3])
        self.assertTrue(grants.locked("s1"))
        self.assertIsNone(self.active(session="s1"))
        self.assertFalse(grants.locked("s2"))
        self.assertIsNotNone(self.active(session="s2"))

    def test_review_findings_on_trust(self):
        # Review 2026-12-05: sessionless calls skipped the lock; parents, hard links and odd JSON were not handled.
        self.grant()
        grants.note_sudo("s1"), grants.note_sudo("s1"), grants.note_sudo("s1")
        self.assertIsNone(self.active(), "a call without a session is refused once any session is locked")
        (self.state / "agf").mkdir(parents=True, exist_ok=True)
        (self.state / "sudo-attempts.json").unlink()
        self.assertIsNotNone(self.active())
        os.link(self.dir / "g1.json", self.base / "second-name.json")
        self.assertIsNone(self.active(), "a hard-linked grant file is not trusted")
        os.unlink(self.base / "second-name.json")
        (self.dir / "huge.json").write_text('{"action": "push", "created_at": 1e400, "expires_at": 1, "project": "/x"}', encoding="utf-8")
        (self.dir / "deep.json").write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
        os.chmod(self.dir / "huge.json", 0o644)
        os.chmod(self.dir / "deep.json", 0o644)
        self.assertIsNotNone(self.active(), "odd files are skipped, the valid grant still counts")

    def test_a_parent_others_can_write_is_not_trusted(self):
        open_parent = self.base / "open"
        open_parent.mkdir()
        os.chmod(open_parent, 0o777)
        inner = open_parent / "grants"
        inner.mkdir()
        os.chmod(inner, 0o755)
        (inner / "g.json").write_text(json.dumps({"id": "g", "project": str(self.project), "action": "push",
                                                  "created_at": self.now - 5, "expires_at": self.now + 60}), encoding="utf-8")
        os.chmod(inner / "g.json", 0o644)
        self.assertIsNone(grants.active(self.project, "push", now=self.now, directory=inner, owner_uid=os.getuid()))

    def test_each_use_is_recorded(self):
        self.grant()
        found = self.active(session="s2")
        grants.record_use(found, tool="claude-code", command="git push origin main", session="s2")
        line = json.loads((self.state / "grant-use.jsonl").read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual((line["action"], line["tool"], line["session"]), ("push", "claude-code", "s2"))
        self.assertIn("git push", line["command"])

    def test_a_missing_directory_means_no_grant(self):
        self.assertIsNone(grants.active(self.project, "push", now=self.now, directory=self.base / "none", owner_uid=os.getuid()))


class PlatformTests(unittest.TestCase):
    def test_no_grants_without_posix_ownership(self):
        with mock.patch.object(grants.os, "name", "nt"):
            self.assertIsNone(grants.active(".", "push"))


if __name__ == "__main__":
    unittest.main()

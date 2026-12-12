"""Acting under a grant always leaves a backup first: safe-delete needs a delete grant, safe-git a git grant (Phase 6;
since 2026-12-06 one git grant covers all local git work), safe-remote a push grant."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from agf import backup, grants


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", *args],
                          check=True, capture_output=True, text=True).stdout


@unittest.skipUnless(os.name == "posix" and shutil.which("git"), "POSIX permissions and Git")
class BackupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.project = base / "home" / "raft"
        (self.project / "build").mkdir(parents=True)
        (self.project / "build" / "out.bin").write_bytes(b"\x00\x01binary")
        (self.project / "notes.txt").write_text("keep me\n", encoding="utf-8")
        git(self.project, "init", "-q", "-b", "main")
        git(self.project, "add", "notes.txt")
        git(self.project, "commit", "-q", "-m", "first")
        self.grants = base / "grants"
        self.grants.mkdir(mode=0o755)
        os.chmod(self.grants, 0o755)
        for name, value in (("GRANT_DIR", self.grants), ("OWNER_UID", os.getuid()), ("BACKUPS", base / "backups")):
            patcher = mock.patch.object(backup, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        state = mock.patch.object(grants, "STATE", base / "state")
        state.start()
        self.addCleanup(state.stop)

    def grant(self, action):
        now = time.time()
        path = self.grants / f"{action}.json"
        path.write_text(json.dumps({"id": action, "project": str(self.project), "action": action, "created_at": now - 5,
                                    "expires_at": now + 600}), encoding="utf-8")
        os.chmod(path, 0o644)

    def test_without_a_delete_grant_nothing_is_touched(self):
        result = backup.safe_delete([self.project / "build"], apply=True)
        self.assertEqual(result["status"], "NO_GRANT")
        self.assertTrue((self.project / "build" / "out.bin").exists())

    def test_a_preview_backs_up_nothing_and_deletes_nothing(self):
        self.grant("delete")
        result = backup.safe_delete([self.project / "build"])
        self.assertEqual(result["status"], "PREVIEW")
        self.assertTrue((self.project / "build").exists())
        self.assertFalse(backup.BACKUPS.exists())

    def test_delete_keeps_a_verified_backup_that_restores_byte_for_byte(self):
        self.grant("delete")
        digest = hashlib.sha256((self.project / "build" / "out.bin").read_bytes()).hexdigest()
        result = backup.safe_delete([self.project / "build"], apply=True)
        self.assertEqual(result["status"], "DELETED")
        self.assertFalse((self.project / "build").exists())
        manifest = json.loads((Path(result["backup"]) / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["paths"][0]["path"], "build")
        restored = backup.restore(result["backup"], apply=True)
        self.assertEqual(restored["status"], "RESTORED")
        self.assertEqual(hashlib.sha256((self.project / "build" / "out.bin").read_bytes()).hexdigest(), digest)
        self.assertEqual(backup.restore(result["backup"], apply=True)["conflicts"], ["build"], "an existing path is never overwritten")

    def test_the_project_root_itself_is_refused(self):
        self.grant("delete")
        self.assertEqual(backup.safe_delete([self.project], apply=True)["status"], "REFUSED")

    def test_safe_git_bundles_refs_and_saves_uncommitted_work_first(self):
        self.grant("git")
        git(self.project, "switch", "-q", "-c", "topic")
        (self.project / "notes.txt").write_text("changed\n", encoding="utf-8")
        result = backup.safe_git(self.project, ["reset", "--hard"], apply=True)
        self.assertEqual(result["status"], "DONE", result)
        saved = Path(result["backup"])
        self.assertTrue((saved / "refs.bundle").is_file())
        self.assertIn("changed", (saved / "worktree.patch").read_text(encoding="utf-8"))
        self.assertTrue((saved / "untracked" / "build" / "out.bin").is_file())
        self.assertEqual((self.project / "notes.txt").read_text(encoding="utf-8"), "keep me\n")

    def test_safe_git_needs_a_git_grant_on_main_too(self):
        self.grant("delete")  # deleting files does not cover git work
        self.assertEqual(backup.safe_git(self.project, ["reset", "--hard"], apply=True)["status"], "NO_GRANT")
        self.grant("git")
        self.assertEqual(backup.safe_git(self.project, ["reset", "--hard"], apply=True)["status"], "DONE")
        self.assertEqual(backup.safe_git(self.project, ["reset", "--hard", "--no-verify"], apply=True)["status"], "REFUSED")

    def test_safe_git_runs_only_discarding_subcommands_in_its_own_repository(self):
        # Review 2026-12-05: arbitrary arguments let safe-git reach another repository or push.
        self.grant("git")
        other = self.project.parent / "other"
        other.mkdir()
        git(other, "init", "-q")
        (other / "keep.txt").write_text("x\n", encoding="utf-8")
        for arguments in (["-C", str(other), "clean", "-fdx"], ["--git-dir", str(other / ".git"), "reset", "--hard"],
                          ["push", "origin", "HEAD:main"], ["fetch", "origin"], ["config", "alias.x", "push"], ["send-pack", "x"]):
            with self.subTest(arguments=arguments):
                self.assertEqual(backup.safe_git(self.project, arguments, apply=True)["status"], "REFUSED")
        self.assertTrue((other / "keep.txt").exists())

    def test_without_a_git_grant_safe_git_touches_nothing(self):
        self.grant("push")
        git(self.project, "switch", "-q", "-c", "topic")
        self.assertEqual(backup.safe_git(self.project, ["branch", "-D", "main"], apply=True)["status"], "NO_GRANT")
        self.assertIn("main", git(self.project, "branch", "--list", "main"))

    def test_clean_with_combined_flags_also_saves_ignored_files(self):
        self.grant("git")
        git(self.project, "switch", "-q", "-c", "topic")
        (self.project / ".gitignore").write_text("*.log\n", encoding="utf-8")
        (self.project / "ign.log").write_text("ignored\n", encoding="utf-8")
        result = backup.safe_git(self.project, ["clean", "-fdx"], apply=True)
        self.assertEqual(result["status"], "DONE", result)
        self.assertTrue((Path(result["backup"]) / "untracked" / "ign.log").is_file())
        self.assertTrue((Path(result["backup"]) / "untracked" / "build" / "out.bin").is_file(), "plain untracked files too")
        self.assertFalse((self.project / "ign.log").exists())

    def test_a_forged_manifest_cannot_restore_outside_the_project(self):
        self.grant("delete")
        result = backup.safe_delete([self.project / "build"], apply=True)
        manifest = Path(result["backup"]) / "manifest.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["paths"][0]["path"] = "../escaped"
        manifest.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(Exception):
            backup.restore(result["backup"], apply=True)
        self.assertFalse((self.project.parent / "escaped").exists())

    def test_second_review_rebase_and_restore(self):
        self.grant("delete")
        self.grant("git")
        self.assertEqual(backup.safe_git(self.project, ["rebase", "-x", "touch PWNED", "HEAD"], apply=True)["status"], "REFUSED")
        self.assertFalse((self.project / "PWNED").exists())
        result = backup.safe_delete([self.project / "build"], apply=True)
        manifest = Path(result["backup"]) / "manifest.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["paths"][0]["path"] = ".git/hooks/pre-commit"
        manifest.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(Exception):
            backup.restore(result["backup"], apply=True)
        for path in self.grants.glob("*.json"):
            path.unlink()
        data["paths"][0]["path"] = "build"
        manifest.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(backup.restore(result["backup"], apply=True)["status"], "NO_GRANT", "restore needs an active delete grant")

    def remote(self):
        bare = self.project.parent / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        git(self.project, "remote", "add", "origin", str(bare))
        git(self.project, "push", "-q", "origin", "main")
        return bare

    def scan(self, verdict="PASS", status="ran"):
        return mock.patch("agf.gate.scan", lambda *args, **kwargs: {"verdict": verdict, "summary": verdict,
                                                                    "tools": [{"tool": "gitleaks", "status": status}]})

    def test_safe_remote_backs_up_the_remote_then_pushes_even_a_force_push(self):
        # 2026-12-06: every change to GitHub goes through safe-remote, which keeps the remote as it was.
        bare = self.remote()
        first = git(self.project, "rev-parse", "HEAD").strip()
        git(self.project, "commit", "-q", "--allow-empty", "-m", "second")
        self.assertEqual(backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)["status"], "NO_GRANT")
        self.grant("git")
        self.assertEqual(backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)["status"], "NO_GRANT")
        self.grant("push")
        self.assertEqual(backup.safe_remote(self.project, ["git", "push", "origin", "main"])["status"], "PREVIEW")
        with self.scan():
            pushed = backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)
        self.assertEqual(pushed["status"], "DONE", pushed)
        self.assertIn(first, (Path(pushed["backup"]) / "remote-refs.txt").read_text(encoding="utf-8"))
        self.assertEqual(git(bare, "rev-parse", "main").strip(), git(self.project, "rev-parse", "HEAD").strip())
        second = git(self.project, "rev-parse", "HEAD").strip()
        git(self.project, "reset", "-q", "--hard", first)
        with self.scan():
            forced = backup.safe_remote(self.project, ["git", "push", "--force", "origin", "main"], apply=True)
        self.assertEqual(forced["status"], "DONE", forced)
        heads = subprocess.run(["git", "bundle", "list-heads", str(Path(forced["backup"]) / "remote.bundle")], capture_output=True, text=True).stdout
        self.assertIn(second, heads, "the overwritten remote commit is in the backup")
        self.assertEqual(git(bare, "rev-parse", "main").strip(), first)

    def test_safe_remote_refuses_what_no_grant_opens(self):
        self.remote()
        self.grant("push")
        for command in (["git", "push", "--no-verify", "origin", "main"], ["git", "push", "-o", "ci.skip", "origin", "main"],
                        ["git", "push", "--push-option=ci.skip", "origin", "main"], ["git", "push", "/tmp/elsewhere.git", "main"],
                        ["git", "-C", "/tmp", "push"], ["git", "push", "nowhere", "main"], ["gh", "pr", "merge", "1", "--admin"],
                        ["gh", "pr", "create", "-R", "someone/else"], ["gh", "repo", "delete", "x"], ["rm", "-rf", "build"],
                        ["gh", "pr", "create", "--title", "fix [skip ci]"]):
            with self.subTest(command=command):
                self.assertEqual(backup.safe_remote(self.project, command, apply=True)["status"], "REFUSED")
        git(self.project, "commit", "-q", "--allow-empty", "-m", "quick fix [skip ci]")
        with self.scan():
            self.assertEqual(backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)["status"], "REFUSED")

    def test_safe_remote_does_not_push_when_the_scan_fails_or_does_not_run(self):
        bare = self.remote()
        self.grant("push")
        git(self.project, "commit", "-q", "--allow-empty", "-m", "second")
        for verdict, status in (("BLOCK", "ran"), ("WARNING", "not_available")):
            with self.subTest(verdict=verdict), self.scan(verdict, status):
                self.assertEqual(backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)["status"], "SCAN_FAILED")
        self.assertNotEqual(git(bare, "rev-parse", "main").strip(), git(self.project, "rev-parse", "HEAD").strip())

    def test_a_settings_file_is_copied_with_a_way_back(self):
        path = self.project.parent / ".claude" / "settings.json"
        path.parent.mkdir()
        path.write_text('{"a": 1}\n', encoding="utf-8")
        saved = backup.save_copy(path)
        manifest = json.loads((saved / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["file"], str(path.resolve()))
        copy = saved / "files" / Path(*path.resolve().parts[1:])
        self.assertEqual(copy.read_text(encoding="utf-8"), '{"a": 1}\n')
        self.assertIn(str(copy), backup.restore(saved)["commands"][0])

    def test_prune_removes_backups_older_than_30_days(self):
        self.grant("delete")
        result = backup.safe_delete([self.project / "build"], apply=True)
        old = time.time() + 31 * 86400
        self.assertEqual(backup.prune(now=old)["status"], "PREVIEW")
        self.assertTrue(Path(result["backup"]).exists())
        pruned = backup.prune(apply=True, now=old)
        self.assertEqual(pruned["removed"], 1)
        self.assertFalse(Path(result["backup"]).exists())


if __name__ == "__main__":
    unittest.main()

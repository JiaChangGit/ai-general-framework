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
from agf.common import AgfError
from tests.support import needs_owners


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", *args],
                          check=True, capture_output=True, text=True).stdout


@unittest.skipUnless(os.name == "posix" and shutil.which("git"), "POSIX permissions and Git")
@needs_owners
class BackupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()  # the real path: macOS temporary folders sit behind the /var symlink, and grants name real paths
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

    def grant(self, action, legacy=False, name=None, **fields):
        """A grant file like agf-grant writes; a push grant records the remotes as they are now, unless legacy."""
        if action == "push" and not legacy and "remotes" not in fields:
            listed = subprocess.run(["git", "-C", str(self.project), "config", "--get-regexp", r"^remote\..*\.url$"], capture_output=True, text=True).stdout
            fields["remotes"] = {key[len("remote."):-len(".url")]: [value] for key, _, value in (line.partition(" ") for line in listed.splitlines())}
        now = time.time()
        path = self.grants / f"{name or action}.json"
        path.write_text(json.dumps({"id": name or action, "project": str(self.project), "action": action, "created_at": now - 5,
                                    "expires_at": now + 600, **fields}), encoding="utf-8")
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

    def test_a_file_added_after_the_copy_stops_the_deletion(self):
        # Codex review, 2026-12-13: only the copied files were compared, so a new one was deleted without a backup.
        self.grant("delete")
        real = backup._copy

        def copy_then_add(source, target):
            copied = real(source, target)
            (source / "late.txt").write_text("new\n", encoding="utf-8")
            return copied
        with mock.patch.object(backup, "_copy", copy_then_add), self.assertRaisesRegex(AgfError, "changed after it was copied"):
            backup.safe_delete([self.project / "build"], apply=True)
        self.assertTrue((self.project / "build" / "late.txt").is_file())

    def test_the_project_root_itself_is_refused(self):
        self.grant("delete")
        self.assertEqual(backup.safe_delete([self.project], apply=True)["status"], "REFUSED")

    def test_a_deletion_says_which_files_still_name_what_goes(self):
        (self.project / "tools").mkdir()
        for name, text in (("tools/old_steps.py", "import old_steps\n"), ("tools/README.md", "old\n"), ("tools/index.md", "x\n"),
                           ("README.md", "Run tools/old_steps.py first.\nSee the README.md here.\n"),
                           ("check.py", "from tools.old_steps import run\nfrom tools.old_steps_two import run\n"),
                           ("list.txt", "test_old_steps.py\nindex.md\ntools/README.md\n"), (".gitignore", "secret.txt\n"), ("secret.txt", "old_steps.py\n")):
            (self.project / name).write_text(text, encoding="utf-8")
        self.grant("delete")
        found = {"still_named": ["README.md:1: tools/old_steps.py", "check.py:1: tools.old_steps", "list.txt:2: index.md", "list.txt:3: tools/README.md"],
                 "still_named_count": 4}
        targets = [self.project / "tools" / name for name in ("old_steps.py", "README.md", "index.md")]
        self.assertLessEqual(found.items(), backup.safe_delete(targets).items(), "README.md alone is another file; ignored files stay out")
        self.assertEqual(backup._still_named(self.project, ["tools"]), found, "a folder means every file in it")
        self.assertEqual(backup._still_named(self.project, ["tools"], most=1), {"still_named": found["still_named"][:1], "still_named_count": 4})
        self.assertLessEqual(found.items(), backup.safe_delete(targets, apply=True).items())
        self.assertFalse((self.project / "tools/old_steps.py").exists())
        with mock.patch.object(backup, "_git", side_effect=FileNotFoundError("git")):
            self.assertEqual(list(backup._still_named(self.project, ["tools"])), ["still_named_unknown"], "without Git nothing is claimed")

    def test_the_search_for_names_takes_odd_files_and_never_stops_a_deletion(self):
        self.grant("delete")
        (self.project / ".gitignore").write_text("local.cfg\n", encoding="utf-8")
        (self.project / "local.cfg").write_text("x", encoding="utf-8")
        (self.project / "two\nlines.md").write_text("reads local.cfg\n", encoding="utf-8")
        self.assertEqual(backup._still_named(self.project, ["local.cfg"])["still_named"], [".gitignore:1: local.cfg", "two\nlines.md:1: local.cfg"])
        self.assertEqual(backup._still_named(self.project, ["-e"]), {"still_named": [], "still_named_count": 0}, "too short to search for")
        run = subprocess.run
        for failure in (subprocess.TimeoutExpired("git", 10), subprocess.CompletedProcess([], 128, b"", b"broken")):
            def broken(command, *rest, **more):
                if "grep" not in command:
                    return run(command, *rest, **more)
                if isinstance(failure, Exception):
                    raise failure
                return failure
            with self.subTest(failure=failure), mock.patch.object(backup.subprocess, "run", side_effect=broken):
                self.assertEqual(list(backup._still_named(self.project, ["local.cfg"])), ["still_named_unknown"])
                self.assertIn("still_named_unknown", backup.safe_delete([self.project / "local.cfg"]))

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

    def test_stash_all_also_saves_ignored_files(self):
        self.grant("git")
        git(self.project, "switch", "-q", "-c", "topic")
        for arguments in (["stash", "--all"], ["stash", "push", "-a"], ["stash", "-ua"]):
            with self.subTest(arguments=arguments):
                (self.project / ".gitignore").write_text("*.log\n", encoding="utf-8")
                (self.project / "ign.log").write_text("ignored\n", encoding="utf-8")
                result = backup.safe_git(self.project, arguments, apply=True)
                self.assertTrue((Path(result["backup"]) / "untracked" / "ign.log").is_file(), result)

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

    def test_only_the_commits_being_pushed_are_checked(self):
        # 2026-12-12: a commit on another local branch that only mentioned the marker stopped an unrelated push.
        self.remote()
        self.grant("push")
        first = git(self.project, "rev-parse", "HEAD").strip()
        git(self.project, "commit", "-q", "--allow-empty", "-m", "second")
        second = git(self.project, "rev-parse", "HEAD").strip()
        git(self.project, "tag", "good")
        git(self.project, "checkout", "-q", "-b", "diary", first)
        git(self.project, "commit", "-q", "--allow-empty", "-m", "never use [skip ci]")
        diary = git(self.project, "rev-parse", "HEAD").strip()
        git(self.project, "tag", "bad")
        for refs in (["main"], ["+main"], ["main:main"], ["refs/heads/main:refs/heads/x"], ["good"], ["-u", "origin", "main"], [second + ":refs/heads/x"]):
            command = ["git", "push", *(refs if "origin" in refs else ["origin", *refs])]
            with self.subTest(command=command):
                self.assertEqual(backup._pushed(self.project, command), [second])
                self.assertEqual(backup.safe_remote(self.project, command)["status"], "PREVIEW")
        for refs in (["diary"], ["HEAD"], ["main", "diary"], ["bad"], ["diary:main"], [diary + ":refs/heads/x"]):
            with self.subTest(refs=refs):
                self.assertIn(diary, backup._pushed(self.project, ["git", "push", "origin", *refs]))
                self.assertEqual(backup.safe_remote(self.project, ["git", "push", "origin", *refs])["status"], "REFUSED")

    def test_a_push_whose_commits_are_not_named_is_checked_as_before(self):
        # Which commits go out then depends on Git's settings or on every local ref, so every local ref is read.
        self.remote()
        self.grant("push")
        git(self.project, "checkout", "-q", "-b", "diary")
        git(self.project, "commit", "-q", "--allow-empty", "-m", "never use [skip ci]")
        git(self.project, "checkout", "-q", "main")
        for rest in ([], ["origin"], ["--all", "origin"], ["--mirror", "origin"], ["--tags", "origin", "main"], ["--follow-tags", "origin", "main"],
                     ["origin", ":"], ["origin", "+:"], ["origin", "refs/heads/*:refs/heads/*"], ["origin", "main", "^refs/heads/x"],
                     ["origin", "tag", "x"], ["origin", "missing"], ["origin", "--", "main"], ["--al", "origin", "main"]):
            with self.subTest(rest=rest):
                self.assertIsNone(backup._pushed(self.project, ["git", "push", *rest]))
                self.assertEqual(backup.safe_remote(self.project, ["git", "push", *rest])["status"], "REFUSED")

    def test_a_branch_and_a_tag_of_the_same_name_are_both_checked(self):
        self.remote()
        first = git(self.project, "rev-parse", "HEAD").strip()
        git(self.project, "commit", "-q", "--allow-empty", "-m", "second")
        git(self.project, "tag", "main", first)
        self.assertEqual(sorted(backup._pushed(self.project, ["git", "push", "origin", "main"])),
                         sorted([first, git(self.project, "rev-parse", "refs/heads/main").strip()]))

    def test_the_secret_scan_reads_the_whole_history_of_what_is_pushed(self):
        self.remote()
        self.grant("push")
        git(self.project, "commit", "-q", "--allow-empty", "-m", "second")
        second = git(self.project, "rev-parse", "HEAD").strip()
        seen = []
        answer = {"verdict": "PASS", "summary": "PASS", "tools": [{"tool": "gitleaks", "status": "ran"}]}
        with mock.patch("agf.gate.scan", side_effect=lambda *args, **kwargs: seen.append(kwargs) or answer):
            backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)
            backup.safe_remote(self.project, ["git", "push", "--tags", "origin"], apply=True)
        self.assertEqual(seen[0], {"history": True, "commits": [second]})
        self.assertEqual(seen[2], {"history": True, "commits": None})

    def test_what_only_an_exception_lets_pass_needs_the_users_settings_grant(self):
        # 2026-12-15: the model can write every exception itself, so a second scan takes none, for commits the remote does not have yet.
        bare = self.remote()
        self.grant("push")
        first = git(self.project, "rev-parse", "HEAD").strip()
        git(self.project, "commit", "-q", "--allow-empty", "-m", "second")
        second = git(self.project, "rev-parse", "HEAD").strip()
        found = {"tool": "gitleaks", "rule": "generic-api-key", "path": "a.json", "line": 7, "commit": second, "message": "x", "Secret": "the value"}
        seen = []

        def scan(*args, **kwargs):
            seen.append(kwargs)
            return {"verdict": "BLOCK" if kwargs.get("strict") else "PASS", "summary": "", "findings": [found] if kwargs.get("strict") else [],
                    "tools": [{"tool": "gitleaks", "status": "ran"}]}
        # the local picture of the remote can be forged; the remote itself is asked
        git(self.project, "update-ref", "refs/remotes/origin/main", second)
        with mock.patch("agf.gate.scan", scan):
            refused = backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)
            self.assertEqual((refused["status"], refused["needs"]), ("EXCEPTION_NEEDS_USER", ["settings"]))
            self.assertEqual(refused["findings"], [{"rule": "generic-api-key", "path": "a.json", "line": 7, "commit": second}])
            self.assertNotIn("the value", json.dumps(refused))
            self.assertEqual(git(bare, "rev-parse", "main").strip(), first, "nothing was pushed")
            self.assertEqual(seen[1], {"history": True, "commits": [second], "strict": True, "published": [first]})
            self.grant("settings")
            pushed = backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)
        self.assertEqual((pushed["status"], pushed["exceptions_accepted"]), ("DONE", refused["findings"]))
        uses = [json.loads(line)["action"] for line in (grants.STATE / "grant-use.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(sorted(uses), ["push", "settings"])

    def test_a_strict_scan_that_does_not_run_stops_the_push(self):
        self.remote()
        self.grant("push")
        self.grant("settings")
        git(self.project, "commit", "-q", "--allow-empty", "-m", "second")
        with mock.patch("agf.gate.scan", lambda *args, **kwargs: {"verdict": "WARNING" if kwargs.get("strict") else "PASS", "summary": "", "findings": [],
                                                                  "tools": [{"tool": "gitleaks", "status": "error" if kwargs.get("strict") else "ran", "reason": "x"}]}):
            self.assertEqual(backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)["status"], "SCAN_FAILED")

    def test_a_push_shows_where_it_goes_and_refuses_a_second_address(self):
        # 2026-12-15: with a push grant open, the model could point the remote elsewhere and push through safe-remote.
        bare = self.remote()
        self.grant("push")
        preview = backup.safe_remote(self.project, ["git", "push", "origin", "main"])
        self.assertEqual(preview["url"], str(bare))
        git(self.project, "config", "remote.origin.pushurl", str(self.project.parent / "elsewhere.git"))
        refused = backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)
        self.assertEqual(refused["status"], "REFUSED")
        self.assertIn("elsewhere.git", refused["meaning"])
        git(self.project, "config", "--unset", "remote.origin.pushurl")
        git(self.project, "remote", "set-url", "origin", "https://someone:token@example.invalid/x.git")
        shown = json.dumps(backup.safe_remote(self.project, ["git", "push", "origin", "main"]))
        self.assertIn("example.invalid/x.git", shown)
        self.assertNotIn("token", shown)

    def test_a_push_goes_only_where_the_grant_says(self):
        bare = self.remote()
        other = self.project.parent / "other.git"
        subprocess.run(["git", "init", "-q", "--bare", str(other)], check=True)
        git(self.project, "commit", "-q", "--allow-empty", "-m", "second")
        self.grant("push", remotes={"origin": [str(bare)]})
        with self.scan():
            self.assertEqual(backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)["status"], "DONE")
            git(self.project, "remote", "set-url", "origin", str(other))
            git(self.project, "commit", "-q", "--allow-empty", "-m", "third")
            refused = backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)
        self.assertEqual(refused["status"], "REFUSED")
        self.assertIn(str(bare), refused["meaning"])
        self.assertNotEqual(subprocess.run(["git", "-C", str(other), "rev-parse", "--verify", "-q", "refs/heads/main"]).returncode, 0, "nothing reached the other address")

    def test_a_grant_that_does_not_say_where_pushes_go_is_not_enough(self):
        # Codex review, 2026-12-15: such a grant (agf-grant before this day) would let a push go to any address.
        bare = self.remote()
        self.grant("push", legacy=True)
        git(self.project, "commit", "-q", "--allow-empty", "-m", "second")
        with self.scan():
            refused = backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)
        self.assertEqual(refused["status"], "REFUSED")
        self.assertIn("reinstall agf-grant", refused["meaning"])
        self.assertNotEqual(git(bare, "rev-parse", "main").strip(), git(self.project, "rev-parse", "HEAD").strip())

    def test_a_new_grant_with_addresses_counts_while_an_old_one_without_them_is_still_active(self):
        # 2026-12-15: the user reinstalled agf-grant and opened a new push grant while the old one (no addresses) had hours
        # left; the old file sorted first, so every push was refused.
        bare = self.remote()
        self.grant("push", legacy=True, name="20261215-121751-old")
        self.grant("push", name="20261215-191423-new")
        git(self.project, "commit", "-q", "--allow-empty", "-m", "second")
        with self.scan():
            pushed = backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)
        self.assertEqual(pushed["status"], "DONE", pushed.get("meaning"))
        self.assertEqual(git(bare, "rev-parse", "main").strip(), git(self.project, "rev-parse", "HEAD").strip())
        used = (grants.STATE / "grant-use.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(json.loads(used[-1])["grant"], "20261215-191423-new")

    def test_of_two_grants_with_addresses_the_one_for_this_address_counts(self):
        bare = self.remote()
        self.grant("push", name="a-other", remotes={"origin": ["https://example.invalid/other.git"]})
        self.grant("push", name="b-this")
        self.assertEqual(backup.safe_remote(self.project, ["git", "push", "origin", "main"])["status"], "PREVIEW")
        (self.grants / "b-this.json").unlink()
        refused = backup.safe_remote(self.project, ["git", "push", "origin", "main"])
        self.assertEqual(refused["status"], "REFUSED")
        self.assertIn("example.invalid", refused["meaning"])
        self.assertTrue(bare.exists())

    def test_an_address_changed_during_the_scan_stops_the_push(self):
        # Codex review, 2026-12-15: the scan and the backup take time, and the address was checked only before them.
        bare = self.remote()
        other = self.project.parent / "other.git"
        subprocess.run(["git", "init", "-q", "--bare", str(other)], check=True)
        self.grant("push")
        git(self.project, "commit", "-q", "--allow-empty", "-m", "second")

        def scan(*args, **kwargs):
            git(self.project, "remote", "set-url", "origin", str(other))
            return {"verdict": "PASS", "summary": "", "findings": [], "tools": [{"tool": "gitleaks", "status": "ran"}]}
        with mock.patch("agf.gate.scan", scan):
            refused = backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)
        self.assertEqual(refused["status"], "REFUSED")
        self.assertNotEqual(subprocess.run(["git", "-C", str(other), "rev-parse", "--verify", "-q", "refs/heads/main"]).returncode, 0)

    def test_a_push_without_a_remote_name_is_judged_by_where_git_would_send_it(self):
        self.remote()
        git(self.project, "remote", "add", "other", str(self.project.parent / "other.git"))
        self.grant("push")
        git(self.project, "branch", "-q", "--set-upstream-to=origin/main")
        self.assertEqual(backup.safe_remote(self.project, ["git", "push"])["remote"], "origin")
        git(self.project, "config", "remote.pushDefault", "other")
        self.assertEqual(backup.safe_remote(self.project, ["git", "push"])["remote"], "other")
        git(self.project, "config", "branch.main.pushRemote", "origin")
        self.assertEqual(backup.safe_remote(self.project, ["git", "push"])["remote"], "origin")

    def test_safe_remote_does_not_push_when_the_scan_fails_or_does_not_run(self):
        bare = self.remote()
        self.grant("push")
        git(self.project, "commit", "-q", "--allow-empty", "-m", "second")
        for verdict, status in (("BLOCK", "ran"), ("WARNING", "not_available")):
            with self.subTest(verdict=verdict), self.scan(verdict, status):
                self.assertEqual(backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)["status"], "SCAN_FAILED")
        self.assertNotEqual(git(bare, "rev-parse", "main").strip(), git(self.project, "rev-parse", "HEAD").strip())

    def test_a_blocked_push_says_what_the_scan_found_without_the_value(self):
        # 2026-12-14: the refusal gave only a count; finding the file and line took a second scan.
        self.remote()
        self.grant("push")
        git(self.project, "commit", "-q", "--allow-empty", "-m", "second")
        found = {"tool": "gitleaks", "level": "BLOCK", "rule": "generic-api-key", "path": "docs/hashes.json", "line": 70,
                 "commit": "5d43ab0", "message": "possible secret (redacted)", "Secret": "the value"}
        answer = {"verdict": "BLOCK", "summary": "BLOCK", "findings": [found], "tools": [{"tool": "gitleaks", "status": "ran"}]}
        with mock.patch("agf.gate.scan", lambda *args, **kwargs: answer):
            refused = backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)
        self.assertEqual(refused["status"], "SCAN_FAILED")
        self.assertEqual(refused["findings"], [{"rule": "generic-api-key", "path": "docs/hashes.json", "line": 70, "commit": "5d43ab0"}])
        self.assertNotIn("the value", json.dumps(refused))
        self.assertIn("docs/details/delivery.md", refused["meaning"])
        answer = {"verdict": "WARNING", "summary": "WARNING", "findings": [],
                  "tools": [{"tool": "gitleaks", "status": "unavailable", "reason": "Docker is not running"}]}
        with mock.patch("agf.gate.scan", lambda *args, **kwargs: answer):
            refused = backup.safe_remote(self.project, ["git", "push", "origin", "main"], apply=True)
        self.assertEqual((refused["status"], refused["not_run"]), ("SCAN_FAILED", ["Docker is not running"]))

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

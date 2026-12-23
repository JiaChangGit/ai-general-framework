"""templates/land.sh: the user's own script merges and pushes the commits that were checked, and nothing else."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

TEMPLATE = Path(__file__).resolve().parents[1] / "templates/land.sh"


@unittest.skipIf(os.name == "nt", "a bash script")
class LandTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.project, self.remote = self.base / "my project", self.base / "remote.git"
        self.git(self.base, "init", "-q", "--bare", "-b", "main", str(self.remote))
        self.git(self.base, "init", "-q", "-b", "main", str(self.project))
        self.git(self.project, "remote", "add", "origin", str(self.remote))
        self.old = self.commit("first")
        self.git(self.project, "push", "-q", "origin", "main")
        self.git(self.project, "switch", "-q", "-c", "work")
        self.new = self.commit("second")
        self.git(self.project, "switch", "-q", "main")

    def git(self, folder, *arguments):
        return subprocess.run(["git", "-C", str(folder), "-c", "user.name=x", "-c", "user.email=x@example.com", *arguments],
                              capture_output=True, text=True, check=True).stdout.strip()

    def commit(self, text):
        (self.project / "file").write_text(text, encoding="utf-8")
        self.git(self.project, "add", "file")
        self.git(self.project, "commit", "-q", "-m", text)
        return self.git(self.project, "rev-parse", "HEAD")

    def run_list(self, *lines, show=False):
        script = self.base / "mine.sh"
        text = TEMPLATE.read_text(encoding="utf-8")
        self.assertTrue(text.endswith("\nsummary\n"))
        script.write_text(text.removesuffix("summary\n") + "\n".join(lines) + "\nsummary\n", encoding="utf-8")
        return subprocess.run(["bash", str(script), *(["--show"] if show else [])], capture_output=True, text=True)

    def heads(self):
        return self.git(self.project, "rev-parse", "main"), self.git(self.remote, "rev-parse", "main")

    def land(self, commit=None, push="push"):
        return f'land "Project" "{self.project}" work {(commit or self.new)[:7]} main {push}'

    def test_showing_changes_nothing(self):
        done = self.run_list(self.land(), 'after "Project" "Then" touch "' + str(self.base / "ran") + '"', show=True)
        self.assertEqual((done.returncode, self.heads()), (0, (self.old, self.old)))
        self.assertIn("merge --ff-only", done.stdout)
        self.assertFalse((self.base / "ran").exists())

    def test_the_checked_commit_is_merged_and_pushed_and_a_second_run_is_harmless(self):
        for _ in range(2):
            done = self.run_list(self.land(), 'after "Project" "Then" touch "' + str(self.base / "ran") + '"')
            self.assertEqual((done.returncode, self.heads()), (0, (self.new, self.new)), done.stdout + done.stderr)
        self.assertIn("之前已經合併過", done.stdout)
        self.assertTrue((self.base / "ran").exists())

    def test_without_push_nothing_leaves_the_computer(self):
        self.assertEqual(self.run_list(self.land(push="")).returncode, 0)
        self.assertEqual(self.heads(), (self.new, self.old))

    def test_a_branch_that_moved_is_left_alone_and_the_rest_goes_on(self):
        self.git(self.project, "switch", "-q", "work")
        later = self.commit("third, which nobody checked")
        self.git(self.project, "switch", "-q", "main")
        done = self.run_list(self.land(), 'after "Project" "Then" touch "' + str(self.base / "ran") + '"',
                             f'send "Release" "{self.project}" work {later[:7]} release')
        self.assertEqual((done.returncode, self.heads()), (1, (self.old, self.old)))
        self.assertIn("不是檢查過的", done.stdout)
        self.assertFalse((self.base / "ran").exists())
        self.assertEqual(self.git(self.remote, "rev-parse", "release"), later)

    def test_a_merge_that_is_not_a_fast_forward_is_not_pushed(self):
        mine = self.commit("something else on main")
        done = self.run_list(self.land())
        self.assertEqual((done.returncode, self.heads()), (1, (mine, self.old)))
        self.assertIn("合併沒有成功", done.stdout)

    def test_a_later_commit_on_the_main_branch_stays_here(self):  # Codex review, 2026-12-23
        self.assertEqual(self.run_list(self.land(push="")).returncode, 0)
        later = self.commit("mine, not checked")
        done = self.run_list(self.land())
        self.assertEqual((done.returncode, self.heads()), (0, (later, self.new)), done.stdout + done.stderr)

    def test_a_remote_that_is_already_further_is_fine(self):
        self.assertEqual(self.run_list(self.land()).returncode, 0)
        later = self.commit("pushed since")
        self.git(self.project, "push", "-q", "origin", "main")
        done = self.run_list(self.land())
        self.assertEqual((done.returncode, self.heads()), (0, (later, later)), done.stdout + done.stderr)
        self.assertIn("之前已經推送過", done.stdout)

    def test_a_folder_on_another_branch_is_skipped(self):
        self.git(self.project, "switch", "-q", "work")
        self.assertEqual(self.run_list(self.land()).returncode, 1)
        self.assertEqual(self.heads(), (self.old, self.old))


if __name__ == "__main__":
    unittest.main()

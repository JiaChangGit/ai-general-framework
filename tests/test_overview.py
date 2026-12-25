import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from agf import overview
from agf.common import AgfError


def git(folder, *arguments):
    names = {f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER") for what, value in (("NAME", "a"), ("EMAIL", "a@example.invalid"))}
    return subprocess.run(["git", "-C", str(folder), *arguments], check=True, capture_output=True, text=True, env={**os.environ, **names}).stdout


def commit(folder, name, text="x"):
    (Path(folder) / name).write_text(text, encoding="utf-8")
    git(folder, "add", name)
    git(folder, "commit", "-q", "-m", name)


class OverviewTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def project(self, name="one"):
        folder = self.root / name
        folder.mkdir()
        git(folder, "init", "-q", "-b", "main")
        commit(folder, "README.md")
        return folder

    def waiting(self, folder):
        return {item["kind"]: item for item in overview.look(folder)["waiting"]}

    def test_a_quiet_project_waits_for_nothing(self):
        self.assertEqual(overview.look(self.project())["waiting"], [])

    def test_a_finished_branch_comes_with_a_command_that_works(self):
        folder = self.project("two words")
        git(folder, "worktree", "add", "-q", "-b", "work", str(self.root / "elsewhere"))
        commit(self.root / "elsewhere", "new.txt")
        item = self.waiting(folder)["merge"]
        self.assertIn("work", item["what"])
        if os.name == "posix":
            subprocess.run(["sh", "-c", item["command"]], check=True, capture_output=True, cwd="/")
            self.assertTrue((folder / "new.txt").is_file())
            self.assertNotIn("merge", self.waiting(folder))

    def test_a_branch_with_the_name_of_an_option_is_still_a_branch(self):
        folder = self.project()
        git(folder, "worktree", "add", "-q", "--detach", str(self.root / "elsewhere"))
        commit(self.root / "elsewhere", "new.txt")
        git(folder, "update-ref", "refs/heads/--abort", git(self.root / "elsewhere", "rev-parse", "HEAD").strip())
        git(self.root / "elsewhere", "symbolic-ref", "HEAD", "refs/heads/--abort")
        self.assertTrue(self.waiting(folder)["merge"]["command"].endswith("merge --ff-only refs/heads/--abort"))

    def test_a_branch_that_nobody_has_open_or_that_went_its_own_way_gets_no_command(self):
        folder = self.project()
        git(folder, "branch", "private")
        git(folder, "worktree", "add", "-q", "-b", "apart", str(self.root / "elsewhere"))
        commit(self.root / "elsewhere", "new.txt")
        git(folder, "switch", "-q", "private")
        commit(folder, "secret.txt")
        git(folder, "switch", "-q", "main")
        commit(folder, "other.txt")
        state = overview.look(folder)
        self.assertNotIn("merge", {item["kind"] for item in state["waiting"]})
        self.assertEqual(state["other_branches_with_own_commits"], ["apart", "private"])

    def test_the_remote_is_counted_but_no_push_is_offered(self):
        folder = self.project()
        git(self.root, "init", "-q", "--bare", "remote")
        git(folder, "remote", "add", "origin", str(self.root / "remote"))
        git(folder, "push", "-q", "-u", "origin", "main")
        commit(folder, "later.txt")
        found = self.waiting(folder)
        self.assertEqual(set(found), {"push", "licence"})
        self.assertNotIn("command", found["push"])
        commit(folder, "LICENSE")
        self.assertEqual(set(self.waiting(folder)), {"push"})

    def test_open_work_is_counted_without_touching_the_index(self):
        folder = self.project()
        (folder / "README.md").write_text("changed", encoding="utf-8")
        before = (folder / ".git/index").stat().st_mtime_ns
        self.assertTrue(self.waiting(folder)["uncommitted"]["what"].endswith(": 1"))
        self.assertEqual((folder / ".git/index").stat().st_mtime_ns, before)

    def test_only_a_project_with_the_framework_is_told_about_its_rules(self):
        folder = self.project()
        self.assertNotIn("rules", self.waiting(folder))
        with mock.patch.object(overview.install, "reminder", return_value="a newer one"):
            self.assertEqual(self.waiting(folder)["rules"]["what"], "a newer one")

    def test_a_folder_of_projects_lists_each_once_and_an_empty_one_too(self):
        folder = self.project()
        git(folder, "worktree", "add", "-q", "-b", "work", str(self.root / "linked"))
        (self.root / "new").mkdir()
        git(self.root / "new", "init", "-q", "-b", "main")
        (self.root / "notes").mkdir()
        result = overview.overview([self.root, folder])
        self.assertEqual([project["project"] for project in result["projects"]], ["one", "new"])
        self.assertTrue(result["projects"][1]["empty"])
        with self.assertRaises(AgfError):
            overview.overview([self.root / "missing"])

    def test_the_end_of_an_open_grant_is_shown(self):
        ends = time.time() + 3600
        with mock.patch.object(overview.grants, "matching", side_effect=lambda repo, kind: [{"expires_at": ends}] if kind == "push" else []):
            self.assertEqual(list(overview.look(self.project())["grants_until"]), ["push"])

    def test_a_project_without_agf_is_named(self):
        repo = self.project()
        value = overview.overview([repo])
        self.assertEqual(value["without_agf"], [repo.name])
        self.assertTrue(any("agf install FOLDER" in row for row in overview._view(value)))
        (repo / ".agf").mkdir()
        (repo / ".agf/manifest.json").write_text("{}", encoding="utf-8")
        self.assertNotIn("without_agf", overview.overview([repo]))

    def test_the_command_line_prints_json(self):
        done = subprocess.run([sys.executable, "-B", "scripts/agf.py", "overview", str(self.project())],
                              capture_output=True, text=True, encoding="utf-8", cwd=Path(__file__).resolve().parents[1])
        self.assertEqual((json.loads(done.stdout)["command"], done.returncode), ("start", 0))


if __name__ == "__main__":
    unittest.main()

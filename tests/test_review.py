"""agf ask review: the reviewer gets a clean copy, and only an answer that rests on commands counts as a review."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from agf import review
from agf.common import AgfError

INTENT = "1. app.py: add() returns the sum of two numbers. Look at negative numbers and at text."
FAKE = """#!{python}
import json, os, pathlib, subprocess, sys, time
work = pathlib.Path.cwd()
prompt = sys.stdin.buffer.read().decode()
seen = {{"argv": sys.argv[1:], "cwd": str(work), "prompt": prompt, "files": sorted(p.name for p in work.iterdir()), "tmp": os.environ["TMPDIR"],
         "environment": sorted(os.environ), "head": subprocess.run(["git", "log", "-1", "--format=%s"], capture_output=True, text=True).stdout.strip(),
         "history": subprocess.run(["git", "log", "--all", "--format=%s"], capture_output=True, text=True).stdout.split("\\n"),
         "diff": subprocess.run(["git", "diff", "--name-only", prompt.split("git diff ")[1].split("`")[0]], capture_output=True, text=True).stdout,
         "everything": subprocess.run(["git", "log", "--all", "--format=%an %ae %cn %ce %B"], capture_output=True, text=True).stdout,
         "remotes": subprocess.run(["git", "remote"], capture_output=True, text=True).stdout}}
pathlib.Path({record!r}).write_text(json.dumps(seen))
(work / "app.py").write_text("changed by the reviewer")
pathlib.Path(os.environ["TMPDIR"], "x").write_text("a temporary folder that works")
for event in json.loads({events!r}):
    print(json.dumps(event).replace("WORK", str(work)), flush=True)
time.sleep({sleep})
sys.exit({code})
"""


def command(text):
    return {"type": "item.completed", "item": {"type": "command_execution", "command": text, "exit_code": 1}}


ANSWER = {"type": "item.completed", "item": {"type": "agent_message", "text": "One defect: add('a', 1)."}}
DONE = {"type": "turn.completed", "usage": {"input_tokens": 5}}


class ReviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.repo = self.base / "project"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit("removed later", **{"app.py": "OLD_KEY = 'gone'\n"})
        self.commit("first", **{"app.py": "def add(a, b):\n    return a\n", ".gitignore": ".env\n"})
        self.commit("second", **{"app.py": "def add(a, b):\n    return a + b\n"})
        (self.repo / ".env").write_text("TOKEN=only here\n", encoding="utf-8")
        (self.base / "intent.md").write_text(INTENT, encoding="utf-8")

    def git(self, *arguments):
        return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", *arguments],
                              check=True, capture_output=True, text=True).stdout

    def commit(self, message, **files):
        for name, text in files.items():
            (self.repo / name).write_text(text, encoding="utf-8")
        self.git("add", "-f", "--", *files)
        self.git("commit", "-q", "-m", message)

    def ask(self, events=(), code=0, sleep=0, **options):
        fake = self.base / "codex"
        fake.write_text(FAKE.format(python=sys.executable, record=str(self.base / "seen.json"), events=json.dumps(list(events)), code=code, sleep=sleep), encoding="utf-8")
        fake.chmod(0o755)
        args = argparse.Namespace(**{"repo": str(self.repo), "base": "HEAD~1", "head": "HEAD", "intent_file": str(self.base / "intent.md"), "looked_at": [], "looked_at_unchanged": False,
                                     "model": None, "effort": "high", "timeout": 60, "out": None, "dry_run": False, **options})
        with mock.patch.dict(os.environ, {"AGF_CODEX": str(fake), "SOME_KEY": "x", "GIT_DIR": "/nowhere"}):
            return review.review(args)

    @unittest.skipIf(os.name == "nt", "the fake codex is a POSIX script")
    def test_the_reviewer_reads_a_clean_copy_and_cannot_change_the_project(self):
        self.git("branch", "other", "HEAD~2")
        (self.repo / "app.py").write_text("not committed\n", encoding="utf-8")
        result = self.ask([command("git diff"), command("cat WORK/app.py /etc/hosts ~/.ssh/config $HOME/notes /tmp/x ../../up ..\\win sub/../app.py && sed -n '/^def /p' HEAD~1:a/b"), command("/bin/sh /no-such/y"), ANSWER, DONE], out=str(self.base / "answer.md"))
        seen = json.loads((self.base / "seen.json").read_text(encoding="utf-8"))
        self.assertEqual((result["status"], result["_exit_code"], result["commands"], result["problems"]), ("REVIEWED", 0, 3, []))
        self.assertEqual(result["outside"], ["$HOME/notes", "../../up", "..\\win", "/etc/hosts", "/tmp/x", "~/.ssh/config"], "not its own copy, programs or patterns")
        self.assertEqual((self.base / "answer.md").read_text(encoding="utf-8"), "One defect: add('a', 1).\n")
        self.assertEqual((seen["files"], seen["head"], seen["remotes"]), ([".git", ".gitignore", "app.py"], "second", ""), "no ignored file, no way back")
        self.assertEqual([line for line in seen["history"] if line], ["second", "first"], "older history and other branches stay here")
        self.assertNotIn("fixture", seen["everything"], "nobody's name or address")
        self.assertIn(f"Number in the project: {result['head']}", seen["everything"])
        self.assertEqual((self.repo / "app.py").read_text(encoding="utf-8"), "not committed\n")
        self.assertEqual(result["uncommitted_not_reviewed"], 1)
        self.assertNotIn("SOME_KEY", seen["environment"])
        self.assertFalse(Path(seen["cwd"]).exists(), "the copy is gone afterwards")
        self.assertIn(INTENT, seen["prompt"])
        self.assertRegex(seen["prompt"], r"git diff [0-9a-f]{12}\.\.[0-9a-f]{12}`")
        self.assertIn("app.py", seen["diff"], "the numbers in the prompt exist in the copy")
        self.assertEqual(seen["argv"][seen["argv"].index("--sandbox") + 1], "workspace-write")
        self.assertIn("sandbox_workspace_write.network_access=false", seen["argv"])
        self.assertNotIn("-m", seen["argv"])

    @unittest.skipIf(os.name == "nt", "the fake codex is a POSIX script")
    def test_an_empty_or_failed_run_is_not_a_review(self):
        failed = {"type": "turn.failed", "error": {"message": "usage limit"}}
        for events, options, reason in (([ANSWER, DONE], {}, "opened nothing"), ([failed, command("git diff"), ANSWER], {}, "usage limit"), ([command("git diff"), ANSWER], {}, "did not complete"), ([command("git diff"), DONE], {}, "no answer"),
                                        ([command("git diff"), ANSWER], {"code": 1}, "exit code 1"), ([command("git diff"), ANSWER], {"sleep": 30, "timeout": 2}, "ran out"),
                                        ([failed], {"code": 1}, "usage limit")):
            with self.subTest(reason=reason):
                result = self.ask(events, **options)
                self.assertEqual((result["status"], result["_exit_code"]), ("NOT_A_REVIEW", 1))
                self.assertIn(reason, " ".join(result["problems"]))
        twice = self.ask([{"type": "error", "message": "usage limit"}, failed], code=1)
        self.assertEqual(twice["problems"][:2], ["usage limit", "codex ended with exit code 1"], "the reason comes first, and once")

    def test_nothing_private_goes_out(self):
        (self.base / "seen.json").unlink(missing_ok=True)
        token = "ghp_" + "a1B2" * 9
        self.commit("third", **{"settings.py": f"TOKEN = '{token}'\n"})
        result = self.ask()
        self.assertEqual((result["status"], result["_exit_code"], [item["file"] for item in result["blocked"]]), ("BLOCKED", 5, ["settings.py"]))
        self.assertEqual(result["blocked"][0]["lines"], [1])
        self.assertEqual(self.ask(looked_at=["settings.py"], dry_run=True)["status"], "DRY_RUN")
        self.commit("fourth", **{".env": "TOKEN=x\n"})
        self.commit("fifth", **{"app.py": "x = 1\n"})
        self.assertEqual([item["file"] for item in self.ask(looked_at_unchanged=True)["blocked"]], [".env"], "a file with such a name anywhere in the commit")
        (self.base / "intent.md").write_text(INTENT + token, encoding="utf-8")
        self.assertIn(str(self.base / "intent.md"), [item["file"] for item in self.ask()["blocked"]])
        self.assertFalse((self.base / "seen.json").exists(), "Codex was never started")

    def test_an_address_does_not_hide_the_lines_of_a_key(self):  # the person looks at the lines that are named, and may then let the file go
        self.commit("third", **{"notes.yaml": "owner: someone.real@mail.example.tw\nx: 1\napi_key:\n  " + "a1B2" * 9 + "\n"})
        self.assertEqual([(item["file"], item["lines"]) for item in self.ask()["blocked"]], [("notes.yaml", [1, 3, 4])])

    def test_what_a_later_commit_deleted_is_still_found(self):
        base = self.git("rev-parse", "HEAD").strip()
        self.commit("oops", **{"id_rsa": "x\n", "notes.md": "call +886912345678\n"})
        self.git("rm", "-q", "id_rsa", "notes.md")
        self.git("commit", "-q", "-m", "gone")
        self.commit("later", **{"app.py": "x = 2\n"})
        self.assertEqual([item["file"] for item in self.ask(base=base)["blocked"]], ["id_rsa", "notes.md"])
        self.assertEqual(self.ask(base="HEAD~1", dry_run=True)["status"], "DRY_RUN", "those commits are older than the copy")

    def test_a_file_nobody_changed_is_looked_at_once(self):
        self.commit("contact", **{"contact.md": "someone.real@mail.example.tw\n"})
        self.commit("later", **{"app.py": "x = 2\n"})
        blocked = self.ask()["blocked"]
        self.assertEqual([(item["file"], item["lines"]) for item in blocked], [("contact.md", [1])])
        self.assertIn("--looked-at-unchanged", blocked[0]["reason"])
        self.assertEqual(self.ask(looked_at_unchanged=True, dry_run=True)["status"], "DRY_RUN")
        self.commit("again", **{"contact.md": "someone.real@mail.example.tw!\n"})
        self.assertEqual([item["file"] for item in self.ask(looked_at_unchanged=True)["blocked"]], ["contact.md"], "a changed file is looked at by itself")

    def test_a_project_with_sha256_and_awkward_files(self):
        repo = self.base / "new"
        subprocess.run(["git", "init", "-q", "--object-format=sha256", str(repo)], check=True, capture_output=True)
        with mock.patch.object(self, "repo", repo):
            self.commit("first", **{"a.txt": "1\n"})
            self.commit("second", **{"-rf": "2\n", "名 稱.txt": "三\n", "empty": ""})
            self.git("commit", "-q", "--allow-empty", "--allow-empty-message", "-m", "")
            result = self.ask(repo=str(repo), base="HEAD~2", dry_run=True)
        self.assertEqual((result["status"], len(result["commits"])), ("DRY_RUN", 2))

    def test_a_message_with_a_key_stops_and_its_addresses_are_left_out(self):
        self.commit("fix\n\nCo-Authored-By: Some Body <some.body@mail.example.tw>\nask other@mail.example.tw", **{"app.py": "x = 3\n"})
        taken, commits = self.repo, [self.git("rev-parse", name).strip() for name in ("HEAD~1", "HEAD")]
        made = review._without_authors(taken, commits)
        text = self.git("show", "-s", "--format=%B%an%ae%cn%ce", made[commits[1]])
        self.assertNotIn("Body", text)
        self.assertNotIn("mail.example", text)
        self.assertEqual(self.git("rev-parse", f"{made[commits[1]]}^{{tree}}"), self.git("rev-parse", "HEAD^{tree}"))
        self.commit("key ghp_" + "a1B2" * 9, **{"app.py": "x = 4\n"})
        self.assertIn("message", self.ask()["blocked"][0]["reason"])

    def test_merges_shallow_projects_and_linked_worktrees(self):
        base = self.git("rev-parse", "HEAD").strip()
        self.git("checkout", "-q", "-b", "side", "HEAD~1")
        self.commit("side work", **{"side.py": "y = 1\n"})
        self.git("checkout", "-q", "main")
        self.commit("main work", **{"app.py": "x = 5\n"})
        self.git("merge", "-q", "--no-ff", "-m", "merge side", "side")
        self.git("worktree", "add", "-q", str(self.base / "linked"), "side")
        subprocess.run(["git", "clone", "-q", "--depth", "3", f"file://{self.repo.as_posix()}", str(self.base / "shallow")], check=True, capture_output=True)
        for repo, start in ((self.repo, base), (self.base / "shallow", base), (self.base / "linked", "HEAD~1")):
            with self.subTest(repo=repo.name):
                result = self.ask(repo=str(repo), base=start, dry_run=True)
                self.assertEqual(result["status"], "DRY_RUN", result)
                # A shallow project no longer knows that "first" came before base, so it counts one more.
                self.assertEqual(len(result["commits"]), {"linked": 1, "shallow": 4}.get(repo.name, 3))

    def test_a_changed_submodule_is_named(self):
        head = self.git("rev-parse", "HEAD").strip()
        self.git("update-index", "--add", "--cacheinfo", f"160000,{head},vendor")
        self.git("commit", "-q", "-m", "vendor")
        self.assertEqual(self.ask(dry_run=True)["submodules_not_reviewed"], ["vendor"])


    def test_the_data_mode_of_the_project_decides(self):
        (self.repo / ".agf").mkdir()
        for mode, status in (("commercial", "BLOCKED"), ("off", "BLOCKED"), ("personal", "DRY_RUN")):
            (self.repo / ".agf/manifest.json").write_text(json.dumps({"data_mode": mode}), encoding="utf-8")
            with self.subTest(mode=mode):
                self.assertEqual(self.ask(dry_run=True)["status"], status)

    def test_a_wrong_request_stops_before_anything_is_sent(self):
        for options, message in (({"base": "HEAD", "head": "HEAD~1"}, "earlier commit"), ({"base": "HEAD"}, "earlier commit"), ({"base": "nowhere"}, "git rev-parse"),
                                 ({"base": "--all"}, "git rev-parse"), ({"intent_file": str(self.base / "none.md")}, "Cannot read")):
            with self.subTest(options=options), self.assertRaisesRegex(AgfError, message):
                self.ask(**options)
        (self.base / "intent.md").write_text("look at it", encoding="utf-8")
        with self.assertRaisesRegex(AgfError, "intent-file"):
            self.ask()

    def test_without_the_cli_it_says_so(self):
        with mock.patch.object(review.ask, "codex_cli", return_value=(None, "not here")):
            self.assertEqual((self.ask()["status"], self.ask()["_exit_code"]), ("UNAVAILABLE", 3))


if __name__ == "__main__":
    unittest.main()

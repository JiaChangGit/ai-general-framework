import argparse
import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest import mock

from agf import backup, commands, connect, grants, leave, lessons, manage, profiles
from agf.common import AgfError
from tests.support import isolate_user_settings

ROOT = Path(__file__).resolve().parent.parent


class LeaveTests(unittest.TestCase):
    """Taking AGF off a whole computer: a pretended one, in a temporary folder."""

    def setUp(self):
        self.home = isolate_user_settings(self)
        share, state = self.home / ".local/share/agf", self.home / ".local/state/agf"
        clean = {name: "" for name in (*leave.AI_SIGNS, "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME")}
        for patch in (mock.patch.dict(os.environ, {**clean, "XDG_CONFIG_HOME": str(self.home / ".config"), "APPDATA": str(self.home / ".config")}),
                      mock.patch.object(backup, "BACKUPS", share / "backups"), mock.patch.object(lessons, "STORE", share / "lessons"),
                      mock.patch.object(grants, "STATE", state), mock.patch.object(leave.recall, "caller", lambda: "unknown"),
                      mock.patch.object(connect, "hosts", lambda: []), mock.patch.object(leave.shutil, "which", lambda name: None)):
            patch.start()
            self.addCleanup(patch.stop)
        self.real_delete = real = leave._delete

        def only_here(folder):  # never the developer's own backups, whatever a later change forgets to patch
            if self.home not in Path(folder).resolve().parents:
                raise SystemExit(f"a test wanted to delete {folder}")
            real(folder)
        patch = mock.patch.object(leave, "_delete", only_here)
        patch.start()
        self.addCleanup(patch.stop)
        for name, text in {".local/share/agf/tools/d2-1/bin/d2": "x", ".local/share/agf/backups/20260101/manifest.json": "{}", ".local/share/agf/lessons/a.json": "{}",
                           ".local/state/agf/alerts.json": "{}", ".cache/agf/recall/i.db": "x", ".config/ai-general-framework/profile.json": '{"version": 1}',
                           ".config/agf/keys.env": "K=1", ".config/other/mine.txt": "mine", ".local/share/agf-other/mine.txt": "mine"}.items():
            path = self.home / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def project(self, name="work/one", ai_traces=None):
        root = self.home / name
        root.mkdir(parents=True, exist_ok=True)
        (root / "main.py").write_text("print(1)\n", encoding="utf-8")
        args = argparse.Namespace(target=str(root), source=str(ROOT), host=["claude"], skill=None, tools=None, module=None, accept_warn=None, apply=True, data_mode=None, ai_traces=ai_traces, operation="install")
        self.assertTrue(manage.project(args)["applied"])
        (root / ".agf/steps.jsonl").write_text("{}\n", encoding="utf-8")
        return root

    def run_it(self, answers=None, target=".", **more):
        args = argparse.Namespace(computer=True, target=target, operation="uninstall", apply=False, records=None, as_json=False)
        vars(args).update(more)
        terminal = answers is not None
        with mock.patch.object(leave.sys, "stdin", mock.Mock(isatty=lambda: terminal)), mock.patch.object(leave.sys, "stdout", mock.Mock(isatty=lambda: terminal)), \
                mock.patch("builtins.input", side_effect=answers or []), mock.patch("builtins.print"):
            return manage.project(args)

    def there(self, *names):
        return [name for name in names if (self.home / name).exists()]

    FETCHED = (".local/share/agf/tools", ".local/state/agf", ".cache/agf")
    RECORDS = (".local/share/agf/backups", ".local/share/agf/lessons", ".config/ai-general-framework")
    NEVER = (".config/agf/keys.env", ".config/other/mine.txt", ".local/share/agf-other/mine.txt")

    def test_enter_keeps_everything(self):
        root = self.project()
        self.assertEqual(self.run_it([""])["status"], "KEPT")
        self.assertTrue((root / manage.MANIFEST).is_file())
        self.assertEqual(self.there(*self.FETCHED, *self.RECORDS), [*self.FETCHED, *self.RECORDS])

    def test_yes_and_enter_removes_agf_and_keeps_what_the_person_wrote(self):
        roots = [self.project(), self.project("work/deep/two")]
        value = self.run_it(["y", ""])
        self.assertEqual((value["status"], value["failed"]), ("UNINSTALLED", []))
        for root in roots:
            self.assertFalse((root / manage.MANIFEST).exists())
            self.assertEqual((root / "main.py").read_text(encoding="utf-8"), "print(1)\n")
            self.assertTrue((root / ".agf/steps.jsonl").is_file())
            self.assertIn(str(root / ".agf/steps.jsonl"), value["kept"])
        self.assertEqual(self.there(*self.FETCHED), [])
        self.assertEqual(self.there(*self.RECORDS, *self.NEVER), [*self.RECORDS, *self.NEVER])
        said = "\n".join(value["rows"] + value["next_steps"])
        self.assertIn(str(self.home / ".config/agf"), said)
        self.assertNotIn("K=1", said)
        self.assertIn(str(manage.SOURCE), said)

    def test_a_no_deletes_the_records_too_and_nothing_else(self):
        root = self.project()
        (root.parent / ".git").mkdir()  # an empty one, as the sandbox of Codex leaves behind
        value = self.run_it(["y", "n"])
        self.assertEqual(value["failed"], [])
        self.assertEqual(self.there(*self.FETCHED, *self.RECORDS, ".local/share/agf"), [])
        self.assertEqual(self.there(*self.NEVER), list(self.NEVER))
        self.assertEqual([item.name for item in root.iterdir()], ["main.py"])

    def test_the_hand_off_goes_with_the_records_unless_the_project_keeps_it_in_git(self):
        from agf import steps
        for tracked in (False, True):
            root = self.project(f"work/{tracked}")
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            steps.record(root, ["did it"], [], ["go on"])
            page = root / ".ai/HANDOFF.md"
            self.assertTrue(page.is_file())
            if tracked:
                subprocess.run(["git", "-C", str(root), "add", "-f", ".ai/HANDOFF.md"], check=True)
            value = self.run_it(["y", "n"])
            self.assertEqual(value["failed"], [])
            self.assertEqual(page.is_file(), tracked)  # one in Git is a document of the project
            self.assertFalse((root / ".agf").exists(), sorted((root / ".agf").rglob("*")) if (root / ".agf").exists() else "")

    def test_it_says_when_git_begins_to_see_the_records(self):
        root = self.home / "work/seen"
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        self.project("work/seen", ai_traces="exclude")
        value = self.run_it(["y", ""])
        self.assertIn(f"{root} 的 Git 現在看得到", "\n".join(value["rows"]))

    def test_the_guard_of_a_tool_that_is_no_command_goes_too(self):
        settings = self.home / ".claude/settings.json"
        settings.parent.mkdir()
        settings.write_text('{"model": "opus"}', encoding="utf-8")
        self.assertIn(connect.connect("claude")["state"], ("connected", "broken"))  # broken: this test hides every program
        self.assertIn("claude-guard-hook.py", settings.read_text(encoding="utf-8"))
        value = self.run_it(["y", "n"])  # connect.hosts() finds nothing here
        self.assertEqual((value["status"], value["failed"]), ("UNINSTALLED", []))
        self.assertEqual(json.loads(settings.read_text(encoding="utf-8")), {"model": "opus"})

    def test_only_the_part_of_agf_leaves_settings_that_the_person_changed(self):
        root = self.project()
        path = root / ".claude/settings.json"
        mine = {"type": "command", "command": "echo mine"}
        value = json.loads(path.read_text(encoding="utf-8"))
        value["permissions"] = {"allow": [], "deny": ["Read(x)"]}
        value["hooks"]["Stop"].append({"hooks": [mine]})
        path.write_text(json.dumps(value), encoding="utf-8")
        said = self.run_it(["y", ""])
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"permissions": {"allow": [], "deny": ["Read(x)"]}, "hooks": {"Stop": [{"hooks": [mine]}]}})
        self.assertIn(f"{path} 裡 AGF 那一段", said["removed"])

    def test_the_language_of_the_answer_does_not_change_on_the_way(self):
        with mock.patch.dict(os.environ, {"LANG": "C", "LC_ALL": "", "LC_MESSAGES": ""}):
            del os.environ["AGF_LANG"]
            commands.remember_language("zh")
            self.assertIn("移除好了", self.run_it(["y", "n"])["summary"])

    # The review of 2026-12-27 reproduced what the next tests look for.
    def test_only_a_clear_no_deletes_the_records(self):
        for answer in ("ye", "keep", "好的", "ok", "ｙ", "留著", "?", "nope maybe"):
            self.assertTrue(self.run_it(["y", answer])["applied"])
            self.assertEqual(self.there(*self.RECORDS), list(self.RECORDS), answer)
        self.assertEqual(self.run_it(["maybe"])["status"], "KEPT")
        self.run_it(["Ｙ", "Ｎ"])
        self.assertEqual(self.there(*self.RECORDS), [])

    def test_a_relative_setting_never_points_at_a_folder_of_somebody(self):
        mine = self.home / "here/ai-general-framework"
        mine.mkdir(parents=True)
        (mine / "a").write_text("mine", encoding="utf-8")
        before = os.getcwd()
        self.addCleanup(os.chdir, before)
        os.chdir(mine.parent)
        for value in ("", "relative"):
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": value, "APPDATA": value, "XDG_CACHE_HOME": value}):
                self.assertTrue(profiles.user_path().is_absolute())
                self.run_it(["y", "n"])
            self.assertTrue((mine / "a").is_file())
        for folder in (Path("ai-general-framework"), mine, self.home / "x/tools"):
            with self.assertRaises(AgfError):
                self.real_delete(folder)

    def test_the_folder_of_agf_is_not_to_be_deleted_while_a_guard_still_needs_it(self):
        settings = self.home / ".claude/settings.json"
        settings.parent.mkdir()
        settings.write_text("{}", encoding="utf-8")
        connect.connect("claude")
        with mock.patch.object(connect, "_save", side_effect=PermissionError("read-only")):
            value = self.run_it(["y", "n"])
        said = " ".join(value["next_steps"])
        self.assertEqual(value["status"], "PARTLY")
        self.assertIn(str(settings), said)
        self.assertNotIn("rm -rf", said)
        self.assertEqual(self.there(".local/share/agf/backups"), [".local/share/agf/backups"])
        self.assertEqual(self.run_it(["y", "n"])["status"], "UNINSTALLED")

    def test_a_guard_in_the_settings_of_one_folder_is_found(self):
        path = self.home / "work/.claude/settings.json"
        path.parent.mkdir(parents=True)
        guard = {"type": "command", "command": "python3 /x/templates/claude-guard-hook.py"}
        path.write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [guard]}]}, "model": "opus"}), encoding="utf-8")
        broken = self.home / "other/.claude/settings.local.json"
        broken.parent.mkdir(parents=True)
        broken.write_text("{ // mine\n" + json.dumps(guard) + "}", encoding="utf-8")
        value = self.run_it(["y", ""])
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"model": "opus"})
        self.assertIn(str(broken), " ".join(value["failed"]))
        self.assertIn(str(broken), " ".join(value["next_steps"]))

    def test_git_that_refuses_to_look_deletes_nothing(self):
        root = self.project()
        (root / ".git").mkdir()
        (root / ".git/HEAD").write_text("damaged", encoding="utf-8")  # Git answers 128: not a repository it can read
        value = self.run_it(["y", "n"])
        self.assertTrue((root / ".agf/steps.jsonl").is_file())
        self.assertIn(str(root / ".agf/steps.jsonl"), value["kept"])

    def test_a_file_of_the_person_beside_the_records_stays_and_is_named(self):
        root = self.project()
        (root / ".agf/my-own-notes.md").write_text("mine", encoding="utf-8")
        value = self.run_it(["y", "n"])
        self.assertEqual([path.name for path in (root / ".agf").iterdir()], ["my-own-notes.md"])
        self.assertIn(str(root / ".agf/my-own-notes.md"), value["kept"])

    def test_the_list_names_the_records_of_each_project_and_what_will_happen_to_them(self):
        root = self.project()
        rows = "\n".join(self.run_it()["rows"])
        self.assertIn(str(root / ".agf/steps.jsonl"), rows)
        self.assertIn("會先問你要不要留", rows)
        self.assertIn("家目錄往下", rows)
        rows = "\n".join(self.run_it(records="delete")["rows"])
        self.assertIn("也會刪掉", rows)
        self.assertNotIn("會先問你", rows)

    def test_what_only_the_folder_of_agf_holds_is_named_before_it_goes(self):
        source = self.home / "agf-source"
        git = lambda *words: subprocess.run(["git", "-C", str(source), "-c", "user.name=a", "-c", "user.email=a@example.com", *words], check=True, capture_output=True)
        subprocess.run(["git", "init", "-q", str(source)], check=True)
        (source / ".gitignore").write_text(".tools/\nHANDOFF.md\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", "one")
        with mock.patch.object(manage, "SOURCE", source):
            self.assertIn("commit", " ".join(leave._own_folder([])))
            git("update-ref", "refs/remotes/origin/main", "HEAD")
            (source / ".tools").mkdir()
            (source / ".tools/uv").write_text("x", encoding="utf-8")
            self.assertRegex(" ".join(leave._own_folder([])), "rm -rf|Remove-Item")
            (source / "HANDOFF.md").write_text("mine", encoding="utf-8")
            said = " ".join(leave._own_folder([]))
            self.assertIn("HANDOFF.md", said)
            self.assertNotRegex(said, "rm -rf|Remove-Item")

    def test_nothing_but_the_hooks_of_agf_leaves_a_settings_file(self):
        hook = {"type": "command", "command": "python3 C:\\\\agf\\\\templates\\\\step-hook.py"}
        mine = {"statusLine": None, "env": {"HTTP_PROXY": None}, "permissions": {"allow": ["Bash(python3 -m pytest templates/step-hook.py:*)"], "deny": []},
                "hooks": {"Stop": [], "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo"}, {"type": "command", "command": "python3 templates/step-hook.py"}]}]}}  # the second is a program of their own (review 2026-12-27)
        data = json.loads(json.dumps(mine))
        data["hooks"]["PreToolUse"][0]["hooks"].append(hook)
        data["hooks"]["SessionStart"] = [{"hooks": [hook]}]
        path = self.home / "settings.json"
        path.write_bytes(b"\xef\xbb\xbf" + json.dumps(data).encode())  # PowerShell writes this mark
        self.assertTrue(leave._disconnect(path))
        self.assertEqual(json.loads(path.read_text(encoding="utf-8-sig")), mine)
        self.assertFalse(leave._disconnect(path))

    @unittest.skipIf(os.name == "nt" or os.name == "posix" and os.geteuid() == 0, "needs a folder that cannot be written")
    def test_a_project_that_half_failed_can_be_finished_later(self):
        root = self.project()
        path = root / ".claude/settings.json"
        value = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({**value, "model": "opus"}), encoding="utf-8")
        path.chmod(0o444)
        first = self.run_it(["y", "n"])
        self.assertIn(str(path), " ".join(first["failed"]))
        self.assertFalse((root / ".agf/steps.jsonl").exists())
        self.assertEqual(self.there(".local/share/agf/backups"), [".local/share/agf/backups"])
        path.chmod(0o644)
        self.assertEqual(self.run_it(["y", "n"])["failed"], [])
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"model": "opus"})

    def test_a_file_the_person_changed_stays_and_is_named(self):
        root = self.project()
        changed = next(path for path in sorted((root / ".agf/managed").rglob("*.md")))
        changed.write_text("mine", encoding="utf-8")
        value = self.run_it(["y", "n"])
        self.assertTrue(changed.is_file())
        self.assertIn(str(changed), "\n".join(value["kept"]))

    def test_without_a_person_it_only_lists_unless_it_is_told_to(self):
        value = self.run_it()
        self.assertEqual((value["status"], value["applied"]), ("PREVIEW", False))
        self.assertEqual(self.there(*self.FETCHED), list(self.FETCHED))
        self.assertEqual(self.run_it(apply=True)["status"], "UNINSTALLED")
        self.assertEqual(self.there(*self.FETCHED, *self.RECORDS), list(self.RECORDS))

    def test_an_ai_can_only_list(self):
        for sign in ({"CLAUDECODE": "1"}, {}):
            with mock.patch.dict(os.environ, sign), mock.patch.object(leave.recall, "caller", lambda: "unknown" if sign else "codex"):
                value = self.run_it(["y", "n"], apply=True, records="delete")
            self.assertEqual((value["status"], value["_exit_code"]), ("PREVIEW", 2))
        self.assertEqual(self.there(*self.FETCHED, *self.RECORDS), [*self.FETCHED, *self.RECORDS])

    def test_what_fails_is_named_and_the_rest_goes_on(self):
        self.project()
        with mock.patch.object(connect, "each", lambda *_: [{"tool": "Claude Code", "state": "failed", "why": "no access"}]):
            value = self.run_it(["y", ""])
        self.assertEqual((value["status"], value["_exit_code"], value["failed"]), ("PARTLY", 1, ["Claude Code: no access"]))
        self.assertEqual(self.there(*self.FETCHED), [])

    @unittest.skipIf(os.name == "nt", "links need rights on Windows")
    def test_a_link_is_not_followed(self):
        other = self.home / "precious"
        other.mkdir()
        (other / "a").write_text("a", encoding="utf-8")
        cache = self.home / ".cache/agf"
        leave.shutil.rmtree(cache)
        cache.symlink_to(other)
        value = self.run_it(["y", "n"])
        self.assertEqual(len(value["failed"]), 1)
        self.assertTrue((other / "a").is_file())

    def test_a_second_time_finds_nothing(self):
        self.run_it(["y", "n"])
        value = self.run_it(["y"])
        self.assertEqual((value["status"], value["removed"], value["failed"]), ("UNINSTALLED", [], []))

    def test_a_project_elsewhere_is_named_by_hand(self):
        with mock.patch.object(leave, "DEPTH", 0):
            root = self.project()
            self.assertEqual(leave.search()["projects"], [])
            self.run_it(["y", ""], target=str(root))
        self.assertFalse((root / manage.MANIFEST).exists())


if __name__ == "__main__":
    unittest.main()

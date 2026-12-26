"""agf start pack / unpack: from one made-up computer to another."""

import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from agf import carry, cli, profiles
from tests.support import isolate_user_settings


@unittest.skipUnless(shutil.which("git"), "Git")
class CarryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name).resolve()
        self.computer("old")
        self.src = self.home / "src"
        self.box = self.top / "carried.zip"
        self.write(profiles.user_path(), '{"rules": ["用中文"]}')
        self.write(self.src / "HANDOFF.md", "停在這裡\n")
        self.write(self.src / "CLAUDE.md", "@HANDOFF.md\n")
        self.write(self.src / ".agf/steps.jsonl", '{"done": "a"}\n')
        self.write(carry._memory(self.src) / "MEMORY.md", "記得\n")
        self.repo = self.src / "tool"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("remote", "add", "origin", "https://me:hidden@example.com/me/tool.git")
        self.write(self.repo / "README.md", "public\n")
        self.git("add", "README.md")
        self.write(self.repo / "NOTES.md", "只在本機\n")
        self.write(self.repo / ".agf/lessons/001.json", "{}")

    def computer(self, name):
        """Another home folder: from here on everything personal is looked for there."""
        self.home = self.top / name
        self.home.mkdir()
        values = {"HOME": str(self.home), "USERPROFILE": str(self.home), "XDG_CONFIG_HOME": str(self.home / ".config"), "APPDATA": str(self.home / ".config")}
        settings = patch.dict(os.environ, values)
        settings.start()
        self.addCleanup(settings.stop)

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def git(self, *words):
        subprocess.run(["git", "-C", str(self.repo), *words], check=True, capture_output=True)

    def agf(self, *words):
        out = io.StringIO()
        with patch("sys.stdout", out):
            code = cli.main(["start", *map(str, words)])
        return {**json.loads(out.getvalue()), "code": code}

    def names(self, result):
        return {(item["folder"], item["name"]) for item in result["files"]}

    def test_the_list_comes_first_and_nothing_is_written(self):
        result = self.agf("pack", self.src, "--output", self.box)
        self.assertEqual((result["status"], self.box.exists()), ("PREVIEW", False))
        self.assertEqual(self.names(result), {("", "profile.json"), (".", "HANDOFF.md"), (".", "CLAUDE.md"), (".", ".agf/steps.jsonl"), (".", "MEMORY.md"),
                                              ("tool", "NOTES.md"), ("tool", ".agf/lessons/001.json")})  # README.md comes with Git

    def test_a_key_stays_at_home_and_is_named(self):
        self.write(self.src / "PLAN.md", "API_KEY=sk-ant-REDACTED\n")
        for name in (".env", "id_rsa", "auth.json"):
            self.write(self.src / name, "x")
        result = self.agf("pack", self.src, "--output", self.box, "--apply")
        self.assertEqual([(Path(item["from"]).name, "金鑰" in item["why"]) for item in result["left_out"]], [("PLAN.md", True)])
        with zipfile.ZipFile(self.box) as box:
            everything = b"".join(box.read(name) for name in box.namelist())
        for text in (b"sk-ant", b"hidden", b"id_rsa", b"auth.json"):  # also not the password in the address of the project
            self.assertNotIn(text, everything)
        self.assertIn(b"https://example.com/me/tool.git", everything)
        if os.name != "nt":
            self.assertEqual(self.box.stat().st_mode & 0o777, 0o600)

    def test_a_key_in_the_words_of_a_note_is_seen(self):
        for text in ("密碼：hunter2abc", "cf token: Ab3dEf6hAb3dEf6hAb3dEf6hAb3dEf6h", "- 資料庫的密碼: `q8Zr!x1mm`", "password = hunter2abc"):
            self.write(self.src / "PLAN.md", f"第一行\n{text}\n")
            left = self.agf("pack", self.src)["left_out"]
            self.assertEqual([item["why"] for item in left], ["第 2 行看起來是金鑰或密碼"], text)
        self.write(self.src / "PLAN.md", "密碼：不出現在對話裡\ntoken: 每天 20 萬\n密碼要自己貼\n")
        self.assertEqual(self.agf("pack", self.src)["left_out"], [])

    def test_the_address_of_a_project_can_still_be_cloned(self):
        for given, kept in (("ssh://git@example.com/me/t.git", "ssh://git@example.com/me/t.git"), ("git@example.com:me/t.git", "git@example.com:me/t.git"),
                            ("ssh://me:hidden@example.com/t.git", "ssh://me@example.com/t.git"), ("https://hidden@example.com/t.git", "https://example.com/t.git")):
            self.git("remote", "set-url", "origin", given)
            self.assertEqual(carry._origin(self.repo), kept)

    def test_a_new_computer_gets_everything_and_loses_nothing(self):
        self.agf("pack", self.src, "--output", self.box, "--apply")
        self.computer("new")
        there = self.home / "work"
        there.mkdir()
        self.write(there / "HANDOFF.md", "這台自己的\n")
        shown = self.agf("unpack", self.box, there)
        self.assertEqual(shown["status"], "PREVIEW")
        self.assertEqual([path.name for path in there.rglob("*") if path.is_file()], ["HANDOFF.md"])
        done = self.agf("unpack", self.box, there, "--apply")
        self.assertEqual((done["status"], done["kept"]), ("UNPACKED", [str(there / "HANDOFF.md")]))
        self.assertEqual((there / "HANDOFF.md").read_text(encoding="utf-8"), "這台自己的\n")
        self.assertEqual(json.loads(profiles.user_path().read_text(encoding="utf-8")), {"rules": ["用中文"]})
        self.assertEqual((carry._memory(there) / "MEMORY.md").read_text(encoding="utf-8"), "記得\n")  # under the name of the new folder
        self.assertFalse((there / "tool").exists())
        self.assertIn("git clone https://example.com/me/tool.git", done["next_steps"][0])
        (there / "tool").mkdir()  # after the clone
        self.agf("unpack", self.box, there, "--apply")
        self.assertEqual((there / "tool/NOTES.md").read_text(encoding="utf-8"), "只在本機\n")
        again = self.agf("unpack", self.box, there, "--apply")
        self.assertEqual((again["writes"], again["same"]), ([], 6))

    def test_a_pack_that_someone_changed_writes_nothing(self):
        self.agf("pack", self.src, "--output", self.box, "--apply")
        with zipfile.ZipFile(self.box) as box:
            listed, data = json.loads(box.read(carry.LIST)), {name: box.read(name) for name in box.namelist() if name != carry.LIST}
        note = next(index for index, item in enumerate(listed["files"]) if item["kind"] == "notes")
        self.computer("new")
        self.assertEqual(self.agf("unpack", self.box, self.home)["code"], 0)  # as it was made it is accepted
        for change in ({"name": "../../.bashrc"}, {"name": ".bashrc"}, {"folder": "../.."}, {"folder": "/etc"}, {"kind": "settings", "name": "guard.json"},
                       {"kind": "records", "name": ".agf/managed/project-rules.md"}, {"kind": "records", "name": "a/.agf/steps.jsonl"}, {"folder": "other"}, {"folder": ".claude", "projects": ".claude"}, {"kind": "other"}, {"sha256": "0" * 64}, {"name": "C:evil.md"}):
            with self.subTest(change=change):
                changed = json.loads(json.dumps(listed))
                if folder := change.get("projects"):  # the list of projects can be made up too
                    changed["projects"].append({"folder": folder, "git": None})
                changed["files"][note].update(change)
                with zipfile.ZipFile(self.box, "w") as box:
                    box.writestr(carry.LIST, json.dumps(changed))
                    for name, text in data.items():
                        box.writestr(name, text)
                self.assertEqual(self.agf("unpack", self.box, self.home, "--apply")["code"], 2)
                self.assertEqual([path for path in self.home.rglob("*") if path.is_file()], [])
        self.box.write_bytes(b"no zip")
        self.assertEqual(self.agf("unpack", self.box, self.home)["code"], 2)

    @unittest.skipIf(os.name == "nt", "links need a right on Windows")
    def test_a_link_does_not_lead_out_of_the_folder(self):
        self.agf("pack", self.src, "--output", self.box, "--apply")
        self.computer("new")
        there, other = self.home / "work", self.home / "other"
        there.mkdir()
        other.mkdir()
        (there / "tool").symlink_to(other)
        done = self.agf("unpack", self.box, there, "--apply")
        self.assertIn(str(there / "tool/NOTES.md"), done["kept"])
        self.assertEqual(list(other.iterdir()), [])

    def test_an_existing_file_is_not_replaced(self):
        self.box.write_bytes(b"mine")
        self.assertEqual(self.agf("pack", self.src, "--output", self.box, "--apply")["code"], 2)
        self.assertEqual(self.box.read_bytes(), b"mine")


if __name__ == "__main__":
    unittest.main()

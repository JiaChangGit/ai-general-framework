import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agf.common import AgfError
from agf import profiles
from agf.profiles import initialize, show


class ProfileTests(unittest.TestCase):
    def test_project_overrides_only_supplied_preferences(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            user = root / "user.json"
            project = root / "project.json"
            user.write_text(json.dumps({"version": 1, "language": "zh-TW", "writing": {"preferences": ["custom"]}}))
            project.write_text(json.dumps({"version": 1, "language": "en", "writing": {"audience": "maintainer"}}))
            value = show(root, user=user, project=project)
            self.assertEqual(value["profile"]["language"], "en")
            self.assertEqual(value["profile"]["writing"]["preferences"], ["custom"])
            self.assertEqual(value["profile"]["writing"]["audience"], "maintainer")
            self.assertEqual([item["kind"] for item in value["sources"]], ["framework_defaults", "owner", "user", "project"])

    def test_initialization_preview_does_not_create_directories(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "new" / "profile.json"
            self.assertEqual(initialize(path)["status"], "PLAN")
            self.assertFalse(path.parent.exists())
            initialize(path, apply=True)
            with self.assertRaises(AgfError):
                initialize(path, apply=True)

    def test_explicit_missing_profile_is_not_silently_ignored(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(AgfError):
                show(temp, user=Path(temp) / "missing.json")

    def test_no_user_skips_global_private_preferences(self):
        with tempfile.TemporaryDirectory() as temp:
            private = Path(temp) / "private.json"
            private.write_text(json.dumps({"version": 1, "language": "private"}))
            with patch("agf.profiles.user_path", return_value=private):
                self.assertNotEqual(show(temp, no_user=True)["profile"]["language"], "private")


class RequestTests(unittest.TestCase):
    """What the user asks for along the way waits for their word, then goes to the layer it belongs to."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.user = Path(self.temp.name) / "config" / "profile.json"
        self.root = Path(self.temp.name) / "project"

    def test_a_note_changes_nothing_until_it_is_accepted(self):
        profiles.note("Only explain concepts", "personal", work="spec-teaching", user=self.user)
        self.assertEqual(profiles.note("Only  explain concepts", "personal", work="spec-teaching", user=self.user)["item"]["times"], 2)
        self.assertFalse(self.user.exists())
        self.assertEqual([item["id"] for item in profiles.pending(self.user)["items"]["personal"]], [1])
        self.assertEqual(profiles.decide([1], True, user=self.user)["status"], "PLAN")
        self.assertFalse(self.user.exists())
        profiles.decide([1], True, user=self.user, apply=True)
        self.assertEqual(json.loads(self.user.read_text(encoding="utf-8"))["work"], {"spec-teaching": ["Only explain concepts"]})
        self.assertEqual(profiles.pending(self.user)["status"], "EMPTY")
        if os.name != "nt":
            self.assertEqual([path.stat().st_mode & 0o077 for path in (self.user, profiles.pending_path(self.user))], [0, 0], "only the user can read them")

    def test_a_password_or_key_is_never_kept_as_a_habit(self):
        key = "gh" + "p_" + "aZ3" * 12  # made up, in two parts so that no scanner takes this file for a leak
        for layer in ("personal", "project", "framework"):
            for text, why in ((f"use {key} for GitHub", None), ("sign in first", f"the key is {key}")):
                with self.subTest(layer=layer, why=bool(why)), self.assertRaises(AgfError) as caught:
                    profiles.note(text, layer, why=why, user=self.user)
                self.assertNotIn(key, str(caught.exception))
        self.assertFalse(profiles.pending_path(self.user).exists())
        self.assertEqual(profiles.note("Never write a password in the chat", "personal", user=self.user)["status"], "NOTED")

    def test_a_login_is_seen_the_way_a_person_writes_it(self):
        made_up = "Xk9m" + "Q2vLp7Rt"  # in two parts so that no scanner takes this file for a leak
        for text in ("- password: X", "- GitHub 密碼：X", "GitHub password: X", "登入用 password=X", "**password**: X", "| token | X |", "my password is X", "密碼是 X",
                     "password：X", "DB_PASSWORD=X # prod", "DB_PASSWORD_PROD=X", "GitHub 的密碼 `X`", "密碼（公司）：X。", "password for GitHub: X", "API key: X", "1. 金鑰 = 'X'",
                     "\ufeffpassword=X", "wifi password X", "- mykey: X"):
            with self.subTest(text=text):
                self.assertEqual(profiles.secret_lines("短的句子\n" + text.replace("X", made_up) + "\n"), [2])
        for text in ("- 密碼：12345678", "password: hunter2abc", "- 資料庫的密碼: `q8Zr!x1mm`", "key_file_password: correcthorse"):
            self.assertEqual(profiles.secret_lines(text), [1], text)

    def test_an_ordinary_habit_is_not_taken_for_a_login(self):
        for text in ("用 Bearer authentication 呼叫 API", "Set npm_config_registry to the company mirror", "keyboard: colemak", "monkey: banana-split", "secret_scanning=enabled",
                     "hotkey: ctrl-shift-p", "密碼：不出現在對話裡", "token: 每天 20 萬", "密碼要自己貼", "密碼放在 1Password2", "密碼：1Password", "省 token：平常用 Opus-5.6",
                     "省 token: Opus-5.6", "密碼至少 12 碼，每 90 天換", "password: ~/.config/tool/login2.env", "API key 放在 ~/.config/tool/keys2.env", "the key is to write short sentences",
                     "用 token 數比較 Sonnet-5.6 和 Haiku-5.5", "password: $(cat file2.txt)", "關鍵是 2026-12-27 以前做完"):
            with self.subTest(text=text):
                self.assertEqual(profiles.secret_lines(text), [])

    def test_a_password_that_was_noted_before_is_neither_shown_nor_accepted(self):
        text = "GitHub 密碼：" + "aZ3" * 4
        profiles.note("短的句子", "project", user=self.user)
        path = profiles.pending_path(self.user)
        path.write_text(path.read_text(encoding="utf-8").replace("短的句子", text), encoding="utf-8")
        self.assertNotIn("aZ3", json.dumps(profiles.pending(self.user)))
        with self.assertRaises(AgfError) as caught:
            profiles.decide([1], True, root=self.root, user=self.user, apply=True)
        self.assertNotIn("aZ3", str(caught.exception))
        self.assertFalse((self.root / ".agf/profile.json").exists())
        self.assertNotIn("aZ3", json.dumps(profiles.decide([1], False, user=self.user, apply=True)))
        self.assertEqual(profiles.pending(self.user)["status"], "EMPTY")

    def test_habits_are_shown_only_for_the_work_at_hand(self):
        self.user.parent.mkdir(parents=True)
        self.user.write_text(json.dumps({"version": 1, "work": {"spec-teaching": ["a"], "paper-reading": ["b"]}}))
        shown = show(self.root, user=self.user)["profile"]
        self.assertEqual((shown.get("work"), shown["other_work_types"]), (None, ["paper-reading", "spec-teaching"]))
        shown = show(self.root, user=self.user, work="paper-reading")["profile"]
        self.assertEqual((shown["work"], shown["other_work_types"]), ({"paper-reading": ["b"]}, ["spec-teaching"]))
        with self.assertRaises(AgfError):
            show(self.root, user=self.user, work="cooking")

    def test_each_layer_has_its_own_place_and_existing_files_are_kept(self):
        self.user.parent.mkdir(parents=True)
        self.user.write_text(json.dumps({"version": 1, "rules": ["old"]}))
        profiles.note("Reply in short sentences", "personal", user=self.user)
        profiles.note("Keep the four sections", "project", user=self.user)
        profiles.note("Compare the tone with an approved text", "framework", user=self.user)
        plan = profiles.decide([1, 2, 3], True, root=self.root, user=self.user, apply=True)["requests"]
        self.assertEqual(json.loads(self.user.read_text(encoding="utf-8"))["rules"], ["old", "Reply in short sentences"])
        self.assertEqual(json.loads(self.user.with_name("profile.json.bak").read_text(encoding="utf-8"))["rules"], ["old"])
        self.assertEqual(json.loads((self.root / ".agf" / "profile.json").read_text(encoding="utf-8"))["project_rules"], ["Keep the four sections"])
        self.assertTrue(plan[2]["goes_to"].startswith("framework"))
        self.assertEqual(show(self.root, user=self.user)["profile"]["rules"], ["old", "Reply in short sentences"], "a project rule does not replace personal ones")

    def test_the_user_can_choose_another_layer_or_drop_it(self):
        for text in ("Use one picture for each question", "Write about trains"):
            profiles.note(text, "project", user=self.user)
        profiles.decide([1], True, root=self.root, user=self.user, layer="personal", work="spec-teaching", apply=True)
        profiles.decide([2], False, user=self.user, apply=True)
        self.assertEqual(json.loads(self.user.read_text(encoding="utf-8")), {"version": 1, "work": {"spec-teaching": ["Use one picture for each question"]}})
        self.assertFalse((self.root / ".agf").exists())
        with self.assertRaises(AgfError):
            profiles.decide([7], True, user=self.user)

    def test_a_link_in_the_project_does_not_lead_the_write_elsewhere(self):
        elsewhere = Path(self.temp.name) / "elsewhere.json"
        elsewhere.write_text('{"version": 1}')
        profiles.note("Keep the four sections", "project", user=self.user)
        folder = self.root / ".agf"
        folder.mkdir(parents=True)
        for name in ("profile.json", "profile.json.bak"):
            with self.subTest(name=name):
                link = folder / name
                try:
                    link.symlink_to(elsewhere)
                except OSError as exc:
                    self.skipTest(f"no symlinks here: {exc}")
                with self.assertRaises(AgfError):
                    profiles.decide([1], True, root=self.root, user=self.user, apply=True)
                self.assertEqual(elsewhere.read_text(), '{"version": 1}')
                link.unlink()

    def test_private_data_does_not_go_towards_the_public_framework(self):
        for text, layer, work in (("Write to someone@example.com first", "framework", None), ("x", "personal", None), ("Keep it short please", "project", "spec-teaching")):
            with self.subTest(text=text), self.assertRaises(AgfError):
                profiles.note(text, layer, work=work, user=self.user)


class OwnerLayerTests(unittest.TestCase):
    def owner(self, temp, value, name="owner.json"):
        path = Path(temp) / name
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return path

    def test_owner_sits_between_framework_defaults_and_the_user(self):
        with tempfile.TemporaryDirectory() as temp:
            owner = self.owner(temp, {"version": 1, "language": "owner", "workflow": {"git": "owner pushes"}})
            user = self.owner(temp, {"version": 1, "language": "user"}, "user.json")
            with patch("agf.profiles.owner_path", return_value=owner):
                value = show(temp, user=user)
                self.assertEqual(value["profile"]["language"], "user")
                self.assertEqual(value["profile"]["workflow"]["git"], "owner pushes")
                skipped = show(temp, user=user, no_owner=True)
            self.assertNotIn("workflow", skipped["profile"])
            self.assertNotIn("owner", [item["kind"] for item in skipped["sources"]])

    def test_owner_only_holds_the_four_public_categories(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.owner(temp, {"version": 1, "teaching": {"default": "x"}})
            with self.assertRaises(AgfError) as caught:
                profiles.load_owner(path)
            self.assertIn("teaching", str(caught.exception))
            for key in ("coding", "writing", "tools", "workflow"):
                profiles.load_owner(self.owner(temp, {"version": 1, key: {"note": "ok"}}))

    def test_owner_rejects_private_details(self):
        cases = {"email": "write to someone@example.com", "home": "/home/someone/src/project",
                 "windows": "C:\\Users\\someone\\src", "wsl": "/mnt/c/Users/someone", "token": "ghp_" + "a" * 36,
                 "forward": "C:/Users/someone/src", "root": "/root/project", "unc": "\\\\wsl$\\Ubuntu\\home\\someone",
                 "gitlab": "glpat-" + "a" * 20, "google": "AIza" + "a" * 35, "npm": "npm_" + "a" * 36,
                 "pem": "-----BEGIN PRIVATE KEY-----", "bearer": "Bearer abcdefghijklmnop1234"}
        with tempfile.TemporaryDirectory() as temp:
            for label, text in cases.items():
                with self.subTest(label=label):
                    path = self.owner(temp, {"version": 1, "workflow": {"notes": [text]}})
                    with self.assertRaises(AgfError) as caught:
                        profiles.load_owner(path)
                    self.assertIn("workflow.notes", str(caught.exception))
                    self.assertNotIn(text, str(caught.exception))

    def test_owner_key_names_are_scanned_too(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.owner(temp, {"version": 1, "workflow": {"someone@example.com": "x"}})
            with self.assertRaises(AgfError) as caught:
                profiles.load_owner(path)
            self.assertIn("key name", str(caught.exception))

    def test_the_shipped_owner_profile_is_valid(self):
        path = profiles.owner_path()
        self.assertTrue(path.is_file(), path)
        profiles.load_owner(path)

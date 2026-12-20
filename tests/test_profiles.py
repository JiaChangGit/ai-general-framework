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

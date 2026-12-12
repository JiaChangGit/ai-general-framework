import json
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

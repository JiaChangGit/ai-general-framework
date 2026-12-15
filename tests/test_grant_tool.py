"""The root-only agf-grant tool the user runs with sudo in their own terminal (Phase 6)."""
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
import unittest.mock

from agf import grants
from tests.support import needs_owners

PATH = Path(__file__).resolve().parents[1] / "templates" / "agf-grant"
loader = SourceFileLoader("agf_grant_tool", str(PATH))
tool = module_from_spec(spec_from_loader("agf_grant_tool", loader))
loader.exec_module(tool)


@unittest.skipUnless(os.name == "posix", "POSIX permissions")
class GrantToolTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve() / "home"  # the real path: macOS temporary folders sit behind the /var symlink, and grants name real paths
        self.project = self.home / "src" / "raft"
        self.project.mkdir(parents=True)
        (self.project / ".git").mkdir()
        self.dir = Path(temp.name) / "etc-agf-grants"
        self.now = 1_800_000_000.0
        patcher = unittest.mock.patch.object(grants, "STATE", Path(temp.name) / "state")
        patcher.start()
        self.addCleanup(patcher.stop)

    def add(self, action="push", duration="30m", project=None, amount=None):
        return tool.add(project or self.project, action, duration, directory=self.dir, user="someone", home=self.home, now=self.now, amount=amount)

    @needs_owners
    def test_the_six_kinds_of_2026_12_06(self):
        settings = self.home / "src"
        (settings / ".claude").mkdir()
        for action, project in (("git", None), ("push", None), ("delete", None), ("settings", settings), ("install", self.home / "src")):
            with self.subTest(action=action):
                self.assertEqual(self.add(action=action, project=project)["action"], action)
        with self.assertRaises(ValueError):
            self.add(action="main")  # folded into git
        with self.assertRaises(ValueError):
            self.add(action="git", project=settings)  # git, push and delete need the top folder of a Git project
        spend = self.add(action="spend", duration="6h", amount="30")
        self.assertEqual(spend["amount_usd"], 30.0)
        found = grants.active(self.project, "spend", now=self.now + 10, directory=self.dir, owner_uid=os.getuid())
        self.assertEqual(found["amount_usd"], 30.0)
        # spend_cap itself (the other tests replace it): the real lookup, pointed at this test's grant folder and clock
        real = grants.active
        here = lambda project, action, *, session=None: real(project, action, session=session, now=self.now + 10, directory=self.dir,
                                                             owner_uid=os.getuid())
        with unittest.mock.patch.object(grants, "active", here):
            self.assertEqual(grants.spend_cap(self.project / "sub"), 30.0)  # a folder inside the project
            self.assertIsNone(grants.spend_cap(settings))  # a settings grant is not a spend grant
        with unittest.mock.patch.object(grants, "active", lambda project, action, *, session=None: real(
                project, action, session=session, now=self.now + 6 * 3600 + 1, directory=self.dir, owner_uid=os.getuid())):
            self.assertIsNone(grants.spend_cap(self.project))  # the 6 hours are over
        for amount in (None, "0", "-5", "501", "lots", "1e3"):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                self.add(action="spend", amount=amount)
        with self.assertRaises(ValueError):
            self.add(action="push", amount="30")  # only spend takes an amount

    @needs_owners
    def test_a_push_grant_records_where_pushes_may_go(self):
        # 2026-12-15: with a push grant open, the remote could be pointed elsewhere first. The grant now says where.
        import subprocess
        (self.project / ".git").rmdir()
        git = lambda *args: subprocess.run(["git", "-C", str(self.project), *args], check=True, capture_output=True)
        git("init", "-q")
        git("remote", "add", "origin", "https://someone:secret@example.invalid/o/r.git")
        git("remote", "add", "mirror", "https://example.invalid/o/mirror.git")
        git("config", "remote.mirror.pushurl", "https://example.invalid/o/mirror-push.git")
        # An include runs root's read on another file: it is not followed.
        included = self.home / "included.cfg"
        included.write_text('[remote "planted"]\n\turl = https://example.invalid/planted.git\n', encoding="utf-8")
        git("config", "include.path", str(included))
        grant = self.add()
        self.assertEqual(grant["remotes"], {"origin": ["https://***@example.invalid/o/r.git"], "mirror": ["https://example.invalid/o/mirror-push.git"]})
        self.assertNotIn("secret", json.dumps(grant))
        self.assertNotIn("remotes", self.add(action="git"))
        self.assertIn("example.invalid/o/r.git", tool.describe(grant))

    def test_durations(self):
        self.assertEqual([tool.parse_duration(text) for text in ("30m", "2h", "48h", "90m")], [1800, 7200, 172800, 5400])
        for text in ("0m", "49h", "2881m", "1d", "30", "-5m", "h"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                tool.parse_duration(text)

    @needs_owners
    def test_a_grant_is_written_read_only_and_the_checker_accepts_it(self):
        grant = self.add()
        path = self.dir / f"{grant['id']}.json"
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o644)
        self.assertEqual(stat.S_IMODE(self.dir.stat().st_mode), 0o755)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["created_by"], "someone")
        found = grants.active(self.project, "push", now=self.now + 10, directory=self.dir, owner_uid=os.getuid())
        self.assertEqual(found["id"], grant["id"])
        self.assertIsNone(grants.active(self.project, "push", now=self.now + 1801, directory=self.dir, owner_uid=os.getuid()))

    def test_only_a_folder_inside_the_users_home_and_one_known_action(self):
        for project in (self.home, Path("/"), Path("/etc"), self.home / "missing"):
            with self.subTest(project=project), self.assertRaises(ValueError):
                self.add(project=project)
        with self.assertRaises(ValueError):
            self.add(action="everything")
        plain = self.home / "src" / "plain"  # not a Git project: refused for push
        plain.mkdir()
        link = self.home / "src" / "link"
        link.symlink_to(self.project)
        for project in (plain, link):
            with self.subTest(project=project), self.assertRaises(ValueError):
                self.add(project=project)

    def test_it_runs_isolated_from_the_users_python_settings(self):
        self.assertTrue(PATH.read_text(encoding="utf-8").startswith("#!/usr/bin/python3 -I\n"))

    def test_revoke_one_or_all(self):
        first, second = self.add(), self.add(action="git")
        self.assertEqual(tool.revoke(first["id"], directory=self.dir), 1)
        self.assertEqual(tool.revoke("all", directory=self.dir), 1)
        self.assertEqual(list(self.dir.glob("*.json")), [])
        self.assertNotEqual(first["id"], second["id"])

    def test_adding_or_revoking_needs_root(self):
        if os.geteuid() == 0:
            self.skipTest("running as root")
        self.assertEqual(tool.main(["add", str(self.project), "push", "30m"]), 1)
        self.assertEqual(tool.main(["revoke", "all"]), 1)


if __name__ == "__main__":
    unittest.main()

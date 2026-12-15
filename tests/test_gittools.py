from pathlib import Path
import errno
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

from agf.common import AgfError
from agf.gittools import changed_paths, snapshot


@unittest.skipUnless(shutil.which("git"), "Git unavailable")
class GitTests(unittest.TestCase):
    def test_staged_untracked_and_dirty_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def git(*args):
                subprocess.run(["git", "-C", temp, *args], check=True, capture_output=True)
            git("init", "-q")
            git("config", "user.email", "fixture@example.invalid")
            git("config", "user.name", "Fixture")
            (root / "src").mkdir()
            file = root / "src" / "a.txt"
            file.write_text("old\n")
            git("add", ".")
            git("commit", "-qm", "fixture")
            before = snapshot(root)
            file.write_text("new\n")
            (root / "other.txt").write_text("untracked\n")
            self.assertEqual(changed_paths(root), ["other.txt", "src/a.txt"])
            self.assertNotEqual(before["tracked_diff_sha256"], snapshot(root)["tracked_diff_sha256"])

    def test_unborn_repo_is_supported(self):
        with tempfile.TemporaryDirectory() as temp:
            subprocess.run(["git", "init", "-q", temp], check=True, capture_output=True)
            self.assertIsNone(snapshot(temp)["head"])

    def test_valid_replacement_character_filename_is_not_a_decode_error(self):
        with tempfile.TemporaryDirectory() as temp:
            subprocess.run(["git", "init", "-q", temp], check=True, capture_output=True)
            name = "valid-\ufffd.txt"
            (Path(temp) / name).write_text("fixture", encoding="utf-8")
            self.assertEqual(changed_paths(temp), [name])

    @unittest.skipUnless(os.name == "posix", "Invalid UTF-8 filenames require POSIX byte paths")
    def test_snapshot_rejects_undecodable_status(self):
        with tempfile.TemporaryDirectory() as temp:
            subprocess.run(["git", "init", "-q", temp], check=True, capture_output=True)
            first = os.fsencode(temp) + b"/\xff"
            second = os.fsencode(temp) + b"/\xfe"
            try:
                with open(first, "wb") as stream:
                    stream.write(b"x")
            except OSError as exc:  # macOS (APFS) refuses names that are not UTF-8, so Git never sees one there (2026-12-15 CI)
                if exc.errno == errno.EILSEQ:
                    self.skipTest("this file system refuses file names that are not UTF-8")
                raise
            with self.assertRaisesRegex(AgfError, "reliably decode"):
                snapshot(temp)
            with self.assertRaisesRegex(AgfError, "reliably decode"):
                changed_paths(temp)
            os.rename(first, second)
            with self.assertRaisesRegex(AgfError, "reliably decode"):
                snapshot(temp)

    @unittest.skipUnless(os.name == "posix", "Git shell driver fixture uses POSIX command quoting")
    def test_snapshot_does_not_execute_configured_text_conversion(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def git(*args):
                subprocess.run(["git", "-C", temp, *args], check=True, capture_output=True)
            git("init", "-q")
            git("config", "user.email", "fixture@example.invalid")
            git("config", "user.name", "Fixture")
            (root / ".gitattributes").write_text("*.txt diff=synthetic\n")
            target = root / "test.txt"
            target.write_text("before\n")
            git("add", ".")
            git("commit", "-qm", "fixture")
            marker = root / "marker"
            driver = root / "driver.py"
            driver.write_text("from pathlib import Path\nPath(" + repr(str(marker)) + ").touch()\n")
            git("config", "diff.synthetic.textconv", f"{shlex.quote(sys.executable)} {shlex.quote(str(driver))}")
            target.write_text("after\n")
            snapshot(root)
            self.assertFalse(marker.exists())

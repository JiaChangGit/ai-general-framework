import hashlib
import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
import urllib.error
from unittest import mock
import zipfile

from agf import outside
from agf.common import AgfError


def tar(**files) -> bytes:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as box:
        for name, value in files.items():
            item = tarfile.TarInfo(name)
            if isinstance(value, str):
                item.type, item.linkname = tarfile.SYMTYPE, value
                box.addfile(item)
            else:
                item.size, item.mode = len(value), 0o755
                box.addfile(item, io.BytesIO(value))
    return raw.getvalue()


class OutsideTests(unittest.TestCase):
    """A program of others is fetched once and runs only when it is the very file that AGF knows."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.top = Path(temp.name)
        for change in (mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(self.top / "data")}), mock.patch.object(outside, "TABLE", self.top / "tools.json"), mock.patch("sys.stderr", io.StringIO())):
            change.start()
            self.addCleanup(change.stop)

    def table(self, raw, name="x.tar.gz", sha256=None, **more):
        part = {"files": [{"url": f"https://example.invalid/{name}", "sha256": sha256 or hashlib.sha256(raw).hexdigest(), **more}], "program": "bin/x"}
        outside.TABLE.write_text(json.dumps({"tools": {"x": {"version": "1", "home": "https://example.invalid", "any": part}}}), encoding="utf-8")
        answer = mock.patch.object(outside.urllib.request, "urlopen", side_effect=lambda *_, **__: io.BytesIO(raw))
        self.addCleanup(answer.stop)
        return answer.start()

    def test_it_is_fetched_once_and_only_what_is_needed(self):
        raw = tar(**{"x-1/bin/x": b"run", "x-1/doc/a.txt": b"doc", "x-1/lib/a/b": b"lib"})
        asked = self.table(raw, strip="x-1/", take=["bin/x", "lib/"])
        self.assertIsNone(outside.ready("x"))
        for _ in range(2):
            path = Path(outside.program("x"))
        self.assertEqual((path.read_bytes(), asked.call_count, outside.ready("x")), (b"run", 1, path.parents[1]))
        self.assertEqual(sorted(item.relative_to(path.parents[1]).as_posix() for item in path.parents[1].rglob("*") if item.is_file()), ["bin/x", "lib/a/b"])
        self.assertTrue(os.name == "nt" or os.access(path, os.X_OK))

    def test_a_folder_without_its_program_is_fetched_again(self):
        asked = self.table(tar(**{"bin/x": b"run"}), take=["bin/x"])
        path = Path(outside.program("x"))
        path.unlink()
        (path.parent / "old").write_text("1")
        self.assertIsNone(outside.ready("x"))
        self.assertEqual((Path(outside.program("x")).read_bytes(), asked.call_count, (path.parent / "old").exists()), (b"run", 2, False))

    def test_a_relative_place_is_not_used(self):  # else what lies in the folder of a stranger would run
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": "data"}):
            self.assertEqual(outside.shelf(), Path.home() / ".local/share/agf/tools")

    def test_another_file_than_the_known_one_is_thrown_away(self):
        self.table(tar(**{"bin/x": b"evil"}), sha256="0" * 64, take=["bin/x"])
        with self.assertRaisesRegex(AgfError, "SHA-256") as caught:
            outside.program("x")
        self.assertNotIsInstance(caught.exception, outside.Unavailable)
        self.assertEqual([item.name for item in outside.shelf().iterdir()], [".lock"])

    def test_nothing_is_written_outside_its_folder_and_no_link_is_made(self):
        self.table(tar(**{"bin/x": b"run", "lib/../../../out": b"1", "/lib/abs": b"1", "lib/link": "/etc/passwd"}), take=["bin/x", "lib/", "/lib/", ""])
        folder = Path(outside.program("x")).parents[1]
        self.assertEqual([item.relative_to(folder).as_posix() for item in folder.rglob("*") if not item.is_dir()], ["bin/x"])
        self.assertFalse((outside.shelf().parent / "out").exists() or (outside.shelf() / "out").exists())

    def test_a_zip(self):
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as box:
            box.writestr("t/bin/x", "run")
            box.writestr("t/..\\..\\out", "1")
            box.writestr("t/C:/out", "1")
        self.table(raw.getvalue(), name="x.zip", strip="t/", take=["bin/x", ""])
        folder = Path(outside.program("x")).parents[1]
        self.assertEqual([item.name for item in folder.rglob("*") if item.is_file()], ["x"])

    def test_a_busy_server_is_asked_again_and_a_missing_file_is_not(self):
        """GitHub answered 503 to one of five computers on 2026-12-27, and its tests failed there."""
        def failing(code, times):
            answers = [urllib.error.HTTPError("https://example.invalid/x", code, "no", None, None)] * times + [io.BytesIO(b"file")]
            return mock.patch.object(outside.urllib.request, "urlopen", side_effect=answers)
        good = hashlib.sha256(b"file").hexdigest()
        with mock.patch.object(outside.time, "sleep") as slept:
            for code, times in ((503, 1), (503, 3), (429, 2)):
                with failing(code, times):
                    self.assertEqual(outside._download("https://example.invalid/x", good), b"file")
            self.assertEqual(slept.call_count, 6)
            for code, times in ((503, 4), (404, 1)):
                with failing(code, times), self.assertRaisesRegex(outside.Unavailable, str(code)):
                    outside._download("https://example.invalid/x", good)
            self.assertEqual(slept.call_count, 9)

    def test_no_network_or_an_unknown_computer_is_not_a_result(self):
        self.table(b"")
        with mock.patch.object(outside.urllib.request, "urlopen", side_effect=OSError("offline")), self.assertRaisesRegex(outside.Unavailable, "offline") as caught:
            outside.program("x")
        self.assertEqual(outside.unavailable(caught.exception)["_exit_code"], 3)
        outside.TABLE.write_text('{"tools": {"x": {"version": "1", "home": "https://example.invalid/x", "plan9-mips": {}}}}', encoding="utf-8")
        with self.assertRaisesRegex(outside.Unavailable, "https://example.invalid/x"):
            outside.program("x")

    def test_it_does_not_see_keys(self):
        keys = ("GITHUB_TOKEN", "ANTHROPIC_API_KEY", "AWS_PROFILE", "MY_PASSWORD", "LITELLM_MASTER_KEY", "OPENAI_KEY", "GH_PAT", "NPM_AUTH", "npm_config__auth")
        with mock.patch.dict(os.environ, {**dict.fromkeys(keys, "1"), "HTTPS_PROXY": "p"}):
            seen = outside.environment(EXTRA="1")
        self.assertEqual({key for key in seen if key in keys or key.upper() in keys}, set())
        self.assertIn("PATH", {key.upper() for key in seen})
        self.assertEqual((seen["HTTPS_PROXY"], seen["EXTRA"]), ("p", "1"))


class TableTests(unittest.TestCase):
    def test_every_program_has_one_version_a_checksum_and_a_secure_address(self):
        tools = json.loads(outside.TABLE.read_text(encoding="utf-8"))["tools"]
        for name, tool in tools.items():
            for place, part in tool.items():
                for file in part["files"] if isinstance(part, dict) else ():
                    with self.subTest(name=name, place=place, file=file["url"]):
                        self.assertRegex(file["sha256"], r"^[0-9a-f]{64}$")
                        self.assertRegex(file["url"], r"^https://(?:github\.com|raw\.githubusercontent\.com|files\.pythonhosted\.org|nodejs\.org)/")
                        self.assertNotIn("latest", file["url"])
            self.assertTrue("any" in tool or {"linux-x86_64", "linux-aarch64", "windows-x86_64"} <= set(tool), name)


if __name__ == "__main__":
    unittest.main()

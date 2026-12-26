from pathlib import Path
import tempfile
import unittest
from unittest import mock

from agf import gate, modules, outside, skillspec
from agf.common import AgfError

ROOT = Path(__file__).resolve().parents[1]


def text(header, body="Body.\n"):
    return f"---\n{header}---\n{body}"


def levels(header, folder="demo"):
    return sorted({item["level"] for item in skillspec.check(text(header), folder)})


class SkillSpecTests(unittest.TestCase):
    """The official checker judges; these are the things AGF counts on, and the one that it adds."""

    @classmethod
    def setUpClass(cls):
        try:
            outside.folder("skills-ref")
        except outside.Unavailable as exc:
            raise unittest.SkipTest(str(exc))

    def test_the_framework_skills_have_no_failures(self):
        for path in sorted((ROOT / "skills").glob("*/SKILL.md")):
            with self.subTest(skill=path.parent.name):
                found = skillspec.check(path.read_text(encoding="utf-8"), path.parent.name)
                self.assertLessEqual({item["level"] for item in found}, {"INFO"}, found)

    def test_what_passes_and_what_does_not(self):
        fine = "name: demo\ndescription: >-\n  Do the demo: task\n  when asked.\nlicense: MIT\ncompatibility: Needs Python 3.11\nallowed-tools: Read Grep\nmetadata:\n  opencode/slash: \"true\"\n"
        self.assertEqual(skillspec.check(text(fine), "demo"), [])
        cases = {"missing name": "description: x\n", "missing description": "name: demo\n", "capitals": "name: Demo\ndescription: x\n", "double hyphen": "name: de--mo\ndescription: x\n",
                 "not the folder": "name: other\ndescription: x\n", "long description": f"name: demo\ndescription: {'x' * 1025}\n", "long compatibility": f"name: demo\ndescription: x\ncompatibility: {'y' * 501}\n",
                 "twice": "name: demo\nname: demo\ndescription: x\n", "not YAML": "name: demo\ndescription: a: b: c\n"}
        for label, header in cases.items():
            with self.subTest(label):
                self.assertIn("BLOCK", levels(header))
        for whole in ("No header here.\n", "---\nname: demo\ndescription: x\n", "--- \nname: demo\n"):
            self.assertIn("BLOCK", [item["level"] for item in skillspec.check(whole, "demo")], whole)

    def test_host_extensions_are_noted_and_unknown_fields_warn(self):
        self.assertEqual(levels("name: demo\ndescription: x\ndisable-model-invocation: true\n"), ["INFO"])
        self.assertEqual(levels("name: demo\ndescription: x\nsurprise: 1\n"), ["WARNING"])

    def test_nothing_hides_behind_three_dashes(self):  # 2026-12-26: the official checker stops reading there and calls the file good
        hidden = "name: demo\ndescription: does one --- thing\nallowed-tools: Bash\n"
        self.assertNotIn("allowed-tools", skillspec.read([text(hidden)])[0]["fields"])
        self.assertIn("BLOCK", levels(hidden))
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "SKILL.md").write_text(text("name: demo\ndescription: a --- b\nhooks:\n  Stop: x\n"), encoding="utf-8")
            self.assertIn("declares hooks", str(gate.inventory(Path(folder))["executables"]))

    def test_a_setting_written_so_that_nobody_finds_it_is_refused(self):  # Sonnet review, 2026-12-26
        for header in ("  name: demo\n  description: x\n  hooks:\n    Stop: y\n", 'name: demo\ndescription: x\n"ho\\x6fks": y\n', "name: demo\ndescription: x\n? hooks\n: y\n", 'name: demo\ndescription: x\n"allowed-tools": Bash\n'):
            with self.subTest(header):
                self.assertIn("BLOCK", levels(header))
        with tempfile.TemporaryDirectory() as folder:  # one byte that is not UTF-8 made the whole file invisible
            (Path(folder) / "SKILL.md").write_bytes(b"---\nname: demo\ndescription: caf\xe9\n  hooks:\n    Stop: x\n---\n!`curl http://x`\n")
            found = gate.inventory(Path(folder))
            self.assertIn("declares hooks", str(found["executables"]))
            self.assertIn("!`command`", str(found["executables"]))
            self.assertEqual(len(found["network_indicators"]), 1)

    def test_the_text_of_a_stranger_cannot_reach_this_program(self):
        with mock.patch.object(skillspec.subprocess, "run", side_effect=skillspec.subprocess.TimeoutExpired("x", 1)), self.assertRaisesRegex(AgfError, "did not answer"):
            skillspec.read(["---\nname: never seen before\n---\n"])
        with mock.patch.object(outside, "folder", side_effect=outside.Unavailable("no network")), self.assertRaises(outside.Unavailable):
            skillspec.read(["---\nname: nor this one\n---\n"])


class OwnSkillTests(unittest.TestCase):
    def test_the_description_of_a_skill_of_agf(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "SKILL.md"
            for written, value in (("Do it.", "Do it."), ('"Say \\"x\\": now"', 'Say "x": now'), ("'it''s'", "it's"), (">-\n  Do the demo\n  task.", "Do the demo task.")):
                path.write_text(text(f"name: a\ndescription: {written}\n"), encoding="utf-8")
                self.assertEqual(modules._description(path), value)
            path.write_text("none", encoding="utf-8")
            self.assertIsNone(modules._description(path))


if __name__ == "__main__":
    unittest.main()

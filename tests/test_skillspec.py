from pathlib import Path
import tempfile
import unittest

from agf import skillspec


ROOT = Path(__file__).resolve().parents[1]


def skill(temp, name, header, body="Body.\n"):
    path = Path(temp) / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{header}---\n{body}", encoding="utf-8")
    return path


def levels(findings):
    return sorted({item["level"] for item in findings})


class SkillSpecTests(unittest.TestCase):
    def test_the_framework_skills_have_no_failures(self):
        for path in sorted((ROOT / "skills").glob("*/SKILL.md")):
            with self.subTest(skill=path.parent.name):
                self.assertNotIn("BLOCK", levels(skillspec.check(path)))

    def test_spec_fields_pass(self):
        with tempfile.TemporaryDirectory() as temp:
            path = skill(temp, "demo", "name: demo\ndescription: Do the demo task when asked.\nlicense: MIT\n"
                                       "compatibility: Needs Python 3.11\nallowed-tools: Read Grep\nmetadata:\n  version: \"1.0\"\n  author: someone\n")
            self.assertEqual(skillspec.check(path), [])

    def test_required_fields_and_limits(self):
        cases = {
            "missing name": "description: x\n",
            "missing description": "name: demo\n",
            "name with capitals": "name: Demo\ndescription: x\n",
            "name with double hyphen": "name: de--mo\ndescription: x\n",
            "name not the folder": "name: other\ndescription: x\n",
            "long description": "name: demo\ndescription: " + "x" * 1025 + "\n",
            "long compatibility": "name: demo\ndescription: x\ncompatibility: " + "y" * 501 + "\n",
            "metadata not a mapping": "name: demo\ndescription: x\nmetadata: flat\n",
        }
        with tempfile.TemporaryDirectory() as temp:
            for label, header in cases.items():
                with self.subTest(label):
                    self.assertIn("BLOCK", levels(skillspec.check(skill(temp, "demo", header))))

    def test_missing_frontmatter_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "demo" / "SKILL.md"
            path.parent.mkdir()
            path.write_text("No header here.\n", encoding="utf-8")
            self.assertEqual(levels(skillspec.check(path)), ["BLOCK"])

    def test_host_extensions_are_noted_and_unknown_fields_warn(self):
        with tempfile.TemporaryDirectory() as temp:
            known = skillspec.check(skill(temp, "demo", "name: demo\ndescription: x\ndisable-model-invocation: true\n"))
            self.assertEqual(levels(known), ["INFO"])
            self.assertIn("Claude Code", known[0]["message"])
            unknown = skillspec.check(skill(temp, "demo", "name: demo\ndescription: x\nsurprise: 1\n"))
            self.assertEqual(levels(unknown), ["WARNING"])

    def test_yaml_block_scalars_and_continued_lines_parse(self):
        # Found on 2026-11-29: real skills (taste-skill 2.5.1) write the description as a folded block.
        with tempfile.TemporaryDirectory() as temp:
            cases = {
                "folded": ("description: >-\n  Do the demo task\n  when asked.\n", "Do the demo task when asked."),
                "literal": ("description: |\n  Do the demo task.\n  Ask first.\n", "Do the demo task.\nAsk first."),
                "continued": ("description: Do the demo task\n  when asked.\n", "Do the demo task when asked."),
                "folded paragraph": ("description: >\n  One.\n\n  Two.\n", "One.\nTwo."),
                "next line": ("description:\n  Do the demo task\n  when asked.\n", "Do the demo task when asked."),
            }
            for label, (header, expected) in cases.items():
                with self.subTest(label):
                    path = skill(temp, "demo", "name: demo\n" + header + "license: MIT\n")
                    fields, problem = skillspec.parse(path.read_text(encoding="utf-8"))
                    self.assertEqual(problem, "")
                    self.assertEqual(fields["description"], expected)
                    self.assertEqual(fields["license"], "MIT")
                    self.assertEqual(skillspec.check(path), [])

    def test_metadata_keys_may_hold_any_text(self):
        # Found on 2026-11-29: hallmark uses a host-prefixed key such as opencode/slash.
        with tempfile.TemporaryDirectory() as temp:
            path = skill(temp, "demo", "name: demo\ndescription: x\nmetadata:\n  opencode/slash: \"true\"\n  x.y z: v\n")
            self.assertEqual(skillspec.check(path), [])
            self.assertEqual(skillspec.parse(path.read_text(encoding="utf-8"))[0]["metadata"], {"opencode/slash": "true", "x.y z": "v"})

    def test_review_block_header_comment_quoted_continuation_and_nested_metadata(self):
        # Phase 4 review, L4 to L6.
        with tempfile.TemporaryDirectory() as temp:
            header = skill(temp, "demo", "name: demo\ndescription: > # a note\n  Do the demo task.\n")
            self.assertEqual(skillspec.parse(header.read_text(encoding="utf-8"))[0]["description"], "Do the demo task.")
            quoted = skill(temp, "demo", 'name: demo\ndescription: "Do the demo\n  task."\n')
            self.assertEqual(skillspec.parse(quoted.read_text(encoding="utf-8"))[0]["description"], "Do the demo task.")
            nested = skill(temp, "demo", "name: demo\ndescription: x\nmetadata:\n  a:\n    b: c\n")
            self.assertEqual(levels(skillspec.check(nested)), ["BLOCK"])

    def test_an_indented_line_with_no_field_above_still_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(levels(skillspec.check(skill(temp, "demo", "  stray: 1\nname: demo\ndescription: x\n"))), ["BLOCK"])

    def test_a_very_long_skill_file_warns(self):
        with tempfile.TemporaryDirectory() as temp:
            path = skill(temp, "demo", "name: demo\ndescription: x\n", "line\n" * 600)
            self.assertEqual(levels(skillspec.check(path)), ["WARNING"])


class AuditSpecTests(unittest.TestCase):
    def test_audit_reports_spec_failures_and_warnings(self):
        from agf.audit import audit
        with tempfile.TemporaryDirectory() as temp:
            skill(Path(temp) / "skills", "demo", "name: demo\ndescription: Demo task.\nsurprise: 1\n")
            result = audit(temp)
            self.assertTrue(any("surprise" in item for item in result["warnings"]), result["warnings"])
            skill(Path(temp) / "skills", "demo", "name: demo\ndescription: Demo task.\ncompatibility: " + "y" * 501 + "\n")
            self.assertTrue(any("compatibility" in item for item in audit(temp)["errors"]))


if __name__ == "__main__":
    unittest.main()

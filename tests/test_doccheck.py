from pathlib import Path
import tempfile
import unittest

from agf import doccheck


class DocCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "agf").mkdir()
        (self.root / "agf" / "cli.py").write_text("# marker\n", encoding="utf-8")
        (self.root / "templates").mkdir()
        (self.root / "templates" / "spec.md").write_text("# spec\n", encoding="utf-8")
        (self.root / "docs" / "ecosystem").mkdir(parents=True)

    def write(self, name, text):
        path = self.root / "docs" / name
        path.write_text(text, encoding="utf-8")

    def test_names_that_exist_pass(self):
        self.write("guide.md", "Run `agf check traces --target .` or\n\n```console\npython scripts/agf.py check package --root .\n"
                               "python scripts/agf.py install exact --target x --keep-ai-traces --apply\n```\n\nSee `templates/spec.md`.\n")
        self.assertEqual(doccheck.check(self.root), [])

    def test_an_empty_code_block_is_no_problem(self):
        self.write("guide.md", "~~~text\n```draw\nx\n```\n```\n```\n~~~\n")
        self.assertEqual(doccheck.check(self.root), [])

    def test_stale_commands_options_and_paths_are_reported(self):
        self.write("guide.md", "`agf traces scan`\n\n`agf check package --config x`\n\n`agf frobnicate`\n\n`templates/missing.md`\n\n`docs/ecosystem/gone.md`\n")
        problems = "\n".join(doccheck.check(self.root))
        for expected in ("docs/guide.md:1: agf has no command `traces scan`", "has no option --config",
                         "no command `frobnicate`", "path `templates/missing.md`", "path `docs/ecosystem/gone.md`"):
            self.assertIn(expected, problems)

    def test_the_names_from_before_are_reported_with_the_new_ones(self):
        self.write("guide.md", "`agf project status --target .`、`agf safe push／git`、`agf install FOLDER`、`agf check run -- agf --x`\n")
        problems = doccheck.check(self.root)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("write `agf install status`", problems[0])

    def test_stale_top_level_docs_and_continued_commands_are_reported(self):
        self.write("guide.md", "See `docs/old-name.md`.\n\n```bash\npython scripts/agf.py check package \\\n  --nonexistent\n```\n")
        problems = "\n".join(doccheck.check(self.root))
        self.assertIn("path `docs/old-name.md`", problems)
        self.assertIn("has no option --nonexistent", problems)

    def test_options_of_the_command_after_two_dashes_are_not_agfs(self):
        self.write("guide.md", "```bash\npython scripts/agf.py limits run --need 2g -- cmake --build build\npython scripts/agf.py limits run --speed 2 -- make\n```\n")
        problems = "\n".join(doccheck.check(self.root))
        self.assertNotIn("--build", problems)
        self.assertIn("has no option --speed", problems)

    def test_stale_paths_in_folders_that_projects_also_have_are_reported(self):
        stale = ("skills/renamed/SKILL.md", "examples/gone.py", "tests/test_gone.py", "docs/gone/guide.md", "skills/its-own-skill/")
        self.write("guide.md", "".join(f"`{path}`\n\n" for path in stale))
        problems = "\n".join(doccheck.check(self.root))
        for path in stale:
            self.assertIn(f"path `{path}`", problems)
        self.assertIn("PROJECT_PATHS", problems, "the message says how to record a real exception")

    def test_project_paths_and_dated_records_are_not_checked(self):
        self.write("guide.md", "A project may keep `docs/HANDOFF.md` or `skills/microkernel-engineering/`.\n")
        record = self.root / "studies/records/analysis-2026-11.md"
        record.parent.mkdir(parents=True)
        record.write_text("Back then we proposed `agf start record --checkpoint`.\n", encoding="utf-8")
        self.assertEqual(doccheck.check(self.root), [])


if __name__ == "__main__":
    unittest.main()

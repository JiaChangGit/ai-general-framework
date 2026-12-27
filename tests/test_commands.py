"""Eight commands since 2026-12-25: every option has a help text in two languages, an old or a wrong name is answered with the right one."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock

from agf import cli, commands
from tests.support import isolate_user_settings

ROOT = Path(__file__).resolve().parents[1]


def run(*argv, tongue="en"):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.dict(os.environ, {"AGF_LANG": tongue}):
        try:
            code = cli.main(list(argv))
        except SystemExit as stop:
            code = stop.code
    return code, out.getvalue(), err.getvalue()


def every_old_name():
    def walk(parser, words):
        below = [action for action in parser._actions if isinstance(action, argparse._SubParsersAction)]
        if not below or parser.get_default("func"):
            yield " ".join(words)
        for action in below:
            for name, child in action.choices.items():
                yield from walk(child, [*words, name])
    return set(walk(cli.parser(), []))


class TableTests(unittest.TestCase):
    def test_every_command_of_the_program_is_in_the_table_once(self):
        self.assertEqual(every_old_name(), {row[1] for row in commands.TABLE})
        self.assertEqual(len(commands.BY_NEW), len(commands.TABLE))
        self.assertEqual({row[0].split()[0] for row in commands.TABLE}, set(commands.GROUPS))
        self.assertEqual(len(commands.GROUPS), 8)

    def test_every_option_is_explained_in_both_languages(self):
        roots = {tongue: cli.parser() for tongue in ("en", "zh")}
        for row in commands.TABLE:
            english, chinese = (commands.leaf(root, row, tongue) for tongue, root in roots.items())
            for one, other in zip(english._actions, chinese._actions):
                if isinstance(one, argparse._SubParsersAction) or one.help == argparse.SUPPRESS:
                    continue
                name = f"{row[0]} {one.option_strings or one.dest}"
                self.assertTrue(one.help, name)
                self.assertRegex(other.help or "", "[一-鿿]", name)
                self.assertNotRegex(one.help, "[一-鿿]", name)
            for parser in (english, chinese):
                self.assertIn(f"agf {row[0]}", parser.format_help())  # a lone % in a text would stop this

    def test_no_text_is_left_over(self):
        texts = json.loads(commands.HELP.read_text(encoding="utf-8"))
        keys, helps, root = set(), set(), cli.parser()
        for row in commands.TABLE:
            found = root
            for word in row[1].split():
                found = next(action for action in found._actions if isinstance(action, argparse._SubParsersAction)).choices[word]
            for action in found._actions:
                key = action.option_strings[-1] if action.option_strings else action.dest
                keys |= set() if action.help else {f"{row[0]}:{key}", key}
                helps.add(action.help)
        self.assertEqual(set(texts["options"]) - keys, set())
        self.assertEqual(set(texts["zh"]) - helps, set())

    def test_renaming_a_text_twice_changes_nothing_more(self):
        old = "`agf project status`、`agf safe-remote --apply -- git push`、python scripts/agf.py run -- x、`agf source` and `agf source cite`"
        new = commands.rename(old)
        self.assertEqual(new, "`agf install status`、`agf safe push --apply -- git push`、python scripts/agf.py check run -- x、`agf read` and `agf read cite`")
        self.assertEqual(commands.rename(new), new)
        for row in commands.TABLE:
            self.assertEqual(commands.rename(f"agf {row[1]} --x"), f"agf {row[0]} --x")

    def test_the_documents_show_the_options_of_today(self):
        self.assertEqual(commands.stale(ROOT), [])

    def test_the_note_for_projects_stays_short(self):
        note = commands.note()
        self.assertLess(len(note.encode()), 4000)
        self.assertNotIn("package（", note, "only for work on AGF itself; a free model took it for a check of packages")
        for name in commands.GROUPS:
            self.assertIn(f"- `agf {name}`", note)


class OldNameTests(unittest.TestCase):
    def test_no_list_of_words_in_the_repository_starts_an_old_name(self):
        """Review of 2026-12-26: the CI's own settings still held "scripts/agf.py", "audit" when old names stopped working."""
        seen = 0
        for path in [*(ROOT / "templates").rglob("*.json"), *(ROOT / "templates").glob("*.yml"), *(ROOT / ".github").rglob("*.yml"), ROOT / ".gitlab-ci.yml"]:
            for words in re.findall(r"agf\.py[\"',]*\s+((?:[\"']?[a-z-]+[\"']?,?[ ]*){1,3})", path.read_text(encoding="utf-8")) if path.is_file() else ():
                row, _, old = commands.resolve(re.findall(r"[a-z-]+", words))
                self.assertTrue(row and (not old or row[0] == " ".join(row[1].split())), f"{path.name}: {words}")
                seen += 1
        self.assertGreater(seen, 4)


class UseTests(unittest.TestCase):
    def setUp(self):
        isolate_user_settings(self)

    def test_an_old_name_runs_nothing_and_gives_the_same_line_under_the_new_one(self):
        with tempfile.TemporaryDirectory() as folder:
            note = Path(folder) / "ran"
            for tongue, said in (("zh", "什麼都沒有執行"), ("en", "nothing ran")):
                code, out, err = run("run", "--", sys.executable, "-c", f"open({str(note)!r}, 'w')", tongue=tongue)
                self.assertEqual((code, out, note.exists()), (2, "", False))
                self.assertIn(said, err)
                self.assertIn("agf check run -- ", err)
        self.assertEqual(run("limits")[0], 0)  # a name that did not change
        self.assertEqual(run("install", "module", "list")[0], 0)

    def test_the_project_can_be_said_with_any_of_the_four_words(self):
        """Claude Haiku wrote --root for every command, and 4 of its 10 commands were refused (2026-12-25)."""
        root, tried = cli.parser(), 0
        for row in commands.TABLE:
            leaf = commands.leaf(root, row, "en")
            own = {word for action in leaf._actions for word in action.option_strings} & set(commands.PLACE)
            for word in commands.PLACE if own else ():
                with self.subTest(command=row[0], word=word):
                    self.assertIn(word, leaf._option_string_actions)
                    tried += 1
        self.assertGreater(tried, 100)
        with tempfile.TemporaryDirectory() as folder:
            for word in commands.PLACE:
                code, out, err = run("install", "status", word, folder)
                self.assertEqual((code, json.loads(out)["status"]), (0, "NOT_INSTALLED"), word)
            for command in (("install", "--root", folder), ("install", folder)):
                self.assertEqual(json.loads(run(*command)[1])["target"], str(Path(folder).resolve()))
            self.assertEqual(run("start", "--root", folder)[0], 0)

    def test_an_ai_tool_may_be_called_what_its_maker_calls_it(self):
        with tempfile.TemporaryDirectory() as folder:
            code, out, err = run("install", folder, "--host", "antigravity", "--host", "claude-code", "--product", "web", "--apply")
            self.assertEqual((code, json.loads(out)["status"]), (0, "INSTALLED"), out + err)
            self.assertEqual(json.loads((Path(folder) / ".agf/manifest.json").read_text(encoding="utf-8"))["hosts"], ["claude", "gemini"])

    def test_help_at_every_level(self):
        for words in ([], ["--help"], ["help"]):
            code, out, _ = run(*words)
            self.assertEqual((code, len(re.findall(r"^  [a-z]+ ", out, re.M))), (0, 8), words)
        self.assertIn("agf safe push ", run("safe")[1])
        self.assertIn("agf limits give-back", run("limits", "--help")[1])
        self.assertIn("agf make natural voice", run("make", "natural")[1])
        self.assertNotIn("agf make page", run("make", "natural")[1])
        self.assertIn("--repo", run("safe", "push", "--help")[1])
        self.assertIn("agf read cite", run("source", "--help")[1])
        self.assertIn("專案", run("safe", "push", "--help", tongue="zh")[1])

    def test_a_wrong_name_is_answered_with_the_nearest(self):
        for words, right in ((["project", "statsu"], "agf install status"), (["install", "statsu"], "agf install status"), (["check", "trace"], "agf check traces"),
                             (["safe", "remote"], "agf safe push"), (["push"], "agf safe push"), (["statuss"], "agf install status"), (["read", "excerpt"], "agf read text")):
            code, out, err = run(*words)
            self.assertEqual((code, out), (2, ""), words)
            self.assertIn(right, err, words)
        code, _, err = run("read", "table", "x.pdf", "--bogus")
        self.assertEqual(code, 2)
        self.assertIn("agf read table", err)

    def test_a_command_that_was_taken_out_says_what_to_use(self):
        for words, instead in ((["read", "bytes", "a.bin"], "xxd"), (["binary", "dump"], "xxd"), (["make", "diagram", "render", "x.mmd"], "mmdc"), (["check", "bug", "--fixed", "1"], "agf check run"), (["natural", "vote"], "ask")):
            code, out, err = run(*words)
            self.assertEqual((code, out), (2, ""), words)
            self.assertIn(instead, err, words)
        for names in commands.GONE:
            self.assertFalse([name for name in names if tuple(name.split()) in {**commands.BY_NEW, **commands.BY_OLD}])

    def test_a_folder_named_like_an_action_is_written_with_a_dot(self):
        self.assertEqual(commands.resolve(["install", "status"])[0][0], "install status")
        self.assertEqual(commands.resolve(["install", "./status"])[0][0], "install")

    def test_the_language_follows_the_setting_the_profile_and_the_computer(self):
        clean = {key: value for key, value in os.environ.items() if key not in ("AGF_LANG", "LC_ALL", "LC_MESSAGES", "LANG")}
        for more, expected in (({"LANG": "zh_TW.UTF-8"}, "zh"), ({"LANG": "en_US.UTF-8"}, "en"), ({"AGF_LANG": "en", "LANG": "zh_TW.UTF-8"}, "en"), ({"LC_ALL": "zh_TW.UTF-8", "LANG": "C"}, "zh")):
            with mock.patch.dict(os.environ, {**clean, **more}, clear=True):
                self.assertEqual(commands.language(), expected, more)
        from agf import profiles
        file = profiles.user_path()
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text('{"language": "zh-TW"}', encoding="utf-8")
        with mock.patch.dict(os.environ, {"LANG": "C.UTF-8"}):
            os.environ.pop("AGF_LANG", None)
            self.assertEqual(commands.language(), "zh")


if __name__ == "__main__":
    unittest.main()

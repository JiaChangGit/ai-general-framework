"""agf make page review: only statements whose quotes are really in the source count, and nothing goes out unasked."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from agf import page_review

FAKE = """#!{python}
import json, os, pathlib, sys, time
work = pathlib.Path.cwd()
seen = {{"argv": sys.argv[1:], "prompt": sys.stdin.buffer.read().decode(), "files": sorted(p.name for p in work.iterdir()),
         "source": (work / "S.txt").read_text(), "environment": sorted(os.environ)}}
pathlib.Path({record!r}).write_text(json.dumps(seen))
for event in json.loads({events!r}):
    print(json.dumps(event), flush=True)
sys.exit({code})
"""
DONE = {"type": "turn.completed", "usage": {"input_tokens": 5}}
SOURCE = "The operating system must ask before it takes control of a feature.\nFirmware may refuse any request that it does not like.\n"


def ran(command, output=""):
    return {"type": "item.completed", "item": {"type": "command_execution", "command": command, "aggregated_output": output, "exit_code": 0}}


READ = ran("cat S.txt", SOURCE)


def answer(*items, wrap="{}"):
    return {"type": "item.completed", "item": {"type": "agent_message", "text": wrap.format(json.dumps(list(items)))}}


def item(quote, verdict="ok", **other):
    return {"file": "chapter.md", "source": "S", "statement": "a statement", "page": 1, "quote": quote, "verdict": verdict, "why": "", "suggestion": "", **other}


GOOD = item("must ask before it takes control of a feature")
BAD = item("may refuse any request that it does not like", "misleading", why="the page says must", suggestion="Firmware may refuse.")


class PageReviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.page, self.source = self.base / "chapter.md", self.base / "rules.txt"
        self.page.write_text("title: Who is in charge\n\nThe system asks first.\n", encoding="utf-8")
        self.source.write_text(SOURCE, encoding="utf-8")

    def ask(self, *events, code=0, **options):
        fake = self.base / "codex"
        fake.write_text(FAKE.format(python=sys.executable, record=str(self.base / "seen.json"), events=json.dumps(list(events)), code=code), encoding="utf-8")
        fake.chmod(0o755)
        given = {"inputs": [str(self.page)], "source": [f"S={self.source}"], "sources_may_be_sent": True, "focus": None, "model": None, "effort": "high",
                 "timeout": 60, "out": None, "dry_run": False, **options}
        with mock.patch.dict(os.environ, {"AGF_CODEX": str(fake), "SOME_KEY": "x"}):
            return page_review.page_review(argparse.Namespace(**given))

    @unittest.skipIf(os.name == "nt", "the fake codex is a POSIX script")
    def test_statements_are_counted_by_their_quotes(self):
        invented = item("the firmware shall always grant every request", "wrong")
        result = self.ask(READ, answer(GOOD, BAD, invented, {"file": "chapter.md"}, wrap="Here it is:\n```json\n{}\n```"), DONE,
                          out=str(self.base / "answer.json"), focus="Look at who may refuse.")
        self.assertEqual((result["status"], result["compared"], result["unusable_items"]), ("REVIEWED", 2, 1))
        self.assertEqual(result["verdicts"], {"ok": 1, "misleading": 1})
        self.assertEqual([entry["suggestion"] for entry in result["to_decide"]], ["Firmware may refuse."])
        self.assertEqual([entry["quote"] for entry in result["not_counted"]], [invented["quote"]])
        self.assertEqual(result["next_steps"], [], "one quote in three is no reason to ask again")
        self.assertEqual(len(json.loads((self.base / "answer.json").read_text(encoding="utf-8"))), 3)
        seen = json.loads((self.base / "seen.json").read_text())
        self.assertEqual(seen["files"], [".git", "S.txt", "chapter.md"])
        self.assertIn("read-only", seen["argv"])
        self.assertNotIn("SOME_KEY", seen["environment"])
        self.assertIn("Look at who may refuse.", seen["prompt"])
        self.assertEqual(seen["source"].strip(), SOURCE.strip())
        for word in ("PAGE_FILES", "SOURCE_FILES", "SOURCE_NAME", "words below in capitals"):
            self.assertNotIn(word, seen["prompt"])
        mostly = self.ask(READ, answer(GOOD, invented, item("every controller shall answer within one second")), DONE)
        self.assertEqual(mostly["status"], "REVIEWED")
        self.assertIn("2 of 3 quotes are not in the sources", mostly["next_steps"][0])

    @unittest.skipIf(os.name == "nt", "the fake codex is a POSIX script")
    def test_an_answer_that_rests_on_nothing_is_not_a_review(self):
        invented = item("the firmware shall always grant every request")
        cases = {"no list": (READ, {"type": "item.completed", "item": {"type": "agent_message", "text": "All pages are correct."}}, DONE),
                 "invented quotes only": (READ, answer(invented), DONE), "opened nothing": (answer(GOOD), DONE),
                 "a command that opens no source": (ran("echo done", "done\n"), answer(GOOD), DONE),
                 "a command that only names the source": (ran("echo S.txt", "S.txt\n"), ran("ls -l *", "-rw-r--r-- 1 a a 124 Dec 23 S.txt\n"), answer(GOOD), DONE), "an empty list": (READ, answer(), DONE),
                 "did not finish": (READ, answer(GOOD))}
        for name, events in cases.items():
            with self.subTest(name):
                result = self.ask(*events)
                self.assertEqual((result["status"], result["_exit_code"]), ("NOT_A_REVIEW", 1))
                self.assertTrue(result["problems"])
        self.assertEqual(self.ask(READ, answer(GOOD), DONE, code=1)["status"], "NOT_A_REVIEW")

    @unittest.skipIf(os.name == "nt", "the fake codex is a POSIX script")
    def test_part_of_a_source_on_the_screen_is_enough_and_a_page_that_quotes_it_is_not(self):
        for shown in ("2:Firmware may refuse any request that it does not like.\n", "Firmware may refuse any requ", "asks: must ask before it takes control of a feature."):
            with self.subTest(shown):
                self.assertEqual(self.ask(ran("rg -n x", shown), answer(GOOD), DONE)["status"], "REVIEWED")
        quoted = self.page.read_text(encoding="utf-8") + SOURCE.splitlines()[0] + "\n"
        self.page.write_text(quoted, encoding="utf-8")
        self.assertEqual(self.ask(ran("cat chapter.md", quoted), answer(GOOD), DONE)["status"], "NOT_A_REVIEW")
        self.assertEqual(self.ask(READ, answer(GOOD), DONE)["status"], "REVIEWED")
        self.page.write_text(quoted + SOURCE, encoding="utf-8")  # it holds the whole source, so nothing tells the two apart
        self.assertEqual(self.ask(READ, answer(GOOD), DONE)["status"], "REVIEWED")

    @unittest.skipIf(os.name == "nt", "the fake codex is a POSIX script")
    def test_a_page_nobody_looked_at_is_named(self):
        other = self.base / "second.md"
        other.write_text("title: Another\n", encoding="utf-8")
        result = self.ask(READ, answer(GOOD), DONE, inputs=[str(self.page), str(other)])
        self.assertEqual(result["pages_without_a_statement"], ["second.md"])

    def test_the_source_goes_out_only_when_the_user_says_it_may(self):
        result = self.ask(sources_may_be_sent=False)
        self.assertEqual((result["status"], result["_exit_code"]), ("BLOCKED", 5))
        self.assertFalse((self.base / "seen.json").exists())
        self.assertEqual(self.ask(sources_may_be_sent=False, dry_run=True)["status"], "DRY_RUN")
        self.assertFalse((self.base / "seen.json").exists())

    def test_private_text_stops_it(self):
        key = "api_key = '" + "abcdefgh" + "12345678'\n"  # in two parts, so that a scan of this repository does not report it
        for place in (self.page, self.source):
            with self.subTest(place.name):
                before = place.read_text(encoding="utf-8")
                place.write_text(before + key, encoding="utf-8")
                result = self.ask()
                self.assertEqual(result["status"], "BLOCKED")
                self.assertNotIn("abcdefgh", json.dumps(result), "what the line holds is never repeated")
                if place == self.source:
                    self.assertEqual(result["blocked"], [{"file": place.name, "reason": "it holds something that looks like a key", "lines": [before.count("\n") + 1]}])
                place.write_text(before, encoding="utf-8")
        self.assertFalse((self.base / "seen.json").exists())

    def test_a_key_on_the_line_after_its_name_is_located(self):  # Codex review, 2026-12-23: the list was empty
        self.source.write_text(SOURCE + "Bearer\n" + "abcde12345" + "678901234567890\n", encoding="utf-8")
        self.assertEqual(self.ask()["blocked"], [{"file": "rules.txt", "reason": "it holds something that looks like a key", "lines": [3, 4]}])

    def test_the_name_of_a_source_alone_can_stop_it(self):
        named = self.base / "secret-rules.txt"
        named.write_text(SOURCE, encoding="utf-8")
        result = self.ask(source=[f"S={named}"])
        self.assertEqual(result["blocked"], [{"file": named.name, "reason": "its name marks it as private"}])

    def test_a_source_from_a_project_that_allows_no_sending_stops_it(self):  # Codex review, 2026-12-23
        elsewhere = self.base / "client"
        (elsewhere / ".agf").mkdir(parents=True)
        (elsewhere / "rules.txt").write_text(SOURCE, encoding="utf-8")
        modes = lambda folder: "commercial" if Path(folder).name == "client" else "personal"
        with mock.patch.object(page_review.ask, "mode_of", side_effect=modes):
            result = self.ask(source=[f"S={elsewhere / 'rules.txt'}"])
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("rules.txt is commercial", result["meaning"])
        self.assertFalse((self.base / "seen.json").exists())

    def test_wrong_requests(self):
        for options in ({"source": ["S"]}, {"source": [f"S={self.base / 'none.pdf'}"]}, {"source": [f"S={self.source}"] * 2}, {"inputs": [str(self.base / "none.md")]},
                        {"inputs": [str(self.page), str(self.page)]}):
            with self.subTest(options), self.assertRaises(page_review.AgfError):
                self.ask(**options)

    def test_a_quote_from_program_code_is_found_with_its_line(self):
        code = "int a;\n/*\n * The kernel keeps trying\n * until somebody sends a signal.\n */\nint b;\n"
        items = [item("The kernel keeps trying until somebody sends a signal."), item("until nobody sends a signal at all")]
        page_review.compare(items, {"chapter.md": self.page}, {"S": {"path": self.source, "text": code, "pdf": False}})
        self.assertEqual([(entry["quote_is"], entry.get("line")) for entry in items], [("on-the-page", 3), ("not-found", None)])

    def test_quotes_of_a_pdf_are_looked_up_on_their_page(self):
        found = {"citations": [{"problems": []}, {"problems": [{"kind": "quote", "found_on": [7]}]}, {"problems": [{"kind": "quote", "found_on": []}]},
                               {"problems": [{"kind": "quote-too-short"}]}]}
        items = [item(f"quote number {number} of the document", source="S.txt") for number in range(4)]
        with mock.patch.object(page_review.citations, "check", return_value=found):
            page_review.compare(items, {"chapter.md": self.page}, {"S": {"path": self.source, "text": "", "pdf": True}})
        self.assertEqual([entry["quote_is"] for entry in items], ["on-the-page", "on-another-page", "not-found", "not-found"])
        self.assertEqual(items[1]["found_on"], [7])


if __name__ == "__main__":
    unittest.main()

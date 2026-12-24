import json
from argparse import Namespace
from pathlib import Path
import tempfile
import unittest

from agf import health, overview, quotes


class QuotesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        (self.root / "07.md").write_text("他用手掌量牆壁，\n十四掌。\n", encoding="utf-8")
        (self.root / "a.html").write_text("<p>Read <b>Recovery</b> Level &amp; more</p><script>x('hidden words')</script>", encoding="utf-8")

    def look(self, *answers, root=None):
        names = []
        for number, answer in enumerate(answers):
            names.append(str(self.root / f"answer-{number}.json"))
            if answer is not None:
                Path(names[-1]).write_text(answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False), encoding="utf-8")
        return quotes.quotes(Namespace(answers=names, root=str(root or self.root)))

    def test_a_quote_has_to_stand_in_its_file(self):
        good = {"problem": "x", "places": [{"chapter": "07", "quote": "量牆壁，十四掌"}, {"file": "a.html", "quote": "Recovery Level & more"}]}
        self.assertEqual((self.look([good])["status"], self.look([good])["sound"]), ("CLEAN", 1))
        made_up = {"file": "07.md", "quote": "十五掌"}
        result = self.look([good, made_up, {"file": "a.html", "quote": "hidden words"}, {"problem": "no place at all"}, {"file": "08", "quote": "掌"}])
        self.assertEqual([row["item"] for row in result["to_ask_again"]], [2, 3, 4, 5])
        self.assertEqual([row["wrong"][0]["why"] for row in result["to_ask_again"]], ["not in the file", "not in the file", "it gives no file and quote", "no such file"])

    def test_no_quote_slips_through_beside_a_good_one(self):  # Sonnet review, 2026-12-25
        good = {"file": "07.md", "quote": "十四掌"}
        self.assertEqual(self.look([{**good, "places": [{"quote": "十五掌"}]}])["sound"], 0)
        self.assertEqual(self.look([{**good, "places": [{"quote": "量牆壁"}]}])["sound"], 1)
        (self.root / "p.png").write_bytes(b"\x89PNG\xff\xfe")
        result = self.look([{"file": "p.png", "quote": "x"}, good])
        self.assertEqual((result["sound"], result["to_ask_again"][0]["wrong"][0]["why"][:23]), (1, "the file cannot be read"))
        for answer in ('["chapter 7 contradicts chapter 3"]', "I could not open the files [1]."):
            self.assertEqual(len(self.look(answer)["answers_missing"]), 1, answer)

    def test_a_quote_that_goes_wrong_half_way_says_where(self):  # 2026-12-25: a model wrote RFC 793 almost right
        (self.root / "rfc.txt").write_text("requiring a positive\n   acknowledgment (ACK) from the receiving TCP.", encoding="utf-8")
        wrong = self.look([{"file": "rfc.txt", "quote": "requiring a positive acknowledgment (ACK) from the TCP receiving the data"}])["to_ask_again"][0]["wrong"][0]
        self.assertEqual(wrong["differs_from"], "TCP receiving the data")
        self.assertNotIn("differs_from", self.look([{"file": "rfc.txt", "quote": "nothing like it at all"}])["to_ask_again"][0]["wrong"][0])

    def test_missing_answers_are_named_so_that_only_they_are_sent_again(self):
        result = self.look("Here you are:\n" + json.dumps([{"file": "07.md", "quote": "十四掌"}]) + "\nThat is all.", None, "I could not open the file.")
        self.assertEqual((result["sound"], [Path(name).name for name in result["answers_missing"]]), (1, ["answer-1.json", "answer-2.json"]))
        self.assertEqual(self.look([])["status"], "CLEAN")  # nothing found is an answer

    def test_a_file_outside_the_folder_is_not_read(self):
        (self.root / "inner").mkdir()
        self.assertEqual(self.look([{"file": "../07.md", "quote": "十四掌"}], root=self.root / "inner")["to_ask_again"][0]["wrong"][0]["why"], "no such file")

    def test_one_abbreviation_with_two_names(self):  # 2026-12-24: twelve reviews missed nine places where a page took the other meaning
        source, page = self.root / "spec.txt", self.root / "page.txt"
        source.write_text("The Controller Status (CSTS) tells. A Read Recovery Level (RRL) and the Relative Read\nLatency (RRL) differ. The Controller Status (CSTS) again.", encoding="utf-8")
        page.write_text("RRL: Relative Read Latency", encoding="utf-8")
        result = quotes.several(Namespace(source=[str(source)], page=[str(page)]))
        self.assertEqual(result["several_names"], {"RRL": {"read recovery level": 1, "relative read latency": 1}})
        self.assertEqual([(row["short"], row["page_says"]) for row in result["on_the_pages"]], [("RRL", ["relative read latency"])])

    def test_what_every_conversation_reads_first(self):  # 2026-12-25: a hand-off of 48 KB was read before every first word
        (self.root / "CLAUDE.md").write_text("Read `@notes/unused.md` never.\n@notes/HANDOFF.md\n", encoding="utf-8")
        (self.root / "notes").mkdir()
        (self.root / "notes/unused.md").write_text("x" * 90000, encoding="utf-8")
        (self.root / "notes/HANDOFF.md").write_text("@../CLAUDE.md\n" + "字" * 3000, encoding="utf-8")
        self.assertEqual([name for name, _ in health.start_text(self.root)], ["CLAUDE.md", "notes/HANDOFF.md"])
        self.assertIsNone(health.long_start(self.root))
        (self.root / "AGENTS.md").write_text("@~nobody-of-that-name/x.md", encoding="utf-8")
        self.assertIsNone(health.long_start(self.root))
        (self.root / "notes/HANDOFF.md").write_text("字" * 16000, encoding="utf-8")
        self.assertIn("most of it notes/HANDOFF.md (46 KB)", health.long_start(self.root))
        self.assertIn("HANDOFF.md", " ".join(overview.overview([self.root])["long_start"].values()))


if __name__ == "__main__":
    unittest.main()

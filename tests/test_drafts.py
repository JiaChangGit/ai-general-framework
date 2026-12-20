"""agf draft compare and tone: a new part next to finished ones, and habits next to an approved text (round 6)."""
import argparse
from pathlib import Path
import tempfile
import unittest

from agf import drafts
from agf.common import AgfError


class CompareTests(unittest.TestCase):
    def run_on(self, new, finished, **options):
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / "new.md").write_text(new, encoding="utf-8")
            for number, text in enumerate(finished):
                (Path(temp) / f"done{number}.md").write_text(text, encoding="utf-8")
            args = argparse.Namespace(**{"new": str(Path(temp) / "new.md"), "finished": [temp], "name": None, "common": 12, "sentences": 3, "limit": 25, "skip": 0, **options})
            return drafts.compare(args)

    def test_both_statements_about_one_name_stand_side_by_side(self):
        """The case it was made for: a new volume said what a finished one contradicts."""
        result = self.run_on("CQID 有錯，一定回 Completion Queue Invalid。", ["CQID 填 0 或超出範圍是編號無效，還沒建立才是 Completion Queue Invalid。", "這一冊談別的事。"])
        found = {item["name"]: item for item in result["names"]}
        self.assertIn("Completion Queue Invalid", found)
        self.assertEqual(list(found["Completion Queue Invalid"]["finished"]), ["done0.md"])
        self.assertIn("填 0 或超出範圍", found["CQID"]["finished"]["done0.md"][0])

    def test_rare_names_come_first_and_common_ones_are_left_out(self):
        result = self.run_on("SES 和 CQE。", ["SES 決定清除。"] + ["\n".join(f"第 {number} 句談 CQE。" for number in range(20))])
        self.assertEqual(([item["name"] for item in result["names"]], result["too_common"]), (["SES"], 1))
        self.assertEqual([item["name"] for item in self.run_on("SES 和 CQE。", ["\n".join(f"第 {number} 句談 CQE。" for number in range(20))], name="CQE")["names"]], ["CQE"])

    def test_the_english_edition_and_question_numbers_are_not_names(self):
        result = self.run_on("zh: 見 Q35 的 DNR。\nWhere is the DNR bit?", ["DNR 在 Q35 說明。\nWhere is it?"])
        self.assertEqual([item["name"] for item in result["names"]], ["DNR"])

    def test_comparing_with_itself_is_refused(self):
        with self.assertRaises(AgfError):
            self.run_on("DNR。", [])


class ToneTests(unittest.TestCase):
    PLAIN = "controller 先說明自己支援什麼，Host 再決定怎麼用。讀到這些值以後，才去填設定。\n\n" * 12

    def test_a_habit_that_grew_is_reported_with_both_numbers(self):
        heavy = "**為什麼要分兩步？** 因為要先知道能力。\n\n所以先讀，再寫。\n\n" * 12
        with tempfile.TemporaryDirectory() as temp:
            good, bad = Path(temp) / "good.md", Path(temp) / "bad.md"
            good.write_text(self.PLAIN, encoding="utf-8")
            bad.write_text(heavy, encoding="utf-8")
            result = drafts.tone(argparse.Namespace(texts=[str(good), str(bad)], like=[str(good)], margin=1.0))
        self.assertEqual((result["status"], result["_exit_code"]), ("DRIFTED", 1))
        self.assertEqual(result["texts"]["good.md"], "close to the approved text")
        self.assertIn("段首粗體", result["texts"]["bad.md"])
        self.assertIn("approved text: 0.0", result["texts"]["bad.md"]["「所以」開頭"])

    def test_tables_code_and_the_other_language_are_not_prose(self):
        text = "---\ntitle: x\n---\n# 標題\n| 一 | 二 |\n```\n所以 code\n```\n這一句算在裡面。\nThis line is English.\n"
        self.assertEqual(drafts.prose(text).strip(), "這一句算在裡面。")

    def test_too_little_text_is_refused(self):
        with self.assertRaises(AgfError):
            drafts.habits("太短了。")


if __name__ == "__main__":
    unittest.main()

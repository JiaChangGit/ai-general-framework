"""agf page: one text file becomes a teaching page, and what would look wrong or cite wrongly is found before that."""
import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from agf import citations, pages
from agf.common import AgfError

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "templates/pages/example.md"
SERIES = ROOT / "templates/pages/series.json"
VOID = {"meta", "rect", "path", "br"}


class Tree(HTMLParser):
    def __init__(self):
        super().__init__()
        self.open, self.ids, self.targets, self.wrong = [], [], [], []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        self.ids += [values["id"]] if "id" in values else []
        self.targets += [values["href"][1:]] if values.get("href", "").startswith("#") else []
        if tag not in VOID:
            self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if not self.open or self.open.pop() != tag:
            self.wrong.append(tag)


def drawing(*lines, size="400 200"):
    return pages._drawing(f"{size} | a drawing", list(lines), 1)


def problems(*lines, **size):
    return [message for _, message in pages.layout(drawing(*lines, **size))]


class PageTests(unittest.TestCase):
    def setUp(self):
        hold = tempfile.TemporaryDirectory()
        self.addCleanup(hold.cleanup)
        self.folder = Path(hold.name)
        self.series = pages.settings(SERIES)
        self.text = EXAMPLE.read_text(encoding="utf-8")

    def build(self, **given):
        values = {"input": str(EXAMPLE), "out": str(self.folder / "out.html"), "series": None, "edition": None, "fragment": False, "force": True, **given}
        result = pages.build(argparse.Namespace(**values))
        return result, Path(values["out"]).read_text(encoding="utf-8")

    def changed(self, old, new):
        self.assertIn(old, self.text)
        path = self.folder / "page.md"
        path.write_text(self.text.replace(old, new, 1), encoding="utf-8")
        return str(path)

    def check(self, path, **given):
        return pages.check(argparse.Namespace(**{"input": path, "series": str(SERIES), "pdf": [], "conditions": False, **given}))

    def test_the_example_builds_into_a_whole_page_that_loads_nothing(self):
        result, text = self.build()
        tree = Tree()
        tree.feed(text)
        self.assertEqual((tree.wrong, tree.open), ([], []))
        self.assertEqual(len(tree.ids), len(set(tree.ids)))
        self.assertLessEqual(set(tree.targets), set(tree.ids))
        self.assertNotIn("drawing_problems", result)
        self.assertNotRegex(text, r"(?:src|href)=\"(?:https?:)?//(?!example\.org)|@import|url\((?!#)")
        self.assertIn("範例規格 1.0 §2.1（3 頁）", text)
        self.assertNotIn("the sender shall wait", text, "the words are for checking only")

    def test_an_edition_and_a_fragment(self):
        _, text = self.build(edition="en")
        self.assertIn('<html lang="en">', text)
        self.assertIn("<title>How parcels do not get lost", text)
        _, text = self.build(fragment=True)
        self.assertTrue(text.startswith("<header>"))
        self.assertNotIn("<style>", text)
        with self.assertRaisesRegex(AgfError, "no edition 'zh'"):
            self.build(edition="zh")

    def test_the_example_command_writes_files_that_build(self):
        made = pages.example(argparse.Namespace(folder=str(self.folder / "new")))
        self.assertEqual(self.build(input=made["files"][0], out=str(self.folder / "x.html"))[0]["status"], "BUILT")
        with self.assertRaises(AgfError):
            pages.example(argparse.Namespace(folder=str(self.folder / "new")))

    def test_what_the_writer_typed_is_text_and_not_markup(self):
        path = self.changed("先看架子，再交包裹", "a <script>x</script> & `<b>3個</b>`")
        text = self.build(input=path, series=str(SERIES))[1]
        self.assertIn("a &lt;script&gt;x&lt;/script&gt; &amp; <code>&lt;b&gt;3個&lt;/b&gt;</code>", text)
        for target in ("javascript:alert(1)", "data:text/html,x", "JavaScript:x"):
            with self.subTest(target=target), self.assertRaisesRegex(AgfError, "a link goes to"):
                self.build(input=self.changed("已經放滿", f"[x]({target})"), series=str(SERIES))
        text = self.build(input=self.changed("已經放滿", "[[Q7]] 和 [說明](more.html#a)"), series=str(SERIES))[1]
        self.assertIn('<a href="https://example.org/questions.html#q-007">Q7</a>', text)

    def test_review_the_series_file_cannot_add_markup_or_script_links(self):
        series = json.loads(SERIES.read_text(encoding="utf-8"))
        path = self.folder / "s.json"
        path.write_text(json.dumps({**series, "links": {"X": "javascript:alert(1)", "Y": "data:text/html,{n}"}}), encoding="utf-8")
        for name in ("X", "Y3"):
            with self.subTest(name=name), self.assertRaisesRegex(AgfError, "a link goes to"):
                self.build(input=self.changed("已經放滿", f"[[{name}]]"), series=str(path))
        mark = "<b>x</b>"
        path.write_text(json.dumps({**series, "edition": mark, "labels": {name: mark for name in pages.WORDS["zh"]},
                                    "sources": {"R": {"name": mark}}, "editions": {"en": mark}}), encoding="utf-8")
        self.assertNotIn(mark, self.build(series=str(path))[1])
        self.assertNotIn(mark, self.build(series=str(path), edition="en")[1])

    def test_mistakes_in_the_file_name_their_line(self):
        for old, new, message in (("--- confuse", "--- confused", r"line 33: unknown block 'confused'"), ("@ R §2.1 3", "@ X §2.1 3", "line 31: source X is not in"),
                                  ("@ R §2.1 3", "@ R §2.1", "line 31: a source line reads"), ("| 還有空位 |", "| 還有 | 空位 |", "line 26: a table needs"),
                                  ("box a 20", "bax a 20", "line 13: cannot read"), ("\" soft\nbox b", "\" sofd\nbox b", "unknown style 'sofd'"),
                                  ("架子滿了，包裹會被退回 | ", "", "line 34: every line of confuse takes two cells"), ("--- check", "--- next", "missing: check"),
                                  ("--- story\n", "--- story\n@ R §2.1 3 | 什麼 | words\n", "a source line belongs to a section .* under --- story"),
                                  ("| 還有空位 |", "| 還有\ufffd位 |", "line 28: a character is broken"),
                                  ("title: ", "name: ", "the header needs a title")):
            with self.subTest(new=new), self.assertRaisesRegex(AgfError, message):
                self.build(input=self.changed(old, new), series=str(SERIES))

    def test_the_limits_of_a_series_are_reported(self):
        def kinds(old, new):
            return [(item["kind"], item["line"]) for item in self.check(self.changed(old, new))["findings"]]

        self.assertEqual(kinds("已經放滿", "已經放滿"), [])
        self.assertEqual(kinds("寄件人先知道", "寄件人**先**知道"), [("bold", 23)])
        self.assertEqual(kinds("還有空位 |", "0x1F |"), [("avoid", 28)])
        self.assertEqual(kinds("@ R §2.1 3 | 什麼時候可以交下一件 | the sender shall wait until space is available", ""), [("sources", 23)])
        self.assertEqual(kinds("caption 圖 1", "caption 圖 2"), [("figures", 1), ("figures", 24)])
        self.assertEqual(kinds("box a 20 40 180", "box a 20 40 60"), [("drawing", 13)])

    def test_a_drawing_that_looks_right_has_no_problems(self):
        self.assertEqual(problems('box a 10 10 380 180 "" soft', 'box b 30 40 150 60 "1 送出\\n等回覆" accent', "line 180 70 260 70 arrow", 'text 270 74 "回覆"', "caption x"), [])
        self.assertEqual(problems("line 10 50 390 50", 'box a 100 30 80 40 "蓋住線"'), [], "a box drawn later hides the line")
        self.assertEqual(problems("line 50 10 50 58 arrow", 'box a 20 60 200 120 ""'), [], "the arrow ends at the box")
        self.assertEqual(problems('box a 10 10 100 40 "一"', 'box b 60 20 100 40 "" soft over'), [], "overlapping on purpose")

    def test_what_would_look_wrong_in_a_drawing_is_named(self):
        for lines, message in (
                (['box a 10 10 60 40 "太長的文字放不下"'], "wide and its box 60"),
                (['box a 10 10 100 40 "一\\n二\\n三"'], "of height and its box has 40"),
                (['text 350 50 "超出右邊的文字"'], "runs out of the drawing"),
                (["line 10 10 500 10"], "the line runs out"),
                (["box a 350 10 100 40 \"\""], "the box runs out"),
                (['text 10 50 "第一段文字"', 'text 40 54 "第二段"'], "「第二段」 lies on 「第一段文字」"),
                (['box a 100 30 80 40 "方塊"', 'text 60 54 "壓到方塊的邊"'], "crosses the edge of the box in line 2"),
                (['box a 100 30 80 40 "方塊"', "line 10 50 390 50"], "the line runs through 「方塊」"),
                (['text 100 54 "字"', "line 90 90 130 10 dash"], "the line runs through 「字」"),
                (["line 50 10 50 100 arrow", 'box a 20 60 200 120 "" soft'], "tip is hidden under the box in line 3"),
                (["line 50 100 50 10 both", 'box a 20 60 200 120 "" soft'], "tip is hidden under the box in line 3"),
                (['box a 10 10 100 40 "一"', 'box b 60 20 100 40 ""'], "overlaps the one in line 2")):
            with self.subTest(lines=lines):
                self.assertTrue(any(message in found for found in problems(*lines)), problems(*lines))

    def test_an_arrow_may_point_both_ways(self):
        for style, start, end in (("both", 1, 1), ("both accent", 1, 1), ("arrow", 0, 1), ("", 0, 0)):
            with self.subTest(style=style):
                drawn = pages.draw(drawing(f"line 10 10 90 10 {style}"), "k", pages.WORDS["zh"], "zh")
                self.assertEqual((drawn.count("marker-start="), drawn.count("marker-end=")), (start, end))
        self.assertIn('orient="auto-start-reverse"', pages.draw(drawing("line 10 10 90 10 both"), "k", pages.WORDS["zh"], "zh"))

    def test_a_line_may_bend(self):
        self.assertIn('d="M10 10 L50 10 L50 60"', pages.draw(drawing("line 10 10 50 10 50 60 arrow"), "k", pages.WORDS["zh"], "zh"))
        with self.assertRaises(pages.PageError):
            drawing("line 10 10 50 arrow")
        for size in ("-30 20", "30 0"):
            with self.subTest(size=size), self.assertRaisesRegex(pages.PageError, "more than 0"):
                drawing(f'box a 100 50 {size} ""')

    def test_the_bits_of_a_register_follow_each_other(self):
        words = pages.WORDS["zh"]
        self.assertIn("bits 31:8 保留=0，bits 7:0 OPC=02h", pages.bits("CDW0", ["31:8 保留 0", "7:0 OPC 02h"], 1, "k", words, "zh"))
        with self.assertRaisesRegex(pages.PageError, "line 3: bit 6 does not follow bit 8"):
            pages.bits("CDW0", ["31:8 保留 0", "6:0 OPC 02h"], 1, "k", words, "zh")

    def test_every_source_is_compared_with_its_pdf(self):
        pdf = self.folder / "spec.pdf"
        pdf.write_bytes(b"%PDF-")
        text = [["one", "two", "2.1 Space\nIf the shelf is full, the sender shall wait until space is available.\n", "four"]]
        with mock.patch.object(citations, "_readings", lambda *_: text), mock.patch.object(citations, "_tree", lambda *_: [{"level": 1, "title": "2.1 Space", "page": 3, "end": 3}]):
            result = self.check(str(EXAMPLE), pdf=[f"R={pdf}"], conditions=True)
            self.assertEqual((result["status"], result["findings"]), ("CLEAN", []))
            self.assertIn("If the shelf is full", json.dumps(result["conditions"]))
            wrong = self.check(self.changed("@ R §2.1 3", "@ R §2.1 4"), pdf=[f"R={pdf}"])
            self.assertEqual({item["kind"] for item in wrong["findings"]}, {"source-section", "source-quote"})
            ahead = json.loads(SERIES.read_text(encoding="utf-8"))
            ahead["sources"]["R"]["offset"] = 1
            (self.folder / "series.json").write_text(json.dumps(ahead), encoding="utf-8")
            printed = self.check(str(EXAMPLE), pdf=[f"R={pdf}"], series=str(self.folder / "series.json"))
            self.assertIn("The quote is not on page 3; it is on page 2.", [item["message"] for item in printed["findings"]])
        self.assertEqual(self.check(str(EXAMPLE))["not_compared"], {"R": "1 places, no PDF given"})
        with self.assertRaisesRegex(AgfError, "--pdf takes NAME=FILE"):
            self.check(str(EXAMPLE), pdf=["Z=x.pdf"])

    def test_a_series_file_is_checked(self):
        path = self.folder / "series.json"
        for value, message in (({"langs": "zh"}, "these keys"), ({"lang": "fr"}, "lang is one of"), ({"colours": {"accent": ["red", "blue"]}}, "colours takes")):
            path.write_text(json.dumps(value), encoding="utf-8")
            with self.subTest(value=value), self.assertRaisesRegex(AgfError, message):
                pages.settings(path)
        self.assertEqual(pages.settings(None)["labels"]["story"], "情境")


if __name__ == "__main__":
    unittest.main()

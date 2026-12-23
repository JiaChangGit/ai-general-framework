"""agf source cite: does a citation's quote, printed page label and figure number match the page it names (S24)."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

from agf import citations
from agf.common import AgfError

HEAD = "Example Specification, Revision 2\n\n"
PAGES = [
    HEAD + "List of Figures\nFigure 7: Retry Timing ............ 2\nFigure 8: Status Values .......... 3\n\n                i\n",
    HEAD + "4.1 Retry\nThe controller shall wait for the delay in Figure 7 and shall not retry more than\nthree times. The delay is in units of 100 milli-\nseconds.\n"
    + "Figure 7: Retry Timing\n131:130   Delay Time 2\n\n                1\n",
    HEAD + "Figure 7: Retry Timing\n133:132   Delay Time 3\nA status of ‘84h’ means that a format is in progress and that the host may try\n\n                2\n",
    HEAD + "Figure 8: Status Values\nagain later. Values 90h to BFh are reserved.\n\n                3\n",
    "\n",
]


def pages(*_):
    return [PAGES]


class CiteTests(unittest.TestCase):
    def check(self, **citation):
        with mock.patch.object(citations, "_readings", pages):
            return citations.check(Path("spec.pdf"), [citation])["citations"][0]

    def kinds(self, **citation):
        return [problem["kind"] for problem in self.check(**citation)["problems"]]

    def test_a_citation_that_matches_has_no_problem(self):
        self.assertEqual(self.kinds(page=2, quote="shall not retry more than three times", printed="1", figure="7"), [])
        self.assertEqual(self.kinds(page=3, quote="A status of '84h' means that a format", printed="2", figure="Figure 7"), [], "quote marks may differ in shape")
        self.assertEqual(self.kinds(page=2, quote="The controller shall wait ... units of 100 milli-seconds"), [], "an ellipsis leaves text out")

    def test_a_quote_on_another_page_says_which(self):
        result = self.check(page=3, quote="shall not retry more than three times")
        self.assertEqual([item["kind"] for item in result["problems"]], ["quote"])
        self.assertEqual(result["problems"][0]["found_on"], [2])

    def test_a_changed_word_number_or_order_is_not_a_quote(self):
        for quote in ("shall not retry more than four times", "Values 90h to BEh are reserved", "units of 100 milli-seconds ... The controller shall wait"):
            with self.subTest(quote=quote):
                result = self.check(page=2 if "BEh" not in quote else 4, quote=quote)
                self.assertEqual((result["problems"][0]["kind"], result["problems"][0]["found_on"]), ("quote", []))

    def test_a_quote_may_run_on_to_the_next_page(self):
        self.assertEqual(self.kinds(page=3, quote="that the host may try again later. Values 90h"), [])
        self.assertEqual(self.kinds(page=2, quote="that the host may try again later. Values 90h"), ["quote"])

    def test_a_very_short_quote_proves_nothing(self):
        self.assertEqual(self.kinds(page=2, quote="the delay"), ["quote-too-short"])

    def test_a_short_chinese_sentence_counts_only_when_no_other_page_has_it(self):
        text = ["本計畫由各機關分年辦理。\n推動期間自明年起算共計三年。\n", "各機關應指定專人負責。\n本計畫由各機關分年辦理。\n"]
        with mock.patch.object(citations, "_readings", lambda *_: [text]):
            problems = lambda **citation: citations.check(Path("plan.pdf"), [citation])["citations"][0]["problems"]
            self.assertEqual(problems(page=1, quote="推動期間自明年起算共計三年。"), [])
            repeated = problems(page=1, quote="本計畫由各機關分年辦理。")[0]
            self.assertEqual((repeated["kind"], repeated["found_on"]), ("quote-too-short", [2]))
            self.assertIn("also on page 2", repeated["message"])
            self.assertEqual(problems(page=2, quote="推動期間自明年起算共計三年。")[0]["found_on"], [1])
            self.assertEqual(problems(page=1, quote="推動期間自明年起算共計五年。")[0]["kind"], "quote")
            self.assertEqual(problems(page=1, quote="推動期間自明年")[0]["kind"], "quote-too-short")

    def test_text_read_from_pictures_is_named_when_a_quote_is_refused(self):
        def facts(line):
            return mock.patch.object(citations.subprocess, "run", return_value=mock.Mock(stdout=line.encode()))

        with mock.patch.object(citations.shutil, "which", return_value="pdfinfo"):
            for line, expected in (("Creator:         OCRmyPDF 17 / Tesseract OCR 5.5.0\n", True), ("Producer: Adobe Acrobat Paper Capture Plug-in\n", True), ("Creator: Acrobat Capture 3.0\n", True),
                                   ("Title: OCR in practice\nProducer: LaTeX\n", False)):
                with self.subTest(line=line), facts(line):
                    self.assertEqual(citations._from_ocr(Path("scan.pdf")), expected)

    def test_a_picture_over_the_whole_page_means_its_text_was_read_from_it(self):
        page = "Producer: Office Scanner 7\nPage   47 size: 610 x 792 pts\n"
        head = "page   num  type   width height color comp bpc  enc interp  object ID x-ppi y-ppi size ratio\n----\n"
        rows = {"whole page": ("  47     0 image    2544  3300  gray    1   1  ccitt  no       322  0   300   300 78.5K 7.7%\n", True),
                "turned scan": ("  47     0 image    3300  2544  gray    1   1  ccitt  no       322  0   300   300 78.5K 7.7%\n", True),
                "small figure": ("  47     0 image     809   301  rgb     3   8  image  no        10  0   164   166 63.1K 8.8%\n", False),
                "wide banner": ("  47     0 image    2544   600  rgb     3   8  image  no        10  0   300   300 63.1K 8.8%\n", False),
                "no picture": ("", False), "inline picture without sizes": ("  47     0 image       -     -  -\n", False)}
        for name, (row, expected) in rows.items():
            def run(command, **_):
                self.assertEqual(command[1:5], ["-f", "47", "-l", "47"])
                return mock.Mock(stdout=(page if "pdfinfo" in command[0] else head + row).encode())
            with self.subTest(name), mock.patch.object(citations.shutil, "which", side_effect=lambda tool: tool), mock.patch.object(citations.subprocess, "run", side_effect=run):
                self.assertEqual(citations._from_ocr(Path("scan.pdf"), 47), expected)

    def test_one_scanned_page_among_the_refused_quotes_is_enough_for_the_notice(self):  # Codex review, 2026-12-23
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        listed, pdf = Path(folder.name) / "quotes.json", Path(folder.name) / "spec.pdf"
        pdf.touch()
        listed.write_text(json.dumps([{"page": 1, "quote": "words that stand on no page of this file"}, {"page": 2, "quote": "other words that stand nowhere in it"}]), encoding="utf-8")
        for scanned, expected in (({2}, True), ({1}, True), (set(), False), ({3}, False)):
            with self.subTest(scanned=scanned), mock.patch.object(citations, "_from_ocr", lambda _, page=1: page in scanned), \
                    mock.patch.object(citations, "_readings", pages):
                result = citations.run(argparse.Namespace(input=str(pdf), list=str(listed), page=None, section=None, quote=None, printed=None, figure=None, field=None))
                self.assertEqual((result["status"], "text_from_ocr" in result), ("MISMATCH", expected))

    def test_the_only_scanned_page_may_come_late_in_a_long_list(self):  # Codex review, 2026-12-24
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        listed, pdf = Path(folder.name) / "quotes.json", Path(folder.name) / "spec.pdf"
        pdf.touch()
        listed.write_text(json.dumps([{"page": 1, "quote": f"words number {n} that stand on no page"} for n in range(60)] + [{"page": 2, "quote": "other words that stand nowhere in it"}]), encoding="utf-8")
        asked = []
        with mock.patch.object(citations, "_from_ocr", lambda _, page=1: asked.append(page) or page == 2), mock.patch.object(citations, "_readings", pages):
            result = citations.run(argparse.Namespace(input=str(pdf), list=str(listed), page=None, section=None, quote=None, printed=None, figure=None, field=None))
        self.assertIn("text_from_ocr", result)
        self.assertEqual(asked, [1, 2])  # each page once

    def test_the_printed_label_is_compared_not_the_file_page(self):
        result = self.check(page=2, quote="shall not retry more than three times", printed="2")
        self.assertEqual((result["problems"][0]["kind"], result["problems"][0]["printed"]), ("printed-page", "1"))
        self.assertEqual(self.kinds(page=1, quote="Figure 8: Status Values", printed="i"), [])

    def test_a_figure_on_another_page_says_where_it_is(self):
        result = self.check(page=3, quote="A status of ‘84h’ means that a format", figure="8")
        self.assertEqual((result["problems"][0]["kind"], result["problems"][0]["found_on"]), ("figure", [4]))
        self.assertEqual(self.check(page=3, quote="A status of ‘84h’ means that a format", figure="9")["problems"][0]["found_on"], [])

    def test_pages_in_a_row_are_written_as_a_range(self):
        self.assertIn("it is on page 2-3.", self.check(page=4, quote="again later. Values 90h to BFh", figure="7")["problems"][0]["message"])

    def test_the_list_of_figures_is_not_where_a_figure_is(self):
        self.assertEqual(self.check(page=1, quote="Figure 8: Status Values", figure="7")["problems"][0]["found_on"], [2, 3])

    def test_a_page_that_does_not_exist_or_has_no_text(self):
        self.assertEqual(self.kinds(page=9, quote="shall not retry more than three times"), ["page"])
        self.assertEqual(self.kinds(page=5, quote="shall not retry more than three times"), ["no-text"])

    def on(self, texts, **citation):
        with mock.patch.object(citations, "_readings", lambda *_: [texts]):
            return citations.check(Path("spec.pdf"), [citation])["citations"][0]["problems"]

    def test_review_a_word_split_at_a_line_end_is_whole_in_the_quote(self):
        self.assertEqual(self.on(["the controller main-\ntains the previous set-\ntings of the Non-\nOperational state\n"], page=1,
                                 quote="the controller maintains the previous settings of the Non-Operational state"), [])

    def test_review_captions_without_a_colon_short_and_chinese_ones_are_found(self):
        for caption, figure in (("Figure 3 Pump layout", "3"), ("Figure 3 \u2013 Pump layout", "3"), ("Fig. 3: Pump", "Fig. 3"), ("Fig. 3. Pump", "3"), ("圖 3 泵浦配置", "圖 3"),
                                ("表 2：狀態", "表 2"), ("Table A-1: Codes", "Table A-1"), ("Tab. 2: Codes", "Table 2")):
            with self.subTest(caption=caption):
                self.assertEqual(self.on([caption + "\nthe pump is rated for 250 bar at most\n"], page=1, quote="the pump is rated for 250 bar at most", figure=figure), [])
        self.assertEqual([item["kind"] for item in self.on(["Figure 3 shows that the pump is rated for 250 bar\n", "Figure 3: Pump\n"], page=1,
                                                           quote="shows that the pump is rated for 250 bar", figure="3")], ["figure"], "a sentence is not a caption")
        self.assertEqual([item["kind"] for item in self.on(["Figure 1: Pump\nthe pump is rated for 250 bar at most\n"], page=1,
                                                           quote="the pump is rated for 250 bar at most", figure="Table A-1")], ["figure"])

    def test_the_sentences_that_limit_a_quote_are_shown(self):
        page = ("Some software depends on reading all ones. A Root Complex intended for use with software that depends on this value must synthesize it. "
                "The register is eight bits wide. • Unless the device is ready, software waits 100 ms. Page 4 follows. A. B. C. Only this one is too far away.")
        found = citations.conditions(page, "must synthesize it")
        self.assertEqual([sentence[:20] for sentence in found], ["A Root Complex inten", "• Unless the device "])
        self.assertEqual(citations.conditions(page, "words that are not there"), [])
        self.assertEqual(citations.conditions("控制器會回報。除非主機先設定，否則不會回報。", "控制器會回報"), ["除非主機先設定，否則不會回報。"])

    def test_the_list_after_a_quote_that_ends_with_a_colon_is_shown(self):
        page = ("Software may retry. Software must ensure that the following conditions are met before margining: • The rate is 16.0 GT/s. • The width includes the Lanes. "
                "• The Port stays in D0. • Power saving is off. • Speed changes are off. • Width changes are off. The commands follow. • Not in the list.")
        found = citations.conditions(page, "the following conditions are met")
        self.assertEqual([sentence[:18] for sentence in found], ["Software must ensu", "• The rate is 16.0", "• The width includ", "• The Port stays i", "• Power saving is ", "• Speed changes ar", "• Width changes ar"])
        self.assertEqual(len(citations.conditions(page, "the following conditions are met", items=2)), 3)
        for page in ("The following conditions are met: 1. The rate is 16.0 GT/s. 2. The Port is in D0. 3. Power saving is off. Then software proceeds.",
                     "The following conditions are met:\n a) the rate is 16.0 GT/s;\n b) the Port is in D0; and\n c) power saving is off.\nThen software proceeds."):
            with self.subTest(page=page):
                self.assertEqual([sentence[:2] for sentence in citations.conditions(page, "The following conditions are met")], ["Th", "a)", "b)", "c)"] if "b)" in page else ["Th", "1.", "2.", "3."])
        self.assertEqual(citations.conditions("The bit is Set to 1. If the bit is Clear, nothing is sent.", "The bit is Set to 1"), ["If the bit is Clear, nothing is sent."])
        self.assertEqual(citations.conditions("The register has two parts: the first is a number. It counts up.", "The register has two parts"), [])

    def test_a_footnote_belongs_to_the_heading_where_its_number_is(self):
        text = [["4.1 Status\nReceiver Error 166 RW1C\n4.2 Mask\nA masked error is not sent.\n166. For historical reasons, this bit is optional.\n167. No mark for this note is on the page.\nPage 9"]]
        tree = [{"level": 1, "title": "4.1 Status", "page": 1, "end": 1}, {"level": 1, "title": "4.2 Mask", "page": 1, "end": 1}]

        def problems(section, quote):
            with mock.patch.object(citations, "_readings", lambda *_: text), mock.patch.object(citations, "_tree", lambda _: tree):
                return [problem["message"] for problem in citations.check(Path("x.pdf"), [{"page": 1, "section": section, "quote": quote}])["citations"][0]["problems"]]

        self.assertEqual(problems("4.1", "For historical reasons, this bit is optional"), [])
        self.assertIn("under 4.1 Status, not under 4.2", problems("4.2", "For historical reasons, this bit is optional")[0])
        self.assertIn("under 4.2 Mask, not under 4.1", problems("4.1", "No mark for this note is on the page")[0], "without a mark, the place in the text decides")

    def test_captions_with_a_link_mark_are_found_and_sentences_are_not(self):
        for text in ("\u00a7 Table 7-7 Header Type Register", "Table 7-10\u00a7Expansion ROM", "Table 7-4 \u00a7", "Table 7-9\n\u00a7 Memory Base",
                     "Table\n     \u00a7 7-138 Correctable Error Status Register", "Figure \u00a7\n2-19 32-bit Address Routing".replace("Figure", "Table"), "Table\u00a77-49 Message Control",
                     "Table 7-71 16.0 GT/s First Retimer\n   \u00a7 Mismatch Status Register", "Table 8-13 2.5 and 5.0 GT/s Margining \u00a7\nVoltage Levels"):
            with self.subTest(text=text):
                number = citations._figure(text)[2]
                self.assertEqual(citations._captions([["nothing", text]], citations.TABLE, number), [2])
        for text in ("\u00a7 Table 7-7 defines the register", "in \u00a7 Table 7-7. The field", "\u00a7 Table 7-7. The field", "\u00a7 Table 7-77 Other",
                     "Table 7-7 16 rows are listed in\n\u00a7 Section 4", "Table \u00a7 7-77 Other", "Table \u00a7 7-7.1 Other"):
            with self.subTest(text=text):
                self.assertEqual(citations._captions([[text]], citations.TABLE, "7-7"), [])

    def test_a_table_goes_on_over_pages_that_do_not_repeat_its_caption(self):
        # Figure 338 of the NVMe Base Specification repeats its caption on 38 of 43 pages.
        head, row = "Figure 5: Long Table\n", "131:130 the delay time in units of 100 milliseconds\n"
        pages = [head + row, row, row, head + row, row, row, row, head + row]
        quote = "the delay time in units of 100 milliseconds"
        self.assertEqual(self.on(pages, page=2, quote=quote, figure="5"), [])
        self.assertEqual(self.on(pages, page=6, quote=quote, figure="5")[0]["found_on"], [1, 2, 3, 4, 8])

    def test_a_long_title_without_dots_in_a_list_of_figures_is_not_a_caption(self):
        listed = "".join(f"Figure {number}: Title ............ {number}\n" for number in range(1, 7))
        pages = [listed + "Figure 9: A title so long that its dots are on the next line\n", "Figure 9: A title\nthe pump is rated for 250 bar at most\n"]
        self.assertEqual(citations._captions([pages], citations.FIGURE, "9"), [2])

    def test_review_halves_from_anywhere_do_not_make_a_quote(self):
        filler = "Other text that is not part of the sentence. " * 30
        pages = [f"Pump casing shall be rated for 250 bar.\n{filler}\n", f"{filler}\nSeal type: double mechanical.\n"]
        self.assertEqual([item["kind"] for item in self.on(pages, page=1, quote="Pump casing shall be rated for 250 bar. Seal type: double mechanical.")], ["quote"])

    def test_review_a_quote_that_began_on_the_page_before_says_so(self):
        problem = self.check(page=4, quote="that the host may try again later. Values 90h")["problems"][0]
        self.assertEqual((problem["kind"], problem["found_on"]), ("quote", [3]))

    def test_review_words_made_of_roman_letters_are_not_page_numbers(self):
        self.assertIsNone(citations._label("Civil\nthe text\nmild\n"))
        self.assertEqual(citations._label("the text\nxiv\n"), "xiv")

    def test_review_a_label_with_a_prefix_is_not_the_bare_number(self):
        self.assertEqual(self.kinds(page=2, quote="shall not retry more than three times", printed="A-1"), ["printed-page"])
        self.assertEqual(self.kinds(page=2, quote="shall not retry more than three times", printed="p. 1"), [])
        self.assertEqual(self.kinds(page=2, quote="shall not retry more than three times", printed="第 1 頁"), [])

    def test_review_a_list_that_names_no_citation_of_this_file_is_an_error(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "c.json"
            good = {"page": 2, "quote": "shall not retry more than three times"}
            for items in ([], [{**good, "document": "other.pdf"}], [{**good, "page": 2.9}], [{**good, "page": None}], ["x"]):
                with self.subTest(items=items), self.assertRaises(AgfError):
                    path.write_text(json.dumps(items), encoding="utf-8")
                    self.run_command(list=str(path))
            path.write_text(json.dumps([{**good, "document": "C:\\docs\\Spec.PDF", "page": "2"}]), encoding="utf-8")
            self.assertEqual(self.run_command(list=str(path))["status"], "MATCH")

    def test_a_place_can_be_cited_without_a_quote(self):
        self.assertEqual(self.kinds(page=2, figure="7"), [])
        self.assertEqual(self.kinds(page=(2, 3), figure="7", fields=["Delay"]), [])
        self.assertEqual(self.kinds(page=2, figure="8"), ["figure"])
        self.assertEqual(self.kinds(page=2), ["quote-too-short"], "a page alone says nothing that can be checked")

    def test_a_field_that_stands_on_another_page_of_the_table_is_found(self):
        wide = [HEAD + "Figure 9: Limits\nMaximum Size (MAXS): the largest size.\n", HEAD + "Figure 9: Limits\nMinimum Size (MINS): see MAXS.\n",
                HEAD + "Text about (MINS) elsewhere.\n"]
        with mock.patch.object(citations, "_readings", lambda *_: [wide]):
            found = citations.check(Path("spec.pdf"), [{"page": 1, "figure": "9", "fields": ["MAXS", "MINS", "MAX"]},
                                                       {"page": (1, 2), "figure": "9", "fields": ["MAXS", "MINS"]}])["citations"]
        self.assertEqual([(item["field"], item["found_on"]) for item in found[0]["problems"]], [("MINS", [2]), ("MAX", [])])
        self.assertEqual((found[1]["page"], found[1]["problems"]), ("1-2", []))

    def test_a_quote_may_stand_on_any_page_of_a_range(self):
        self.assertEqual(self.kinds(page=(1, 3), quote="shall not retry more than three times"), [])
        self.assertEqual(self.kinds(page=(3, 4), quote="shall not retry more than three times"), ["quote"])
        self.assertEqual(self.kinds(page=(4, 9), quote="shall not retry more than three times"), ["page"])

    def test_pages_are_numbers_or_ranges(self):
        self.assertEqual(self.run_command(page="2-3", figure="7")["place_only"], 1)
        for wrong in ("3-2", "x", "2,3", ""):
            with self.subTest(page=wrong), self.assertRaises(AgfError):
                self.run_command(page=wrong, figure="7")

    def run_command(self, **given):
        values = {"input": "spec.pdf", "page": None, "section": None, "quote": None, "printed": None, "figure": None, "field": None, "list": None, **given}
        with mock.patch.object(citations, "_readings", pages), mock.patch.object(Path, "is_file", return_value=True):
            return citations.run(argparse.Namespace(**values))

    def test_a_list_is_checked_in_one_call_and_other_documents_are_left_out(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "c.json"
            path.write_text(json.dumps([
                {"pdf_page": 2, "quote": "shall not retry more than three times", "printed_page": 1, "figure": ""},
                {"pdf_page": 3, "quote": "A status of ‘84h’ means that a format", "figure": "8", "document": "spec.pdf"},
                {"pdf_page": 3, "quote": "something else entirely in there", "document": "other.pdf"}]), encoding="utf-8")
            result = self.run_command(list=str(path))
            self.assertEqual((result["status"], result["_exit_code"], result["checked"], result["other_documents"]), ("MISMATCH", 1, 2, 1))
            self.assertEqual([item["number"] for item in result["citations"]], [2], "only what needs a look is printed")
            path.write_text("{}", encoding="utf-8")
            with self.assertRaises(AgfError):
                self.run_command(list=str(path))
        fine = self.run_command(page=2, quote="shall not retry more than three times")
        self.assertEqual((fine["status"], fine["_exit_code"], fine["citations"]), ("MATCH", 0, []))
        with self.assertRaises(AgfError):
            self.run_command(page=2)

    def test_a_section_holds_its_pages_and_stands_for_them(self):
        tree = [{"level": 1, "title": "4 Commands", "page": 2, "end": 4}, {"level": 2, "title": "4.1 Retry", "page": 2, "end": 2},
                {"level": 2, "title": "4.10 Values", "page": 3, "end": 4}, {"level": 2, "title": "A.1 Tables", "page": 4, "end": 4}]
        quote = "shall not retry more than three times"
        with mock.patch.object(citations, "_tree", lambda _: tree):
            self.assertEqual(self.kinds(page=2, section="4.1", quote=quote), [])
            self.assertEqual(self.kinds(section="§4.1", quote=quote), [], "the section alone is a place")
            self.assertEqual(self.kinds(section="4.10", quote=quote), ["quote"])
            self.assertIn("4.10 is on page 3-4, not on all of 2", self.check(page=2, section="4.10", quote=quote)["problems"][0]["message"])
            self.assertEqual(self.kinds(page=2, section="4.2", quote=quote), ["section"])
            self.assertEqual(self.kinds(section="9", quote=quote), ["section"])
            self.assertEqual(self.run_command(section="4.1", quote=quote)["status"], "MATCH")
        with mock.patch.object(citations, "_tree", lambda _: None):
            self.assertEqual(self.kinds(page=2, section="4.10", quote=quote), [], "without bookmarks a section is not compared")
            self.assertIn("no bookmarks", self.run_command(page=2, section="4.10", quote=quote)["sections_not_compared"], "and the result says so")
            self.assertEqual(self.kinds(section="4.1", quote=quote), ["section"])

    def test_messages_name_the_printed_pages_when_the_file_runs_ahead(self):
        # Four places in one chapter were wrong twice: the message named the page of the file, and the chapter cites the printed one.
        def messages(citation):
            with mock.patch.object(citations, "_readings", pages):
                return [problem["message"] for problem in citations.check(Path("x.pdf"), [citation], offset=1)["citations"][0]["problems"]]

        self.assertEqual(messages({"page": 3, "quote": "The controller shall wait for the delay in Figure 7"}), ["The quote is not on page 2; it is on page 1."])
        self.assertIn("Figure 8 is not on page 1; it is on page 3.", messages({"page": 2, "figure": "8"})[0])
        self.assertIn("it is on page 1 of the file, before page 1.", messages({"page": 2, "quote": "Figure 7: Retry Timing ............ 2 Figure 8"})[0])
        self.assertIn("runs 1 pages ahead", messages({"page": 9, "quote": "x"})[0])
        with mock.patch.object(citations, "_readings", lambda *_: [["Figure 7: Retry", "maximum attempts (MAXS)", "nothing"]]):
            field, front = citations.check(Path("x.pdf"), [{"page": 3, "fields": ["MAXS"]}, {"page": 2, "figure": "7"}], offset=1)["citations"]
        self.assertEqual((field["problems"][0]["message"], field["problems"][0]["found_on"]), ("MAXS is not on page 2; it is defined on page 1.", [2]))
        self.assertNotIn("cite 0", front["problems"][0]["message"], "there is no printed page 0")

    def test_the_number_of_a_figure_starts_no_list(self):
        for name in ("Fig.", "Sec.", "No.", "Figure"):
            quote = f"The controller shall wait as shown in {name} 1."
            with self.subTest(name=name):
                self.assertEqual(citations.conditions(f"{quote} If the timer expires, retry.", quote), ["If the timer expires, retry."])

    def test_a_quote_under_another_heading_of_the_same_page_is_reported(self):
        text = [["4.1 Retry\nThe controller shall wait for the first delay.\n4.2 Abort §\nThe host shall not send the command again.\n4.2.1 Limits\nNo more than sixteen commands are aborted."]]
        tree = [{"level": 1, "title": "4.1 Retry", "page": 1, "end": 1}, {"level": 1, "title": "4.2 Abort", "page": 1, "end": 1}, {"level": 2, "title": "4.2.1 Limits", "page": 1, "end": 1}]

        def kinds(section, quote):
            with mock.patch.object(citations, "_readings", lambda *_: text), mock.patch.object(citations, "_tree", lambda _: tree):
                return [problem["message"] for problem in citations.check(Path("x.pdf"), [{"page": 1, "section": section, "quote": quote}])["citations"][0]["problems"]]

        self.assertEqual(kinds("4.1", "The controller shall wait for the first delay"), [])
        self.assertEqual(kinds("4.2", "No more than sixteen commands are aborted"), [], "a section holds the ones inside it")
        self.assertIn("under 4.2 Abort, not under 4.1", kinds("4.1", "The host shall not send the command again")[0])
        text[0].append("and it shall wait for the completion of the first one.")
        self.assertIn("under 4.2.1 Limits, not under 4.1", kinds("4.1", "sixteen commands are aborted. and it shall wait for the completion")[0], "a quote over a page end")
        self.assertEqual(kinds("4.2", "sixteen commands are aborted. and it shall wait for the completion"), [])
        tree[1]["title"] = "4.2 A heading that is not in the text"
        self.assertEqual(kinds("4.1", "The host shall not send the command again"), [], "no claim when a heading was not found")

    def test_without_a_reader_nothing_is_claimed(self):
        with mock.patch.object(citations.shutil, "which", return_value=None), mock.patch.dict("sys.modules", {"pypdf": None}), \
             mock.patch.object(Path, "is_file", return_value=True):
            result = citations.run(argparse.Namespace(input="spec.pdf", page=1, section=None, quote="x" * 30, printed=None, figure=None, field=None, list=None))
        self.assertEqual((result["status"], result["_exit_code"]), ("UNAVAILABLE", 3))


def write_pdf(path, texts):
    """A small real PDF, one Courier line per text line."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>"]
    kids = []
    for text in texts:
        lines = "".join(f"({line.replace('(', '[').replace(')', ']')}) Tj T*\n" for line in text.encode("ascii", "replace").decode().splitlines())
        stream = f"BT /F1 10 Tf 12 TL 40 700 Td\n{lines}ET"
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {len(objects)} 0 R /Resources << /Font << /F1 3 0 R >> >> >>")
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = "%PDF-1.4\n", []
    for index, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n{body}\nendobj\n"
    table = "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    path.write_bytes((out + f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n{table}trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
                      f"startxref\n{len(out)}\n%%EOF\n").encode("ascii"))


@unittest.skipUnless(shutil.which("pdftotext"), "pdftotext is not installed")
class RealPdfTests(unittest.TestCase):
    def test_a_real_pdf_is_read_page_by_page(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "spec.pdf"
            write_pdf(path, PAGES[:4])
            found = citations.check(path, [{"page": 2, "quote": "shall not retry more than three times", "printed": "1", "figure": "7"},
                                           {"page": 3, "quote": "shall not retry more than three times", "printed": "1", "figure": "8"}])["citations"]
        self.assertEqual(found[0]["problems"], [])
        self.assertEqual([(item["kind"], item.get("found_on")) for item in found[1]["problems"]], [("quote", [2]), ("printed-page", None), ("figure", [4])])


if __name__ == "__main__":
    unittest.main()

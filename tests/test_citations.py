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
        values = {"input": "spec.pdf", "page": None, "quote": None, "printed": None, "figure": None, "field": None, "list": None, **given}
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

    def test_without_a_reader_nothing_is_claimed(self):
        with mock.patch.object(citations.shutil, "which", return_value=None), mock.patch.dict("sys.modules", {"pypdf": None}), \
             mock.patch.object(Path, "is_file", return_value=True):
            result = citations.run(argparse.Namespace(input="spec.pdf", page=1, quote="x" * 30, printed=None, figure=None, field=None, list=None))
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

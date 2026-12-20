"""agf source table and outline: rows from ruling lines, sections from bookmarks (round 6)."""
import argparse
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from agf import citations, pdfspec
from agf.common import AgfError


def write(text, x, y, size=5):
    return [(x + size * number, y, x + size * (number + 1), y + 8, char) for number, char in enumerate(text)]


def box(left, right, bottom, top):
    return [(left, right, top), (left, right, bottom)], [(bottom, top, left), (bottom, top, right)]


def page(*boxes):
    horizontal, vertical = [], []
    for item in boxes:
        h, v = box(*item)
        horizontal += h
        vertical += v
    return horizontal, vertical


def table(chars, lines):
    return [(row["path"], row["text"]) for row in pdfspec.rows(pdfspec.cells(chars, *lines))]


class RowTests(unittest.TestCase):
    def test_a_field_keeps_the_bit_number_of_its_own_row(self):
        chars = write("3", 20, 70) + write("GDS", 60, 70) + write("2:0", 20, 40) + write("DRB", 60, 40)
        self.assertEqual(table(chars, page((10, 50, 60, 90), (50, 200, 60, 90), (10, 50, 30, 60), (50, 200, 30, 60))), [(["3"], "GDS"), (["2:0"], "DRB")])

    def test_a_table_inside_a_cell_carries_the_outer_row(self):
        chars = (write("98", 15, 100) + write("PIC", 60, 170) + write("after", 60, 20)
                 + write("1", 75, 120) + write("MASK", 110, 120) + write("0", 75, 80) + write("SUP", 110, 80))
        lines = page((10, 50, 10, 190), (50, 220, 10, 190), (65, 95, 100, 140), (95, 200, 100, 140), (65, 95, 60, 100), (95, 200, 60, 100))
        self.assertEqual(table(chars, lines), [(["98"], "PIC after"), (["98", "1"], "MASK"), (["98", "0"], "SUP")])

    def test_text_below_an_inner_table_is_not_cut_at_the_table_s_edge(self):
        """Letters left and right of the inner table's span used to land in a cell of their own."""
        chars = write("9", 15, 100) + write("x", 75, 120) + write("No-Deallocate", 52, 20)
        rows = table(chars, page((10, 50, 10, 190), (50, 220, 10, 190), (70, 90, 100, 140)))
        self.assertIn((["9"], "No-Deallocate"), rows)

    def test_an_inner_table_wider_than_its_cell_does_not_lose_letters(self):
        chars = write("6", 60, 50) + write("TBKAS,", 173, 50)  # the outer border at 200 runs through the last letters
        rows = table(chars, page((10, 200, 10, 100), (52, 90, 40, 70), (90, 206, 40, 70)))
        self.assertEqual(rows, [(["6"], "TBKAS,")])

    def test_an_empty_cell_is_shown_and_a_tall_neighbour_does_not_swallow_a_row(self):
        lines = page((10, 60, 10, 40), (60, 120, 10, 40), (120, 200, 10, 40))
        self.assertEqual(table(write("Sanitize", 12, 20) + write("never", 125, 20), lines), [(["Sanitize", "-"], "never")])
        chars = write("O", 15, 50) + write("3", 60, 80) + write("AB", 80, 80) + write("2", 60, 50) + write("CD", 80, 50) + write("1", 60, 20) + write("EF", 80, 20) + write("Yes", 130, 50)
        lines = page((10, 50, 10, 100), (50, 72, 70, 100), (72, 120, 70, 100), (50, 72, 40, 70), (72, 120, 40, 70), (50, 72, 10, 40), (72, 120, 10, 40), (120, 160, 10, 100))
        rows = table(chars, lines)
        for row in ((["O", "3"], "AB"), (["O", "2"], "CD"), (["O", "1"], "EF")):
            self.assertIn(row, rows)

    def test_the_same_letter_drawn_twice_counts_once_and_gaps_become_spaces(self):
        chars = write("two", 20, 20) + write("two", 20, 20) + write("words", 45, 20)
        self.assertEqual(pdfspec.text_of(chars), "two words")

    def test_text_outside_the_lines_is_left_out(self):
        self.assertEqual(table(write("running header", 10, 300), page((10, 50, 10, 40))), [])


class SectionTests(unittest.TestCase):
    PAGES = ["Example Spec\n4.1 Retry\nThe controller waits.\n1\n", "Example Spec\nImmediate Abort requirements\nNo effects after the CQE.\n2\n",
             "Example Spec\nstill the same section\n4.3 Next\nother text\n3\n"]

    def test_a_section_is_cut_at_its_headings_even_without_the_number(self):
        text = pdfspec.cut(self.PAGES[1:], "4.2.1 Immediate Abort requirements", "4.3 Next")
        self.assertTrue(text.startswith("Immediate Abort requirements"))
        self.assertIn("still the same section", text)
        self.assertNotIn("other text", text)

    def test_the_running_header_and_page_number_are_dropped(self):
        pages = pdfspec.without_headers([f"Example Spec\nline {number}\n{number}\n" for number in range(1, 10)])
        self.assertEqual(pages[0], "line 1")

    def outline(self, **options):
        tree = [{"level": 1, "title": "4 Commands", "page": 1, "end": 3}, {"level": 2, "title": "4.1 Retry", "page": 1, "end": 2},
                {"level": 2, "title": "4.2 Abort", "page": 2, "end": 3}, {"level": 3, "title": "4.2.1 Immediate Abort requirements", "page": 2, "end": 3},
                {"level": 2, "title": "4.3 Next", "page": 3, "end": 3}, {"level": 2, "title": "4.30 Far", "page": 3, "end": 3}]
        args = argparse.Namespace(**{"input": "x.pdf", "level": 2, "find": None, "section": None, "start": 0, "max_chars": 12000, "limit": 120, **options})
        with mock.patch.object(pdfspec, "_pdf", Path), mock.patch.object(pdfspec, "sections", lambda _: tree), mock.patch.object(citations, "_readings", lambda _: [self.PAGES]):
            return pdfspec.outline(args)

    def test_the_tree_can_be_searched_and_a_number_is_not_a_prefix_of_another(self):
        self.assertEqual(self.outline()["shown"], 5)
        self.assertEqual(self.outline(find="abort")["tree"], ["  4.2 Abort (p. 2)", "    4.2.1 Immediate Abort requirements (p. 2)"])
        found = self.outline(section="4.2")
        self.assertEqual((found["title"], found["inside"]), ("4.2 Abort", ["4.2.1 Immediate Abort requirements (p. 2)"]))
        self.assertEqual(self.outline(section="4.3")["title"], "4.3 Next")
        with self.assertRaises(AgfError):
            self.outline(section="9.9")

    def test_the_paragraphs_before_a_table_are_shown_with_it(self):
        page = "Example Specification\n5.2 Health Log\nFigure 3: Another Table\n12  Old\n5.2.13 SMART\nThere is no namespace   specific information.\nFigure 4: SMART\n0  Warning\n"
        self.assertEqual(pdfspec.lead(page, "4"), "5.2.13 SMART\nThere is no namespace specific information.")
        self.assertEqual(pdfspec.lead(page, "9"), "")
        # A heading with a single number looks like a table row; the bookmarks tell them apart (Codex review, 2026-12-20).
        page = "5 Scope\nAn old condition.\n6 Overview\nIt applies to all rows.\nFigure 2: Title\n"
        self.assertEqual(pdfspec.lead(page, "2", ["5 Scope", "6 Overview"]), "6 Overview\nIt applies to all rows.")
        self.assertIn("An old condition.", pdfspec.lead(page, "2"), "without bookmarks it keeps more rather than less")

    def test_without_the_library_it_says_so(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "a.pdf"
            path.write_bytes(b"%PDF-1.4\n")
            with mock.patch.object(pdfspec, "_pdfminer", side_effect=pdfspec.NoReader("missing")):
                result = pdfspec.table(argparse.Namespace(input=str(path), pages="1", figure=None, field=None, width=100))
        self.assertEqual((result["status"], result["_exit_code"]), ("UNAVAILABLE", 3))

    def test_a_page_range_is_checked(self):
        self.assertEqual(pdfspec._pages("208-209"), [208, 209])
        for value in ("0", "9-3", "1-200", "x"):
            with self.subTest(value=value), self.assertRaises(AgfError):
                pdfspec._pages(value)


@unittest.skipUnless(importlib.util.find_spec("pdfminer"), "needs the optional pdfminer.six")
class RealPdfTests(unittest.TestCase):
    def test_a_small_pdf_with_lines_and_a_bookmark(self):
        content = b"BT /F 10 Tf 20 60 Td (3) Tj ET BT /F 10 Tf 60 60 Td (GDS) Tj ET 10 50 m 10 80 l S 50 50 m 50 80 l S 200 50 m 200 80 l S 10 50 m 200 50 l S 10 80 m 200 80 l S"
        objects = [b"<</Type/Catalog/Pages 2 0 R/Outlines 6 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
                   b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Contents 4 0 R/Resources<</Font<</F 5 0 R>>>>>>",
                   b"<</Length " + str(len(content)).encode() + b">>\nstream\n" + content + b"\nendstream", b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
                   b"<</Type/Outlines/First 7 0 R/Last 7 0 R/Count 1>>", b"<</Title(1.2 Fields)/Parent 6 0 R/Dest[3 0 R/Fit]>>"]
        data, places = b"%PDF-1.4\n", []
        for number, item in enumerate(objects, 1):
            places.append(len(data))
            data += str(number).encode() + b" 0 obj\n" + item + b"\nendobj\n"
        start = len(data)
        data += b"xref\n0 8\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % place for place in places) + b"trailer<</Size 8/Root 1 0 R>>\nstartxref\n" + str(start).encode() + b"\n%%EOF"
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "small.pdf"
            path.write_bytes(data)
            self.assertEqual(pdfspec.sections(path), [{"level": 1, "title": "1.2 Fields", "page": 1, "end": 1}])
            (_, chars, horizontal, vertical), = pdfspec.read_pages(path, [1])
        self.assertEqual(table(chars, (horizontal, vertical)), [(["3"], "GDS")])


if __name__ == "__main__":
    unittest.main()

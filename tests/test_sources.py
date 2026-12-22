import argparse
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from agf import sources
from agf.common import AgfError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_citations import write_pdf  # noqa: E402  (found whether the tests are discovered or run by name)

NO_POPPLER = patch.object(sources.shutil, "which", return_value=None)


def invoke(*argv):
    parser = argparse.ArgumentParser()
    sources.register(parser.add_subparsers(required=True))
    args = parser.parse_args(argv)
    return args.func(args)


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="agf-source-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def make(self, name, text):
        path = self.root / name
        path.write_text(text, encoding="utf-8", newline="\n")
        return path

    def test_text_hash_and_physical_line_anchors(self):
        path = self.make("中文.txt", "first\n\n第三行\n")
        result = sources.load_source(path)
        self.assertEqual(result["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(result["entries"][2]["anchor"], "line:3")
        excerpt = invoke("source", "excerpt", str(path), "--query", "第三")
        self.assertEqual(excerpt["excerpts"][0]["line"], 3)

    def test_text_unit_limit_rejects_before_splitlines_for_inspect_and_excerpt(self):
        path = self.make("many.txt", "one\n\ntwo\nthree\n")
        with patch.object(sources, "MAX_SOURCE_UNITS", 3):
            for operation in ("inspect", "excerpt"):
                with self.subTest(operation=operation), self.assertRaisesRegex(AgfError, "exceeds 3 lines"):
                    invoke("source", operation, str(path))
            path.write_text("one\n\ntwo\n", encoding="utf-8")
            result = invoke("source", "excerpt", str(path))
            self.assertEqual([unit["anchor"] for unit in result["excerpts"]], ["line:1", "line:3"])

    def test_unicode_line_breaks_match_splitlines_limit(self):
        with patch.object(sources, "MAX_SOURCE_UNITS", 2):
            for content in ("a\r\nb\r\nc", "a\vb\vc", "a\x85b\x85c", "a\u2028b\u2028c"):
                with self.subTest(content=repr(content)), self.assertRaisesRegex(AgfError, "exceeds 2 lines"):
                    sources._check_line_count(content)
            sources._check_line_count("a\r\nb\r\n")

    def test_html_many_fragments_on_one_line_and_encoded_breaks_are_bounded(self):
        path = self.make("many.html", "<b>x</b>" * 4)
        with patch.object(sources, "MAX_SOURCE_UNITS", 3):
            with self.assertRaisesRegex(AgfError, "exceeds 3 text units"):
                invoke("source", "inspect", str(path))
            path.write_text("<p>a&#10;b&#10;c&#10;d</p>", encoding="utf-8")
            with self.assertRaisesRegex(AgfError, "exceeds 3 lines"):
                invoke("source", "excerpt", str(path))

    def test_oversized_text_rejected_before_hashing(self):
        path = self.make("oversized.txt", "abc")
        with patch.object(sources, "MAX_TEXT_BYTES", 2), patch.object(sources, "_hash") as hash_file:
            with self.assertRaisesRegex(AgfError, "exceeds 50 MB"):
                sources.load_source(path)
            hash_file.assert_not_called()

    def test_excerpt_has_total_not_per_unit_budget(self):
        path = self.make("many.txt", "1234567890\nABCDEFGHIJ\nlast\n")
        result = invoke("source", "excerpt", str(path), "--max-chars", "12", "--limit", "3")
        self.assertEqual(sum(len(e["text"]) for e in result["excerpts"]), 12)
        self.assertTrue(result["truncated"])

    def test_line_selectors_and_no_match(self):
        path = self.make("lines.md", "one\ntwo\nthree")
        result = invoke("source", "excerpt", str(path), "--start-line", "2", "--end-line", "2")
        self.assertEqual([e["text"] for e in result["excerpts"]], ["two"])
        self.assertEqual(invoke("source", "excerpt", str(path), "--query", "absent")["matches"], 0)
        with self.assertRaises(AgfError):
            invoke("source", "excerpt", str(path), "--pages", "1")

    def test_casefold_expanding_query_returns_the_complete_original_match(self):
        path = self.make("fold.txt", "prefix STRASSE suffix\n")
        result = invoke("source", "excerpt", str(path), "--query", "straße", "--context", "0")
        self.assertEqual(result["matches"], 1)
        self.assertEqual(result["excerpts"][0]["text"], "STRASSE")

        # An expanding source unit cannot use the folded offset as a source offset.
        path.write_text("prefix Straße suffix\n", encoding="utf-8")
        result = invoke("source", "excerpt", str(path), "--query", "STRASSE", "--context", "0")
        self.assertEqual(result["excerpts"][0]["text"], "prefix Straße suffix")

    def test_static_html_preserves_original_lines_without_executing_scripts(self):
        path = self.make("page.html", '<h1>Title &amp; text</h1>\n<script>steal()</script>\n<style>bad</style>\n<p>第三行內容</p>')
        result = sources.load_source(path)
        text = " ".join(e["text"] for e in result["entries"])
        self.assertIn("Title & text", text)
        self.assertNotIn("steal", text)
        self.assertNotIn("bad", text)
        self.assertEqual(result["entries"][-1]["line"], 4)

    def test_html_entities_preserve_text_and_physical_source_line_anchors(self):
        path = self.make("entities.html", "<p>first&#10;second &amp; third\nnext&#xA;last</p>\n<p>end</p>")
        result = sources.load_source(path)
        self.assertEqual([(entry["line"], entry["text"]) for entry in result["entries"]], [
            (1, "first\nsecond & third"), (2, "next\nlast"), (3, "end")])
        match = invoke("source", "excerpt", str(path), "--query", "second & third")
        self.assertEqual(match["excerpts"][0]["anchor"], "line:1")
        match = invoke("source", "excerpt", str(path), "--query", "last")
        self.assertEqual(match["excerpts"][0]["anchor"], "line:2")

    def test_html_entity_semicolon_behavior_matches_html_unescape(self):
        path = self.make("entities.html", "<p>&NewLine;ok &NewLine text &notit;</p>")
        result = sources.load_source(path)
        self.assertEqual(result["entries"][0]["text"], "ok &NewLine text ¬it;")

    def test_missing_optional_pdf_dependency_is_unavailable(self):
        path = self.make("paper.pdf", "%PDF fake fixture")
        with NO_POPPLER, patch.dict(sys.modules, {"pypdf": None}):
            result = invoke("source", "inspect", str(path))
        self.assertEqual(result["status"], "UNAVAILABLE")
        self.assertIn("pypdf", result["detail"])

    def test_pdf_page_numbers_and_selection_using_adapter_fixture(self):
        path = self.make("paper.pdf", "%PDF adapter fixture")
        reader = SimpleNamespace(is_encrypted=False, pages=[SimpleNamespace(extract_text=lambda: "first page"), SimpleNamespace(extract_text=lambda: "second page")])
        with NO_POPPLER, patch.dict(sys.modules, {"pypdf": SimpleNamespace(PdfReader=lambda _: reader)}):
            result = invoke("source", "excerpt", str(path), "--pages", "2")
        self.assertEqual(result["excerpts"][0]["anchor"], "page:2")
        self.assertIn("physical", result["anchor_basis"])

    def test_pdf_unit_and_extracted_text_limits(self):
        path = self.make("paper.pdf", "%PDF adapter fixture")
        pages = [SimpleNamespace(extract_text=lambda: "abc") for _ in range(4)]
        reader = SimpleNamespace(is_encrypted=False, pages=pages)
        with NO_POPPLER, patch.dict(sys.modules, {"pypdf": SimpleNamespace(PdfReader=lambda _: reader)}), patch.object(sources, "MAX_SOURCE_UNITS", 3):
            with self.assertRaisesRegex(AgfError, "exceeds 3 pages"):
                invoke("source", "inspect", str(path))
            with self.assertRaisesRegex(AgfError, "exceeds 3 pages"):
                invoke("source", "excerpt", str(path), "--pages", "1-4")
            result = invoke("source", "excerpt", str(path), "--pages", "4")
            self.assertEqual(result["excerpts"][0]["anchor"], "page:4")
            with patch.object(sources, "MAX_PDF_TEXT_CHARS", 5):
                with self.assertRaisesRegex(AgfError, "extracted text exceeds 5 characters"):
                    invoke("source", "excerpt", str(path), "--pages", "1-2")

    def test_pdf_inspection_does_not_extract_page_text(self):
        path = self.make("paper.pdf", "%PDF adapter fixture")
        def expensive():
            raise AssertionError("Metadata inspection must not extract page text")
        reader = SimpleNamespace(is_encrypted=False, pages=[SimpleNamespace(extract_text=expensive)])
        with NO_POPPLER, patch.dict(sys.modules, {"pypdf": SimpleNamespace(PdfReader=lambda _: reader)}):
            result = invoke("source", "inspect", str(path))
        self.assertEqual(result["units"], 1)
        self.assertFalse(result["text_extracted"])
        self.assertIsNone(result["empty_units"])

    def test_unselected_pdf_pages_are_not_extracted(self):
        path = self.make("paper.pdf", "%PDF adapter fixture")
        def unselected():
            raise AssertionError("Unselected page must not be extracted")
        reader = SimpleNamespace(is_encrypted=False, pages=[SimpleNamespace(extract_text=unselected), SimpleNamespace(extract_text=lambda: "selected")])
        with NO_POPPLER, patch.dict(sys.modules, {"pypdf": SimpleNamespace(PdfReader=lambda _: reader)}):
            result = invoke("source", "excerpt", str(path), "--pages", "2")
        self.assertEqual(result["excerpts"][0]["anchor"], "page:2")
        self.assertEqual(result["total_units"], 2)

    def test_encrypted_pdf_is_not_treated_as_success(self):
        path = self.make("encrypted.pdf", "%PDF fixture")
        with NO_POPPLER, patch.dict(sys.modules, {"pypdf": SimpleNamespace(PdfReader=lambda _: SimpleNamespace(is_encrypted=True))}):
            with self.assertRaisesRegex(AgfError, "Encrypted"):
                invoke("source", "inspect", str(path))

    @unittest.skipUnless(shutil.which("pdftotext") and shutil.which("pdfinfo"), "poppler is not here")
    def test_pages_and_words_of_a_real_pdf_are_read_without_pypdf(self):
        # Writing four chapters from a specification took six small scripts of my own: this command said "unavailable" while pdftotext was here.
        path = self.root / "spec.pdf"
        write_pdf(path, ["Cover", "The timer starts.\nWhen the timer\nexpires, the packet is sent again.\nThe Timer expires once more.", "Bits      Name", "no match here"])
        with patch.dict(sys.modules, {"pypdf": None}):
            inspected = invoke("source", "inspect", str(path))
            read = invoke("source", "excerpt", str(path), "--pages", "1,3-4")
            found = invoke("source", "excerpt", str(path), "--query", "TIMER  expires", "--context", "4")
            near = invoke("source", "excerpt", str(path), "--query", "timer expires", "--context", "80")
            elsewhere = invoke("source", "excerpt", str(path), "--query", "timer expires", "--pages", "3-4")
            long = self.root / "long.pdf"
            write_pdf(long, [f"text of page {number}" for number in range(1, 206)])
            joined = invoke("source", "excerpt", str(long), "--pages", "199-202,205", "--max-chars", "9000")
            pattern = invoke("source", "excerpt", str(path), "--query", r"starts|sent\s+again", "--regex", "--context", "0")
        self.assertEqual((inspected["status"], inspected["total_units"], inspected["text_extracted"]), ("INSPECTED", 4, False))
        self.assertEqual([(item["anchor"], item["text"]) for item in read["excerpts"]], [("page:1", "Cover"), ("page:3", "Bits  Name"), ("page:4", "no match here")])
        self.assertEqual((found["matches"], found["matching_pages"], found["excerpts"][0]["text"]), (2, "2", "the timer\nexpires, th"), "over a line break, in any letter case, every place")
        self.assertEqual([item["text"] for item in joined["excerpts"]], [f"text of page {number}" for number in (199, 200, 201, 202, 205)])
        with patch.dict(sys.modules, {"pypdf": None}):
            whole = sources.load_source(long)["entries"]
        self.assertEqual([entry["text"] for entry in whole], [f"text of page {entry['page']}" for entry in whole], "read in parts, no page is moved")
        self.assertEqual(len(whole), 205)
        self.assertNotIn("printed", read["excerpts"][0], "no page number stands on these pages")
        write_pdf(path, ["Cover", "Contents\ni", "The rule.\nPage 1"])
        with patch.dict(sys.modules, {"pypdf": None}):
            self.assertEqual([item.get("printed") for item in invoke("source", "excerpt", str(path), "--query", "rule|contents|cover", "--regex", "--context", "0")["excerpts"]], [None, "i", "1"])
        self.assertEqual(near["matches"], 1, "places close to each other are one window")
        self.assertEqual((elsewhere["matches"], elsewhere["matching_pages"]), (0, ""))
        self.assertEqual([item["text"] for item in pattern["excerpts"]], ["starts", "sent again"])

    def test_the_words_of_a_query(self):
        for query, regex, text in (("讀取資料", False, "SSD 讀取\n資料"), ("a.b", False, "a.b"), ("a.b", True, "axb"), ("Retry  Status", False, "retry\nstatus")):
            with self.subTest(query=query, regex=regex):
                self.assertTrue(sources._windows(text, sources._wanted(query, regex), 0))
        self.assertFalse(sources._windows("axb", sources._wanted("a.b", False), 0), "without --regex a dot is a dot")
        self.assertEqual(sources._windows("abc", sources._wanted("x*", True), 5), [], "nothing is not a match")
        path = self.make("notes.md", "first 12\nsecond\n")
        self.assertEqual([item["anchor"] for item in invoke("source", "excerpt", str(path), "--query", r"\d+", "--regex")["excerpts"]], ["line:1"])
        for options in (["--query", "(", "--regex"], ["--regex"], ["--query", " "]):
            with self.subTest(options=options), self.assertRaises(AgfError):
                invoke("source", "excerpt", str(path), *options)

    def test_diff_candidates_have_hashes_and_bounded_excerpts(self):
        before = self.make("before.md", "same\nold requirement\n")
        after = self.make("after.md", "same\nnew requirement\n")
        result = invoke("source", "diff", str(before), str(after), "--max-chars", "10")
        self.assertEqual(result["status"], "CANDIDATE_DIFF")
        self.assertEqual(result["changes"][0]["before_anchors"], ["line:2"])
        self.assertEqual(len(result["before"]["sha256"]), 64)
        self.assertLessEqual(sum(len(c["before"]) + len(c["after"]) for c in result["changes"]), 10)
        self.assertTrue(result["truncated"])

    def test_invalid_encoding_and_limits_are_actionable(self):
        path = self.root / "bad.txt"
        path.write_bytes(b"\xff")
        with self.assertRaisesRegex(AgfError, "UTF-8"):
            invoke("source", "inspect", str(path))
        path.write_text("fine")
        with self.assertRaises(AgfError):
            invoke("source", "excerpt", str(path), "--max-chars", "0")


if __name__ == "__main__":
    unittest.main()

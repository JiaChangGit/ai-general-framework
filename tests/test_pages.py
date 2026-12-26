"""agf make page: VitePress and D2 make the pages; AGF starts them safely and compares every source with its document."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from agf import citations, outside, pages, web
from agf.common import AgfError

ROOT = Path(__file__).resolve().parents[1]
SPEC = [["one", "two", "2.1 Space\nIf the shelf is full, the sender shall wait until space is available.\nTable 4: Shelves\n", "four"]]
SOURCE = "- 範例規格 1.0 §2.1 第 3 頁：什麼時候可以交下一件 <!-- the sender shall wait until space is available -->"


class Case(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve() / "教材"
        pages.example(argparse.Namespace(folder=str(self.folder)))

    def write(self, name, text):
        (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
        (self.folder / name).write_text(text, encoding="utf-8")


class SourceTests(Case):
    def setUp(self):
        super().setUp()
        for name, value in (("_readings", lambda *_: SPEC), ("_tree", lambda *_: [{"level": 1, "title": "2.1 Space", "page": 3, "end": 3}])):
            change = mock.patch.object(citations, name, value)
            change.start()
            self.addCleanup(change.stop)
        self.pdf = self.folder / "spec.pdf"
        self.pdf.write_bytes(b"%PDF-")

    def check(self, *pdf, name="", conditions=False):
        return pages.check(argparse.Namespace(input=str(self.folder / name), pdf=list(pdf) or [f"範例規格 1.0={self.pdf}"], conditions=conditions))

    def chapter(self, *lines):
        self.write("01-counter.md", "# 一章\n\n## 一節\n\n" + "\n".join(lines) + "\n")

    def kinds(self, *lines):
        self.chapter(*lines)
        return [(item["line"], item["kind"]) for item in self.check()["findings"]]

    def test_the_example_is_clean_and_its_conditions_are_shown(self):
        for name in ("", "01-counter.md"):
            result = self.check(name=name, conditions=True)
            self.assertEqual((result["status"], result["sources"], result["_exit_code"]), ("CLEAN", 1, 0), result)
        self.assertIn("If the shelf is full", json.dumps(result["conditions"]))
        self.assertEqual(result["sections_without_a_source"], {"01-counter.md": ["容易搞混", "檢查自己"]})

    def test_a_wrong_place_or_quote_is_named_with_its_line(self):
        self.assertEqual(self.kinds(SOURCE.replace("第 3 頁", "第 4 頁")), [(5, "source-section"), (5, "source-quote")])
        self.assertEqual(self.kinds(SOURCE.replace("shall wait", "may wait")), [(5, "source-quote")])
        self.assertEqual(self.kinds(re.sub("<!--.*", "", SOURCE)), [(5, "source-quote-too-short")], "without words only the place was compared")
        self.assertEqual(self.kinds(SOURCE.replace("第 3 頁", "表 4 p. 3")), [])
        self.assertEqual(self.kinds(SOURCE.replace("第 3 頁", "表 5 p. 3")), [(5, "source-figure")])

    def test_the_printed_numbers_may_run_behind_the_file(self):
        self.write("sources.json", '{"範例規格 1.0": {"file": "spec.pdf", "offset": 1}}')
        self.assertEqual(self.kinds(SOURCE.replace("第 3 頁", "第 2 頁")), [])
        self.chapter(SOURCE)
        self.assertIn("it is on page 2", self.check()["findings"][-1]["message"])

    def test_a_source_that_cannot_be_read_is_never_skipped(self):
        for line in ("- 範例規格 1.0 第 3 頁", "- 範例規格 1.0：沒有頁碼", "- 範例規格 1.0 第 4-3 頁：倒過來", "- 範例規格 1.0 附錄甲 第 3 頁：看", "- 別的規格 第 3 頁：看"):
            with self.subTest(line=line):
                self.assertEqual(self.kinds("::: details 想看原文", line, ":::"), [(6, "source-unreadable")])
        self.assertEqual(self.kinds("```md", "- 範例規格 1.0 不是出處", "```", "- 平常的一點"), [])

    def test_the_ways_to_write_a_place(self):
        for text, section, figure, wanted in (("§7.5.1 表 7-4 第 918-919 頁", "7.5.1", "Table 7-4", (918, 919)), ("§A.2, Figure 4, pp. 3–4", "A.2", "Figure 4", (3, 4)), ("圖 12（第 3 頁）", "", "Figure 12", (3, 3))):
            found = pages._line(f"- 規格 {text}：看什麼 <!-- a: b -->", ["規格"])
            self.assertEqual((found["section"], found["figure"], found["pages"], found["look"], found["words"]), (section, figure, wanted, "看什麼", "a: b"))
        self.assertEqual(pages._line("- 規格 2.0 第 1 頁：x", ["規格 2.0", "規格"])["source"], "規格 2.0")

    def test_what_was_not_compared_is_not_clean(self):
        (self.folder / "spec.pdf").unlink()
        result = pages.check(argparse.Namespace(input=str(self.folder), pdf=[], conditions=False))
        self.assertEqual((result["status"], result["not_compared"], result["_exit_code"]), ("INCOMPLETE", {"範例規格 1.0": "1 places, no PDF given"}, 1))
        self.chapter("沒有出處")
        self.assertEqual(pages.check(argparse.Namespace(input=str(self.folder), pdf=[], conditions=False))["status"], "INCOMPLETE")
        for given in ("Z=x.pdf", "範例規格 1.0=/no/such.pdf", "x"):
            with self.assertRaisesRegex(AgfError, "--pdf takes NAME=FILE"):
                self.check(given)
        self.write("sources.json", '{"a": {"offset": "1"}}')
        with self.assertRaisesRegex(AgfError, "offset"):
            self.check()

    def test_a_block_of_code_hides_no_source_below_it(self):  # Sonnet review, 2026-12-26
        wrong = SOURCE.replace("第 3 頁", "第 4 頁").replace("§2.1 ", "")
        self.assertEqual(self.kinds("````md", "```", "````", wrong), [(8, "source-quote")])
        self.assertEqual(self.kinds("~~~", "```", wrong, "~~~", SOURCE), [])
        self.assertEqual(self.kinds(SOURCE, "```md", wrong), [(6, "source-unreadable")])

    def test_a_source_with_a_figure_and_no_words_is_not_clean(self):
        self.assertEqual(self.kinds("- 範例規格 1.0 表 4 第 3 頁：架子"), [(5, "source-words")])

    def test_a_figure_without_words_is_a_problem(self):
        self.assertEqual(self.kinds("![](./01-counter.svg)", SOURCE), [(5, "figure")])


class BuildTests(Case):
    def build(self, out=None, base=None):
        try:
            result = pages.build(argparse.Namespace(folder=str(self.folder), out=out and str(out), base=base))
        except AgfError as exc:
            if re.search("ENOTFOUND|EAI_AGAIN|ECONNREFUSED|ETIMEDOUT|network", str(exc)):
                self.skipTest(f"npm reached nobody: {str(exc)[-200:]}")
            raise
        if result["status"] == "UNAVAILABLE":
            self.skipTest(result["summary"])
        return result

    def test_the_example_becomes_a_site_that_loads_nothing_from_elsewhere(self):
        result = self.build()
        self.assertEqual((result["status"], result["pages"], result["drawings"]), ("BUILT", ["01-counter.html", "404.html", "index.html"], ["01-counter.svg"]))
        out = Path(result["out"])
        page = (out / "01-counter.html").read_text(encoding="utf-8")
        self.assertIn("櫃台一次只能收一件", page)
        self.assertNotIn("the sender shall wait", page, "the words for the check stay out of the page")
        for path in out.rglob("*"):
            if path.suffix in (".html", ".css", ".svg"):
                self.assertEqual(re.findall(r"""(?:src=|href=|url\()["']?https?://[^"')]+""", path.read_text(encoding="utf-8")), [], path.name)
        drawing = (self.folder / "01-counter.svg").read_text(encoding="utf-8")
        self.assertEqual(drawing, (ROOT / "templates/site/01-counter.svg").read_text(encoding="utf-8"), "the picture in the template is the one that D2 draws today")
        self.assertIn('"Noto Sans TC"', drawing)
        self.assertIn("prefers-color-scheme:dark", drawing)
        self.assertNotRegex(re.sub(r"\{[^{}]*src:[^{}]*\}", "", drawing), r"font-family:\s*\"?d2-[\w-]+\"?[;}]", "every letter that D2 does not bring has a font to fall back to")
        again = self.build(out=self.folder.parent / "disk", base="./")  # pages that open from the folder
        self.assertNotIn("packages_installed", again)
        self.assertIn('href="./assets/', (Path(again["out"]) / "01-counter.html").read_text(encoding="utf-8"))
        try:
            links = web.site(argparse.Namespace(base=str(out), public=None, outside=False, show=40))
        except outside.Unavailable:
            return
        self.assertEqual((links["status"], links["broken"]), ("CLEAN", []))
        self.write("02-bad.md", "# 壞的\n\n[沒有](./nowhere.md)\n")
        with self.assertRaisesRegex(AgfError, "(?s)VitePress stopped.*nowhere"):
            self.build()

    def test_a_drawing_with_a_mistake_names_its_line(self):
        try:
            outside.program("d2")
        except outside.Unavailable as exc:
            self.skipTest(str(exc))
        self.write("02-x.d2", "a -> b: {\n")
        with self.assertRaisesRegex(AgfError, r"(?s)D2, 02-x\.d2,.*:1:"):
            pages.draw(self.folder)

    def test_a_picture_that_somebody_drew_is_not_replaced(self):
        mine = self.folder / "01-counter.svg"
        mine.write_text("<svg>mine</svg>", encoding="utf-8")
        with mock.patch.object(pages.outside, "program", return_value="/no/d2"), self.assertRaisesRegex(AgfError, "not drawn by D2"):
            pages.draw(self.folder)
        self.assertEqual(mine.read_text(encoding="utf-8"), "<svg>mine</svg>")

    def test_an_example_is_written_whole_or_not_at_all(self):
        place = self.folder.parent / "mine"
        place.mkdir()
        (place / "index.md").write_text("mine", encoding="utf-8")
        with self.assertRaisesRegex(AgfError, "Nothing was written.*index.md"):
            pages.example(argparse.Namespace(folder=str(place)))
        self.assertEqual([path.name for path in place.iterdir()], ["index.md"])

    def test_a_folder_that_holds_something_else_is_not_emptied(self):
        other = self.folder.parent / "other"
        other.mkdir()
        (other / "thesis.txt").write_text("x", encoding="utf-8")
        site, project = self.folder.parent / "site", self.folder.parent / "project"  # an index.html alone was taken for a finished site (review 2026-12-26)
        for place, names in ((site, ["index.html"]), (project, ["index.html", "hashmap.json", "package.json"])):
            place.mkdir()
            for name in names:
                (place / name).write_text("x", encoding="utf-8")
        for out in (other, site, project, self.folder, self.folder.parent):
            with self.subTest(out=out), self.assertRaisesRegex(AgfError, "nothing was built"):
                pages.build(argparse.Namespace(folder=str(self.folder), out=str(out), base=None))
        with self.assertRaisesRegex(AgfError, "make page example"):
            pages.build(argparse.Namespace(folder=str(other), out=None, base=None))
        with self.assertRaises(AgfError):
            pages.example(argparse.Namespace(folder=str(self.folder)))  # nothing that is there is replaced

    def test_an_old_node_is_not_used(self):
        for said, use in (("v18.20.0", False), ("v20.18.0", False), ("v20.19.1", True), ("v21.7.0", False), ("v22.12.0", True), ("v24.23.0", True), ("", False)):
            with self.subTest(said=said), mock.patch.object(pages.shutil, "which", return_value="/usr/bin/node"), mock.patch.object(pages, "_npm", return_value=Path("npm-cli.js")), \
                    mock.patch.object(pages.subprocess, "run", return_value=mock.Mock(stdout=said)), mock.patch.object(pages.outside, "program", return_value=os.sep + "own"):
                self.assertEqual(pages._node()[0] == "/usr/bin/node", use)


NODE_22 = bool(shutil.which("node")) and int(subprocess.run(["node", "-p", "process.versions.node.split('.')[0]"], capture_output=True, text=True).stdout or 0) >= 22


class StepPageTests(unittest.TestCase):
    """agf make page steps: a page that plays back what a program really did."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve() / "一步一步"
        pages.steps(argparse.Namespace(folder=str(self.folder)))

    def record(self, *words):
        return subprocess.run([sys.executable, "-B", self.folder / "record.py", *words], capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})

    def test_the_steps_on_the_page_are_those_of_a_real_run(self):
        self.assertEqual(self.record("--check").returncode, 0)
        runs = json.loads((self.folder / "steps.json").read_text(encoding="utf-8"))
        self.assertEqual([(run["steps"][-1]["files"]["hours.txt"], run["steps"][-1]["end"]) for run in runs], [("10:00", "bad"), ("09:00", "good")])
        program = self.folder / "save.py"
        program.write_text(program.read_text(encoding="utf-8").replace('"10:30"', '"11:30"'), encoding="utf-8")
        self.assertEqual(self.record("--check").returncode, 1, "the program changed and the page did not")

    def test_nothing_that_is_there_is_replaced(self):
        with self.assertRaisesRegex(AgfError, "already there"):
            pages.steps(argparse.Namespace(folder=str(self.folder)))

    def walk(self):
        done = subprocess.run(["node", self.folder / "walk.mjs", self.folder], capture_output=True, text=True, encoding="utf-8", timeout=60)
        if done.returncode == 2:
            self.skipTest("no Chrome or Chromium")
        return done

    @unittest.skipUnless(NODE_22, "needs Node.js 22")
    def test_every_step_is_walked_and_a_step_that_cannot_be_seen_is_found(self):
        done = self.walk()
        self.assertEqual((done.returncode, done.stdout.count("走了 9 步，沒有問題")), (0, 3), done.stdout + done.stderr)
        style = self.folder / "style.css"
        style.write_text(style.read_text(encoding="utf-8").replace("max-width: 1000px", "min-width: 900px"), encoding="utf-8")
        draw = self.folder / "draw.js"
        draw.write_text(draw.read_text(encoding="utf-8").replace("[`${did}。`]);", "[`${undefined}。`]);"), encoding="utf-8")
        done = self.walk()
        self.assertEqual(done.returncode, 1)
        self.assertIn("比畫面寬", done.stdout)
        self.assertIn("undefined", done.stdout)

    @unittest.skipUnless(NODE_22, "needs Node.js 22")
    def test_a_page_that_scrolls_its_title_away_or_talks_too_long_is_found(self):
        page, draw = self.folder / "steps.js", self.folder / "draw.js"
        text = draw.read_text(encoding="utf-8")
        draw.write_text(text.replace("box.append(title, letters);", "box.append(title, letters);\n    box.dataset.now = '';\n    box.style.minHeight = '400px';"), encoding="utf-8")
        self.assertNotIn("一打開就自己往下捲", self.walk().stdout)
        page.write_text(page.read_text(encoding="utf-8").replace("choose(0, 0, false);", "choose(0);"), encoding="utf-8")
        draw.write_text(draw.read_text(encoding="utf-8").replace("[`${did}。`]);", "[`${did}。${did}。`]);"), encoding="utf-8")
        said = self.walk().stdout
        self.assertIn("一打開就自己往下捲", said)
        self.assertIn("話太長", said)


class TemplateTests(unittest.TestCase):
    def test_every_package_is_fixed_with_a_checksum_and_comes_from_npm(self):
        lock = json.loads((ROOT / "templates/site/package-lock.json").read_text(encoding="utf-8"))["packages"]
        wanted = json.loads((ROOT / "templates/site/package.json").read_text(encoding="utf-8"))["devDependencies"]
        for name, version in wanted.items():
            self.assertRegex(version, r"^\d", "an exact version")
            self.assertEqual(lock[f"node_modules/{name}"]["version"], version)
        for name, item in lock.items():
            if name:
                self.assertTrue(item["resolved"].startswith("https://registry.npmjs.org/"), name)
                self.assertRegex(item["integrity"], "^sha512-", name)


if __name__ == "__main__":
    unittest.main()

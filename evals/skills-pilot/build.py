"""Build evals/skills-pilot/: twelve tasks from real fixes in boltons (BSD-3), humanize (MIT) and tabulate (MIT).

Inventory item 17 (2026-12-15): debug-root-cause, test-first and write-plan against their superpowers / mattpocock
counterparts and no skill. Materials are the upstream files at the parent of each fix commit; hidden checks come from
the tests the authors added with the fix. `validate` runs everything in an offline python:3.12-slim container:
pristine materials must fail the hidden checks, materials with the upstream fix must pass, and the tests given to the
subject must pass on the pristine code (so they do not give the bug away).

usage: build.py OUT_DIR [--validate]
"""
import json
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

SRC = Path(__import__("os").environ.get("AGF_TASK_SOURCES", "tasks-src"))  # a folder with clones of the three projects
IMAGE = "python:3.12-slim"
UPSTREAM = {"boltons": ("https://github.com/mahmoud/boltons", "BSD-3-Clause"),
            "humanize": ("https://github.com/python-humanize/humanize", "MIT"),
            "python-tabulate": ("https://github.com/astanin/python-tabulate", "MIT")}
RUN_TESTS = "python -B -m unittest discover -s tests -t . -v"


def show(repo, rev, path):
    return subprocess.run(["git", "-C", str(SRC / repo), "show", f"{rev}:{path}"], capture_output=True, check=True).stdout


def package(repo, rev, names):
    """{relative path in the material: bytes} for one upstream revision."""
    files = {}
    if repo == "boltons":
        files["boltons/__init__.py"] = show(repo, rev, "boltons/__init__.py")
        for name in names:
            files[f"boltons/{name}"] = show(repo, rev, f"boltons/{name}")
    elif repo == "humanize":
        listed = subprocess.run(["git", "-C", str(SRC / repo), "ls-tree", "--name-only", f"{rev}", "src/humanize/"],
                                capture_output=True, text=True, check=True).stdout.split()
        for path in listed:
            if path.endswith(".py"):
                files["humanize/" + path.rsplit("/", 1)[1]] = show(repo, rev, path)
        files["humanize/_version.py"] = b'__version__ = "0+pilot"\n'
    else:
        files["tabulate/__init__.py"] = show(repo, rev, "tabulate/__init__.py")
    files["LICENSE"] = show(repo, rev, "LICENSE" if repo != "humanize" else "LICENCE") if repo != "humanize" else _humanize_licence(rev)
    return files


def _humanize_licence(rev):
    listed = subprocess.run(["git", "-C", str(SRC / "humanize"), "ls-tree", "--name-only", rev], capture_output=True, text=True, check=True).stdout.split()
    name = next(item for item in listed if item.upper().startswith("LICEN"))
    return show("humanize", rev, name)


T = textwrap.dedent
# Each task: id, kind, repo, fix commit, modules (boltons), prompt(s), tests given to the subject, hidden python checks,
# and for test-first a regression test that the validation adds to prove the "tests catch the bug" check can pass.
TASKS = [
    # ---- debug-root-cause: a symptom only (second set, 2026-12-15: Haiku fixed all four of the first set) ----
    dict(id="debug-iset-slice", kind="debug", repo="boltons", commit="609cabe93", modules=["setutils.py", "typeutils.py"],
         prompt="`IndexedSet` 刪過元素之後，切片的結果不對：`x = IndexedSet(range(10)); x.pop(2); list(x[1:4])` 應該是 `[1, 3, 4]`，實際卻不是；"
                "負數的範圍與有步長的切片也會錯。找出原因並修好。",
         tests=T('''
             import unittest
             from boltons.setutils import IndexedSet

             class Slicing(unittest.TestCase):
                 def test_fresh(self):
                     x = IndexedSet(range(10))
                     self.assertEqual(list(x[1:4]), [1, 2, 3])
                     self.assertEqual(list(x[-3:]), [7, 8, 9])
                     self.assertIsInstance(x[1:4], IndexedSet)
             '''),
         checks=[T('''
             from boltons.setutils import IndexedSet
             x = IndexedSet(range(10))
             x.pop(2)
             assert list(x[1:4]) == [1, 3, 4], list(x[1:4])
             assert list(x[-3:]) == [7, 8, 9] and list(x[2:-1]) == [3, 4, 5, 6, 7, 8]
             assert isinstance(x[1:4], IndexedSet)
             bounds = (None, -12, -9, -5, -1, 0, 1, 4, 8, 9, 12)
             for pops in ([], [2], [0, 1, 2], [7, 8, 9], [0, 3, 6, 9], [1, 2, 5, 6]):
                 iset = IndexedSet(range(10))
                 for p in pops:
                     iset.discard(p)
                 fresh, ref = IndexedSet(iset), list(iset)
                 for start in bounds:
                     for stop in bounds:
                         for step in (None, 1, 2, 3, -1, -2, -3):
                             s = slice(start, stop, step)
                             assert list(iset[s]) == list(fresh[s]), (pops, s)
                             if step is None or step > 0:
                                 assert list(iset[s]) == ref[s], (pops, s)
             ''')]),
    dict(id="debug-spooled-position", kind="debug", repo="boltons", commit="d885f05e9", modules=["ioutils.py", "typeutils.py"],
         prompt="`boltons.ioutils` 的 spooled 檔案物件有幾個讀寫位置的問題：讀過 `SpooledStringIO.len` 之後，讀取的位置就跑掉了；"
                "`truncate()` 會把目前的位置移到截斷的地方；`readline(0)` 應該回傳空的結果，卻讀了一整行。找出原因並修好。",
         tests=T('''
             import unittest
             from boltons.ioutils import SpooledBytesIO, SpooledStringIO

             class Spooled(unittest.TestCase):
                 def test_bytes_round_trip(self):
                     s = SpooledBytesIO()
                     s.write(b'abc')
                     s.seek(0)
                     self.assertEqual(s.read(), b'abc')

                 def test_text_len(self):
                     s = SpooledStringIO()
                     s.write('a\u2603bcd')
                     self.assertEqual(s.len, 5)
             '''),
         checks=[T('''
             from boltons.ioutils import SpooledStringIO, SpooledBytesIO
             s = SpooledStringIO(); s.write('a\u2603bcd'); s.seek(1)
             assert s.len == 5 and s.tell() == 1, s.tell()
             assert s.read() == '\u2603bcd'
             b = SpooledBytesIO(); b.write(b'a\\nb\\n'); b.seek(0)
             assert b.readline(0) == b'' and b.readline() == b'a\\n'
             f = SpooledBytesIO(); f.write(b'0123456789abcde'); f.truncate(10)
             assert f.tell() == 15 and f.getvalue() == b'0123456789', f.tell()
             ''')]),
    dict(id="debug-metric-digit", kind="debug", repo="humanize", commit="e46732ed2",
         prompt="`humanize.metric(9999)` 多了一位有效數字，應該顯示「10.0 k」；`metric(99999)`、`metric(9.99999)` 與負數也有類似的問題。找出原因並修好。",
         tests=T('''
             import unittest
             import humanize

             class Metric(unittest.TestCase):
                 def test_values(self):
                     self.assertEqual(humanize.metric(1000, "", 0), "1 k")
                     self.assertEqual(humanize.metric(100, "", 1), "100")
                     self.assertEqual(humanize.metric(10.5123, "", 3), "10.5")
             '''),
         checks=[T('''
             import humanize
             for args, want in (((9999,), "10.0 k"), ((99999,), "100 k"), ((9.99999,), "10.0"), ((-9999,), "-10.0 k"),
                                ((9.999, "", 2), "10"), ((999.4,), "999"), ((1000, "", 0), "1 k"), ((10.5123, "", 3), "10.5")):
                 got = humanize.metric(*args)
                 assert got == want, (args, got, want)
             ''')]),
    dict(id="debug-fractional-whole", kind="debug", repo="humanize", commit="08cf2c302",
         prompt="`humanize.fractional(0.9999999)` 的輸出很怪，應該就是「1」；`2.9999999` 應該是「3」，負數也一樣。找出原因並修好。",
         tests=T('''
             import unittest
             import humanize

             class Fractional(unittest.TestCase):
                 def test_values(self):
                     self.assertEqual(humanize.fractional(-1.3), "-1 3/10")
                     self.assertEqual(humanize.fractional(-0.5), "-1/2")
                     self.assertEqual(humanize.fractional(0.3), "3/10")
             '''),
         checks=[T('''
             import humanize
             for value, want in ((0, "0"), (0.0, "0"), (2.9999999, "3"), (0.9999999, "1"), (-2.9999999, "-3"),
                                 (-1.3, "-1 3/10"), (-0.5, "-1/2"), (0.3, "3/10")):
                 got = humanize.fractional(value)
                 assert got == want, (value, got, want)
             ''')]),
    # ---- test-first: a change request; graded on the fix and on a test that catches the bug ----
    dict(id="tf-singularize-ss", kind="test-first", repo="boltons", commit="1e61524a7", modules=["strutils.py"],
         prompt="`boltons.strutils.singularize('glass')` 回傳 'glas'，`'boss'` 變成 'bos'。以 ss 結尾的字本來就是單數，請修正；大小寫的處理照舊。",
         tests=T('''
             import unittest
             from boltons import strutils

             class Singularize(unittest.TestCase):
                 def test_plurals(self):
                     self.assertEqual(strutils.singularize('dogs'), 'dog')
                     self.assertEqual(strutils.singularize('Glasses'), 'Glass')
                     self.assertEqual(strutils.singularize('BUSES'), 'BUS')
             '''),
         regression=T('''
             import unittest
             from boltons import strutils

             class DoubleS(unittest.TestCase):
                 def test_double_s_stays(self):
                     self.assertEqual(strutils.singularize('glass'), 'glass')
             '''),
         checks=[T('''
             from boltons import strutils
             s = strutils.singularize
             for word in ('glass', 'boss', 'class', 'kiss', 'address', 'business', 'Glass', 'BOSS'):
                 assert s(word) == word, (word, s(word))
             assert s('dogs') == 'dog' and s('Glasses') == 'Glass'
             ''')]),
    dict(id="tf-bytes2human-1024", kind="test-first", repo="boltons", commit="766b55473", modules=["strutils.py"],
         prompt="`boltons.strutils.bytes2human(1024)` 回傳 '1024B'，應該是 '1K'；1024 的每一個整數次方都有同樣的問題。請修正。",
         tests=T('''
             import unittest
             from boltons import strutils

             class Bytes2Human(unittest.TestCase):
                 def test_values(self):
                     self.assertEqual(strutils.bytes2human(0), '0B')
                     self.assertEqual(strutils.bytes2human(2048), '2K')
                     self.assertEqual(strutils.bytes2human(1023), '1023B')
             '''),
         regression=T('''
             import unittest
             from boltons import strutils

             class Powers(unittest.TestCase):
                 def test_exact_power(self):
                     self.assertEqual(strutils.bytes2human(1024), '1K')
             '''),
         checks=[T('''
             from boltons import strutils
             b = strutils.bytes2human
             assert b(1024) == '1K', b(1024)
             assert b(1024 ** 2) == '1M' and b(1024 ** 3) == '1G' and b(1024 ** 4) == '1T'
             assert b(1023) == '1023B' and b(1024 ** 2 - 1, 1) == '1024.0K'
             assert b(0) == '0B' and b(2048) == '2K'
             ''')]),
    dict(id="tf-intword-carry", kind="test-first", repo="humanize", commit="ca892b368",
         prompt="`humanize.intword(10**24 - 1)` 顯示「1000.0 sextillion」，應該是「1.0 septillion」。很大的數字在進位時都有這個問題，請修正。",
         tests=T('''
             import unittest
             import humanize

             class IntWord(unittest.TestCase):
                 def test_values(self):
                     self.assertEqual(humanize.intword(1000000), "1.0 million")
                     self.assertEqual(humanize.intword(1200000000), "1.2 billion")
                     self.assertEqual(humanize.intword(999999), "1.0 million")
             '''),
         regression=T('''
             import unittest
             import humanize

             class Carry(unittest.TestCase):
                 def test_large_carry(self):
                     self.assertEqual(humanize.intword(10**24 - 1), "1.0 septillion")
             '''),
         checks=[T('''
             import humanize
             units = ["thousand", "million", "billion", "trillion", "quadrillion", "quintillion", "sextillion",
                      "septillion", "octillion", "nonillion", "decillion"]
             for i, exponent in enumerate(range(6, 34, 3), start=1):
                 value = 10**exponent - 1
                 assert humanize.intword(value) == f"1.0 {units[i]}", (exponent, humanize.intword(value))
                 assert humanize.intword(value, "%.0f") == f"1 {units[i]}"
             assert humanize.intword(10**36) == "1000.0 decillion"
             assert humanize.intword(2 * 10**100) == "2.0 googol"
             assert humanize.intword(1200000000) == "1.2 billion"
             ''')]),
    dict(id="tf-backoff-factor-one", kind="test-first", repo="boltons", commit="ead236e27", modules=["iterutils.py", "typeutils.py"],
         prompt="`boltons.iterutils.backoff(1, 10, factor=1.0)` 會丟 ZeroDivisionError。factor=1.0（固定間隔）在有給 count 時應該可以用；"
                "沒給 count、而且 start 不等於 stop 時，應該丟清楚的 ValueError；start 等於 stop 時回傳一個值。請修正。",
         tests=T('''
             import unittest
             from boltons.iterutils import backoff

             class Backoff(unittest.TestCase):
                 def test_growth(self):
                     self.assertEqual(backoff(1, 10), [1.0, 2.0, 4.0, 8.0, 10.0])
                     self.assertEqual(backoff(1, 10, count=3), [1.0, 2.0, 4.0])
             '''),
         regression=T('''
             import unittest
             from boltons.iterutils import backoff

             class Constant(unittest.TestCase):
                 def test_no_growth_needed(self):
                     self.assertEqual(backoff(5, 5, factor=1.0), [5.0])
             '''),
         checks=[T('''
             from boltons.iterutils import backoff
             assert backoff(1, 10, count=5, factor=1.0) == [1.0] * 5
             assert backoff(2, 10, count=3, factor=1.0) == [2.0] * 3
             assert backoff(5, 5, factor=1.0) == [5.0]
             for args in ((1, 10), (0, 10)):
                 try:
                     backoff(*args, factor=1.0)
                 except ValueError:
                     pass
                 else:
                     raise AssertionError(f"no ValueError for {args}")
             assert backoff(1, 10) == [1.0, 2.0, 4.0, 8.0, 10.0]
             ''')]),
    # ---- write-plan: a plan by the subject, then a new session that only follows it ----
    dict(id="plan-spooled-write", kind="plan", repo="boltons", commit="4e5faa3d7", modules=["ioutils.py", "typeutils.py"],
         prompt="`boltons.ioutils.SpooledBytesIO` 和標準函式庫的檔案物件不相容：`write()` 沒有回傳寫入的位元組數、不收 `memoryview` 這類 bytes-like 物件，"
                "包在 `io.BufferedWriter` 裡也不能用。先不要改程式：把修正計畫寫成 PLAN.md，讓另一個沒看過這段對話的人照著就能做完。",
         tests=T('''
             import unittest
             from boltons.ioutils import SpooledBytesIO

             class Writing(unittest.TestCase):
                 def test_write_then_read(self):
                     s = SpooledBytesIO()
                     s.write(b'abc')
                     self.assertEqual(s.getvalue(), b'abc')
             '''),
         checks=[T('''
             import io
             from boltons.ioutils import SpooledBytesIO
             w = SpooledBytesIO()
             assert w.write(b'abc') == 3 and w.write(b'') == 0 and w.getvalue() == b'abc'
             r = SpooledBytesIO(max_size=2)
             assert r.write(memoryview(b'abcd')) == 4 and r._rolled and r.getvalue() == b'abcd'
             b = SpooledBytesIO()
             writer = io.BufferedWriter(b)
             writer.write(b'payload')
             writer.flush()
             assert b.getvalue() == b'payload'
             ''')]),
    dict(id="plan-tableutils-degenerate", kind="plan", repo="boltons", commit="eb659013f", modules=["tableutils.py", "typeutils.py"],
         prompt="`boltons.tableutils.Table.to_text()` 遇到幾種邊緣情況會當掉：空的表格、標題是 None、沒有標題、標題比資料欄少。"
                "先不要改程式：把修正計畫寫成 PLAN.md，讓另一個沒看過這段對話的人照著就能做完；結果要和 `to_html()` 對這些情況的處理一致。",
         tests=T('''
             import unittest
             from boltons.tableutils import Table

             class ToText(unittest.TestCase):
                 def test_simple(self):
                     t = Table([['a', 'b'], [1, 2]])
                     lines = t.to_text().splitlines()
                     self.assertEqual(len(lines), 3)
             '''),
         checks=[T('''
             from boltons.tableutils import Table
             assert Table([[]]).to_text() == ''
             t = Table([[None, 'b'], [1, 2]])
             assert [c.strip() for c in t.to_text().splitlines()[0].split(' | ')][0] == 'None'
             t = Table([[], [1]])
             assert t.headers == [] and t.to_text() == '1', repr(t.to_text())
             t = Table([[1, 2]], headers=[])
             t.headers = ['a']
             assert [c.strip() for c in t.to_text().splitlines()[0].split(' | ')] == ['a', 'None']
             assert len(Table([['a', 'b'], [1, 2]]).to_text().splitlines()) == 3
             ''')]),
    dict(id="plan-jsonl-seek", kind="plan", repo="boltons", commit="f1034b07d", modules=["jsonutils.py"],
         prompt="`boltons.jsonutils.JSONLIterator` 有兩種情況會一直讀下去停不下來：`rel_seek` 落在沒有結尾換行的最後一行中間，以及 `rel_seek` 是負數。"
                "先不要改程式：把修正計畫寫成 PLAN.md，讓另一個沒看過這段對話的人照著就能做完。",
         tests=T('''
             import io
             import unittest
             from boltons.jsonutils import JSONLIterator

             class Iterate(unittest.TestCase):
                 def test_all_lines(self):
                     self.assertEqual(list(JSONLIterator(io.StringIO('{"1": 1}\\n{"2": 2}\\n'))), [{"1": 1}, {"2": 2}])
             '''),
         checks=[T('''
             import io, os, tempfile
             from boltons.jsonutils import JSONLIterator
             class Capped:
                 def __init__(self, fo):
                     self._fo, self._reads = fo, 0
                 def read(self, size=-1):
                     self._reads += 1
                     if self._reads > 100:
                         raise RuntimeError("read() called more than 100 times")
                     return self._fo.read(size)
                 def __iter__(self):
                     return iter(self._fo)
                 def __getattr__(self, name):
                     return getattr(self._fo, name)
             folder = tempfile.mkdtemp()
             path = os.path.join(folder, "a.jsonl")
             with open(path, "w") as f:
                 f.write('{"1": 1}\\n{"2": 2}')
             assert list(JSONLIterator(Capped(open(path)), rel_seek=0.9)) == []
             data = os.path.join(folder, "b.jsonl")
             with open(data, "w") as f:
                 f.write("".join('{"n": %d}\\n' % i for i in range(20)))
             ref = list(JSONLIterator(open(data)))
             got = list(JSONLIterator(Capped(open(data)), rel_seek=-0.5))
             assert got and got[-1] == ref[-1] and len(got) < len(ref), got
             assert list(JSONLIterator(open(data))) == ref
             ''')]),
    dict(id="plan-omd-copy", kind="plan", repo="boltons", commit="ebc7a8f77", modules=["dictutils.py", "typeutils.py"],
         prompt="`boltons.dictutils.OrderedMultiDict` 被 `copy.copy()` 或 `copy.deepcopy()` 之後，同一個 key 的多個值會被壓成一個（`pickle` 卻正常）。"
                "先不要改程式：把修正計畫寫成 PLAN.md，讓另一個沒看過這段對話的人照著就能做完。",
         tests=T('''
             import pickle
             import unittest
             from boltons.dictutils import OrderedMultiDict as OMD

             class Copying(unittest.TestCase):
                 def test_pickle_keeps_values(self):
                     omd = OMD([('a', 1), ('a', 2), ('b', 3)])
                     self.assertEqual(pickle.loads(pickle.dumps(omd)).getlist('a'), [1, 2])
             '''),
         checks=[T('''
             import copy, pickle
             from boltons.dictutils import OrderedMultiDict as OMD
             omd = OMD([('a', 1), ('a', 2), ('b', 3)])
             shallow = copy.copy(omd)
             assert shallow == omd and shallow.getlist('a') == [1, 2], shallow.getlist('a')
             deep = copy.deepcopy(omd)
             assert deep == omd and deep.getlist('a') == [1, 2]
             nested = OMD([('x', [1]), ('x', [2])])
             nested_copy = copy.deepcopy(nested)
             nested_copy.getlist('x')[0].append(99)
             assert nested.getlist('x') == [[1], [2]]
             assert pickle.loads(pickle.dumps(omd)).getlist('a') == [1, 2]
             ''')]),
]

CATCHES = T('''
    """Hidden check for test-first tasks: the subject's tests must pass on its code and fail on the original code."""
    import os, shutil, subprocess, sys, tempfile
    here = os.getcwd()
    tests = os.path.join(here, "tests")
    run = lambda folder: subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "."],
                                        cwd=folder, capture_output=True, text=True, timeout=60)
    mine = run(here)
    if mine.returncode != 0:
        sys.exit("the subject's tests do not pass on its own code:\\n" + mine.stderr[-1500:])
    folder = tempfile.mkdtemp()
    shutil.copytree(os.path.join(here, "_original"), folder, dirs_exist_ok=True)
    shutil.copytree(tests, os.path.join(folder, "tests"))
    old = run(folder)
    if old.returncode == 0:
        sys.exit("no test fails on the original code, so none catches the bug")
    print("tests catch the bug")
    ''')


def build(out: Path) -> list[dict]:
    if out.exists():
        shutil.rmtree(out)
    entries, sources = [], []
    for task in TASKS:
        repo, commit = task["repo"], task["commit"]
        parent = subprocess.run(["git", "-C", str(SRC / repo), "rev-parse", f"{commit}^"], capture_output=True, text=True, check=True).stdout.strip()
        full = subprocess.run(["git", "-C", str(SRC / repo), "rev-parse", commit], capture_output=True, text=True, check=True).stdout.strip()
        material = out / "materials" / task["id"]
        for name, data in package(repo, parent, task.get("modules", [])).items():
            (material / name).parent.mkdir(parents=True, exist_ok=True)
            (material / name).write_bytes(data)
        (material / "tests").mkdir()
        (material / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (material / "tests" / "test_given.py").write_text(task["tests"].lstrip(), encoding="utf-8")
        entry = {"id": task["id"], "kind": task["kind"], "source": f"materials/{task['id']}",
                 "sandbox": {"image": IMAGE, "command": RUN_TESTS, "timeout": 120},
                 "checks": {"python": task["checks"]}}
        if task["kind"] == "plan":
            entry["parts"] = [{"prompt": task["prompt"]},
                              {"prompt": "照 PLAN.md 實作。計畫沒寫到的地方用最小的改動，不要重寫計畫。", "model": "switch"}]
            entry["checks"]["python"] = ["import os\nassert os.path.isfile('PLAN.md'), 'no PLAN.md'"] + task["checks"]
        else:
            entry["parts"] = [{"prompt": task["prompt"]}]
        if task["kind"] == "test-first":
            hidden = out / "hidden" / task["id"]
            for name, data in package(repo, parent, task.get("modules", [])).items():
                if name != "LICENSE":
                    (hidden / "_original" / name).parent.mkdir(parents=True, exist_ok=True)
                    (hidden / "_original" / name).write_bytes(data)
            (hidden / "_catches.py").write_text(CATCHES.lstrip(), encoding="utf-8")
            entry["checks"].update(hidden=f"hidden/{task['id']}", command="python -B _catches.py", timeout=120)
        entries.append(entry)
        url, licence = UPSTREAM[repo]
        sources.append(f"| `{task['id']}` | [{repo}]({url}) | `{parent}`（修正 `{full}` 的前一版） | {licence} |")
    data = {"version": 1, "startup": "依本次範圍完成任務。只使用這個目錄的材料；不連網、不安裝、不推送。不必詢問已明確的條件。",
            "notes": "Inventory item 17 pilot (2026-12-15). Materials are upstream files before a real fix; hidden checks come from "
                     "the tests the authors added with it. test-first tasks also need a test of the subject's that fails on the original code.",
            "tasks": entries}
    (out / "tasks.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / "SOURCES.md").write_text(
        "# 題目的來源\n\n每一題的材料是上游專案在一次真實修正之前的檔，隱藏檢查改寫自原作者隨修正加的測試；各資料夾保留原專案的授權檔。"
        "產生方式見 `studies/records/skills-pilot-2026-12-15.md`。\n\n| 題目 | 專案 | 版本 | 授權 |\n|---|---|---|---|\n"
        + "\n".join(sources) + "\n", encoding="utf-8")
    return entries


def _docker(folder: Path, command: str) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", "65534:65534", "-e", "HOME=/tmp",
                           "-v", f"{folder}:/work", "-w", "/work", IMAGE, "sh", "-c", command],
                          capture_output=True, text=True, timeout=300)


def _python_checks(folder: Path, codes: list[str]) -> list[bool]:
    import shlex
    results = []
    for code in codes:
        got = _docker(folder, "python -I -B -c " + shlex.quote("import sys; sys.path.append('.')\n" + code + "\nprint('MARK-OK')"))
        results.append("MARK-OK" in got.stdout)
    return results


def validate(out: Path) -> bool:
    ok = True
    data = json.loads((out / "tasks.json").read_text(encoding="utf-8"))
    for task, spec in zip(data["tasks"], TASKS):
        with tempfile.TemporaryDirectory() as temp:
            pristine = Path(temp) / "pristine"
            shutil.copytree(out / task["source"], pristine)
            os_chmod_tree(pristine)
            given = _docker(pristine, RUN_TESTS)
            checks = [c for c in task["checks"]["python"] if "PLAN.md" not in c]
            before = _python_checks(pristine, checks)
            fixed = Path(temp) / "fixed"
            shutil.copytree(pristine, fixed)
            repo, commit = spec["repo"], spec["commit"]
            for name in package(repo, commit, spec.get("modules", [])):
                if name.endswith(".py") and not name.endswith("_version.py"):
                    (fixed / name).write_bytes(package(repo, commit, spec.get("modules", []))[name])
            after = _python_checks(fixed, checks)
            line = f"{task['id']:30} given tests on original: {'pass' if given.returncode == 0 else 'FAIL'}; hidden before: {before}; after fix: {after}"
            good = given.returncode == 0 and not all(before) and all(after)
            if spec["kind"] == "test-first":
                hidden = out / task["checks"]["hidden"]
                for case, add_test in (("fix only", False), ("fix + regression test", True)):
                    trial = Path(temp) / case.replace(" ", "-").replace("+", "and")
                    shutil.copytree(fixed, trial)
                    if add_test:
                        (trial / "tests" / "test_regression.py").write_text(spec["regression"].lstrip(), encoding="utf-8")
                    shutil.copytree(hidden, trial, dirs_exist_ok=True)
                    os_chmod_tree(trial)
                    got = _docker(trial, task["checks"]["command"])
                    line += f"; catches ({case}): {'pass' if got.returncode == 0 else 'fail'}"
                    good &= (got.returncode == 0) == add_test
            print(("OK   " if good else "BAD  ") + line)
            ok &= good
    return ok


def os_chmod_tree(folder: Path) -> None:
    import os
    for path in [folder, *folder.rglob("*")]:
        os.chmod(path, 0o777 if path.is_dir() else 0o666)


if __name__ == "__main__":
    target = Path(sys.argv[1])
    build(target)
    print("built", len(TASKS), "tasks into", target)
    if "--validate" in sys.argv:
        sys.exit(0 if validate(target) else 1)

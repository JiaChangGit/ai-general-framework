#!/usr/bin/env python3
"""run_tests.py [REPO] [WORD ...] [--prove BASE]: the unittest suite in tests/, one process per module, side by side.

The same tests as `python -m unittest discover -s tests`, sooner. REPO is this repository unless the first word is a
folder; WORD keeps the modules whose name contains it. Modules with many slow tests are split into several processes.

--prove BASE asks whether the tests written since the commit BASE catch anything: it runs each added or edited test on
the code as it is now and on the code of BASE (a temporary clone; this folder is not touched). A test that passes on
both does not show that the change was needed. The idea is ffmpeg-skill's revert_proof.py (MIT).
"""
from __future__ import annotations

import ast
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

SKIPPED = "skipped"
SPLIT = {"test_ask": 8, "test_eval_impact": 6, "test_guard_hook": 4, "test_guard_bypasses": 3, "test_manage": 4}


def side_by_side(most: int) -> int:
    """How many processes: one took about 50 MB (2026-12-24), counted as 150, and 1 GB stays free. Without a number to read, the processors decide."""
    try:
        free = re.search(r"^MemAvailable:\s+(\d+) kB", Path("/proc/meminfo").read_text(encoding="utf-8"), re.M)
    except OSError:
        free = None
    return max(2, min(most, (int(free[1]) // 1024 - 1024) // 150)) if free else max(2, most)


def names(suite) -> list[str]:
    return [name for item in suite for name in (names(item) if isinstance(item, unittest.TestSuite) else [item.id()])]


def jobs(root: Path, words: list[str]) -> list[tuple[str, list[str]]]:
    """What unittest is given in each process, the split modules first because they take longest."""
    whole, parts = [], []
    for path in sorted((root / "tests").glob("test_*.py")):
        if words and not any(word in path.stem for word in words):
            continue
        count = SPLIT.get(path.stem, 1)
        if count == 1:
            whole.append((path.stem, ["discover", "-s", "tests", "-p", path.name]))
            continue
        found = names(unittest.defaultTestLoader.loadTestsFromName(f"tests.{path.stem}"))
        parts += [(f"{path.stem}[{n + 1}/{count}]", found[n::count]) for n in range(count) if found[n::count]]
    return parts + whole


def git(root: Path, *arguments: str) -> str:
    done = subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode:
        raise SystemExit(f"git {arguments[0]}: {done.stderr.strip()[-300:]}")
    return done.stdout


def new_tests(root: Path, base: str) -> list[str]:
    """The test methods in tests/test_*.py that were added or edited since base, committed or not."""
    changed: dict[str, set[int] | None] = {name: None for name in git(root, "ls-files", "--others", "--exclude-standard", "--", "tests").splitlines()}
    name = None
    for line in git(root, "diff", "-U0", "--no-color", "--no-ext-diff", "--no-renames", "--src-prefix=a/", "--dst-prefix=b/", base, "--", "tests").splitlines():
        if line.startswith("+++ "):
            name = line[6:] if line.startswith("+++ b/") else None
        elif name and (hunk := re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", line)):
            first, count = int(hunk[1]), int(hunk[2] or 1)
            changed.setdefault(name, set()).update(range(first, first + max(count, 1)))
    found = []
    for name, lines in sorted(changed.items()):
        path = root / name
        if path.parent != root / "tests" or not re.fullmatch(r"test_\w+\.py", path.name) or not path.is_file():
            continue
        for group in ast.parse(path.read_text(encoding="utf-8")).body:
            for item in group.body if isinstance(group, ast.ClassDef) else []:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test"):
                    start = min([item.lineno, *(mark.lineno for mark in item.decorator_list)])
                    if lines is None or lines & set(range(start, item.end_lineno + 1)):
                        found.append(f"tests.{path.stem}.{group.name}.{item.name}")
    return found


def one(root: Path, test: str) -> str | None:
    """None when the test passes there, SKIPPED, or the last line of the first error."""
    done = subprocess.run([sys.executable, "-X", "utf8", "-B", "-m", "unittest", test], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if not done.returncode:
        return SKIPPED if "skipped=" in done.stderr else None
    errors = re.findall(r"^(\w[\w.]*(?:Error|Exception|Failure|Exit|Expired|Interrupt)\b.*)$", done.stderr, re.M)
    return (errors[0] if errors else (done.stderr.strip().splitlines() or ["no output"])[-1])[:160]


def prove(root: Path, base: str) -> int:
    base = git(root, "rev-parse", "--verify", "--end-of-options", base + "^{commit}").strip()
    tests = new_tests(root, base)
    if not tests:
        print(f"no test was added or edited since {base[:7]}")
        return 1
    with tempfile.TemporaryDirectory(prefix="agf-prove-") as temp:
        old = Path(temp) / "old"
        git(root, "clone", "--quiet", "--shared", "--no-checkout", str(root), str(old))
        git(old, "checkout", "--quiet", "--detach", base)
        shutil.rmtree(old / "tests", ignore_errors=True)
        shutil.copytree(root / "tests", old / "tests", ignore=shutil.ignore_patterns("__pycache__"))
        with ThreadPoolExecutor(side_by_side((os.cpu_count() or 4) // 2)) as pool:
            after, before = list(pool.map(lambda test: one(root, test), tests)), list(pool.map(lambda test: one(old, test), tests))
    count = dict.fromkeys(("proves", "same", "skip", "BROKEN"), 0)
    for test, now, then in zip(tests, after, before):
        kind = "skip" if SKIPPED in (now, then) else "BROKEN" if now else "proves" if then else "same"
        count[kind] += 1
        print(f"{kind:<6} {test}{': ' + (now or then) if kind in ('BROKEN', 'proves') else ''}")
    print(f"{len(tests)} new or edited tests since {base[:7]}: {count['proves']} fail on the old code, {count['same']} pass on both, "
          f"{count['skip']} skipped, {count['BROKEN']} fail now")
    return int(bool(count["BROKEN"]) or not count["proves"])


def main(arguments: list[str]) -> int:
    here = Path(__file__).resolve().parents[1]
    base = None
    if "--prove" in arguments:
        at = arguments.index("--prove")
        if at + 1 >= len(arguments):
            print("--prove needs the commit to compare with, for example --prove main")
            return 2
        base = arguments[at + 1]
        del arguments[at:at + 2]
    root = Path(arguments.pop(0)).resolve() if arguments and Path(arguments[0]).is_dir() else here
    if base is not None:
        return prove(root, base)
    os.chdir(root)
    sys.path.insert(0, str(root))
    chosen = jobs(root, arguments)
    if not chosen:
        print("no test module matches")
        return 2

    def run(job):
        start = time.time()
        return *job, subprocess.run([sys.executable, "-X", "utf8", "-B", "-m", "unittest", *job[1]], cwd=root, capture_output=True, text=True,
                                    encoding="utf-8", errors="replace"), time.time() - start

    start, total, skipped, bad = time.time(), 0, 0, 0
    with ThreadPoolExecutor(side_by_side((os.cpu_count() or 4) * 3 // 4)) as pool:
        for name, _, done, seconds in pool.map(run, chosen):
            ran = re.search(r"^Ran (\d+) test", done.stderr, re.M)
            count, left_out = int(ran[1]) if ran else 0, sum(map(int, re.findall(r"skipped=(\d+)", done.stderr)))
            total, skipped = total + count, skipped + left_out
            if done.returncode or not count + left_out:  # a module without a test is a mistake, not a pass
                bad += 1
                print(f"FAIL {name}\n{done.stderr[-2500:]}")
            elif seconds > 20:
                print(f"slow {name}: {seconds:.0f} s")
    print(f"{total} tests, {skipped} skipped, {bad} of {len(chosen)} processes failed, {time.time() - start:.0f} s")
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

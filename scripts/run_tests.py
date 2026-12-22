#!/usr/bin/env python3
"""run_tests.py [REPO] [WORD ...]: the unittest suite in tests/, one process per module, side by side.

The same tests as `python -m unittest discover -s tests`, sooner. REPO is this repository unless the first word is a
folder; WORD keeps the modules whose name contains it. Modules with many slow tests are split into several processes.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import unittest

SPLIT = {"test_ask": 8, "test_eval_impact": 6, "test_guard_hook": 4, "test_guard_bypasses": 3, "test_manage": 4}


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


def main(arguments: list[str]) -> int:
    here = Path(__file__).resolve().parents[1]
    root = Path(arguments.pop(0)).resolve() if arguments and Path(arguments[0]).is_dir() else here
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
    with ThreadPoolExecutor(max(2, (os.cpu_count() or 4) * 3 // 4)) as pool:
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

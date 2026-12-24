"""The parallel runner runs the same tests as unittest discovery and fails when one of them does."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run_tests.py"
spec = importlib.util.spec_from_file_location("run_tests", SCRIPT)
run_tests = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_tests)
CASE = "import unittest\n\n\nclass Case(unittest.TestCase):\n"


class RunnerTests(unittest.TestCase):
    def test_little_memory_means_fewer_processes(self):
        for free_mb, expected in ((8000, 12), (2024, 6), (500, 2)):
            with mock.patch.object(run_tests.Path, "read_text", return_value=f"MemFree: 1 kB\nMemAvailable:   {free_mb * 1024} kB\n"):
                self.assertEqual(run_tests.side_by_side(12), expected)
        with mock.patch.object(run_tests.Path, "read_text", side_effect=OSError):  # Windows, macOS
            self.assertEqual((run_tests.side_by_side(12), run_tests.side_by_side(1)), (12, 2))

    def suite(self, **modules):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        (root / "tests").mkdir()
        for name, body in modules.items():
            (root / "tests" / f"test_{name}.py").write_text(CASE + body, encoding="utf-8")
        return root

    def run_it(self, *arguments):
        done = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, arguments)], capture_output=True, text=True, encoding="utf-8")
        return done.returncode, done.stdout

    def test_it_counts_and_fails_like_unittest(self):
        good = "    def test_a(self):\n        pass\n\n    @unittest.skip('no tool')\n    def test_b(self):\n        pass\n"
        root = self.suite(good=good, bad="    def test_c(self):\n        self.fail('here is why')\n")
        code, output = self.run_it(root)
        self.assertEqual(code, 1)
        self.assertIn("FAIL test_bad", output)
        self.assertIn("here is why", output)
        self.assertIn("3 tests, 1 skipped, 1 of 2 processes failed", output)
        code, output = self.run_it(root, "good")
        self.assertEqual((code, output.startswith("2 tests, 1 skipped, 0 of 1 processes failed")), (0, True), output)
        self.assertEqual(self.run_it(root, "nothing")[0], 2, "no test at all is not a pass")

    def test_a_module_without_a_test_fails_and_a_skipped_one_does_not(self):
        self.assertEqual(self.run_it(self.suite(good="    def test_a(self):\n        pass\n", empty="    pass\n"))[0], 1)
        self.assertEqual(self.run_it(self.suite(skipped="    pass\n\n\nraise unittest.SkipTest('no tool')\n"))[0], 0)

    def test_a_module_that_cannot_be_imported_fails(self):
        root = self.suite(broken="    import nowhere_at_all\n")
        code, output = self.run_it(root)
        self.assertEqual(code, 1)
        self.assertIn("nowhere_at_all", output)

    def test_prove_runs_the_new_tests_on_the_old_code(self):
        old = "    def test_kept(self):\n        self.assertEqual(code.double(0), 0)\n"
        root = self.suite()
        case = root / "tests" / "test_code.py"
        case.write_text("import code_under_test as code\n" + CASE + old, encoding="utf-8")
        (root / "code_under_test.py").write_text("def double(n):\n    return n * n\n", encoding="utf-8")
        git = lambda *words: subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *words],
                                            check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q"), git("add", "."), git("commit", "-qm", "old")
        base = git("rev-parse", "HEAD")
        self.assertEqual(self.run_it(root, "--prove", base), (1, f"no test was added or edited since {base[:7]}\n"))
        (root / "code_under_test.py").write_text("def double(n):\n    return n + n\n", encoding="utf-8")
        case.write_text(case.read_text(encoding="utf-8") + "\n    def test_two(self):\n        self.assertEqual(code.double(2), 4)\n", encoding="utf-8")
        code, output = self.run_it(root, "--prove", base)
        self.assertEqual(code, 1, "2 * 2 is 4 as well, so this test shows nothing")
        self.assertIn("same   tests.test_code.Case.test_two\n", output)
        self.assertNotIn("test_kept", output)
        git("add", "."), git("commit", "-qm", "new")  # committed or not, both count
        (root / "tests" / "test_more.py").write_text(case.read_text(encoding="utf-8").replace("double(2), 4", "double(3), 6"), encoding="utf-8")
        code, output = self.run_it(root, "--prove", base)
        self.assertEqual(code, 0, output)
        self.assertIn("proves tests.test_more.Case.test_two: AssertionError: 9 != 6\n", output)
        self.assertIn("3 new or edited tests since", output)
        self.assertEqual(git("status", "--porcelain"), "?? tests/test_more.py", "the folder itself is left alone")
        (root / "code_under_test.py").write_text("def double(n):\n    return 0\n", encoding="utf-8")
        code, output = self.run_it(root, "--prove", base)
        self.assertEqual((code, "BROKEN tests.test_more.Case.test_two: AssertionError: 0 != 6" in output), (1, True), output)
        self.assertEqual(self.run_it(root, "--prove")[0], 2)
        self.assertNotEqual(self.run_it(root, "--prove", "no-such-commit")[0], 0)

    def test_a_split_module_runs_every_test_once(self):
        whole = run_tests.names(unittest.defaultTestLoader.loadTestsFromName("tests.test_run_tests"))
        with mock.patch.dict(run_tests.SPLIT, {"test_run_tests": 2}):
            parts = [part for name, part in run_tests.jobs(ROOT, ["test_run_tests"])]
        self.assertEqual(len(parts), 2)
        self.assertEqual(sorted(sum(parts, [])), sorted(whole))
        self.assertEqual(set(run_tests.SPLIT) - {path.stem for path in (ROOT / "tests").glob("test_*.py")}, set(), "a renamed module would run unsplit")


if __name__ == "__main__":
    unittest.main()

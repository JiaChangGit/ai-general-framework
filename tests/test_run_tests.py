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

    def test_a_split_module_runs_every_test_once(self):
        whole = run_tests.names(unittest.defaultTestLoader.loadTestsFromName("tests.test_run_tests"))
        with mock.patch.dict(run_tests.SPLIT, {"test_run_tests": 2}):
            parts = [part for name, part in run_tests.jobs(ROOT, ["test_run_tests"])]
        self.assertEqual(len(parts), 2)
        self.assertEqual(sorted(sum(parts, [])), sorted(whole))
        self.assertEqual(set(run_tests.SPLIT) - {path.stem for path in (ROOT / "tests").glob("test_*.py")}, set(), "a renamed module would run unsplit")


if __name__ == "__main__":
    unittest.main()

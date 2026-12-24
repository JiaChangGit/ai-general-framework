import json
import os
from contextlib import chdir
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from agf.common import AgfError
from agf.execution import check_project, run_command, validate_checks


class ExecutionTests(unittest.TestCase):
    def test_capture_read_failure_reports_unknown_byte_count(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original_open = Path.open

            class FailingTell:
                def __init__(self, stream):
                    self.stream = stream

                def __getattr__(self, name):
                    return getattr(self.stream, name)

                def tell(self):
                    raise OSError("simulated position failure")

            def open_with_failure(path, *args, **kwargs):
                stream = original_open(path, *args, **kwargs)
                return FailingTell(stream) if path.name == "stdout.bin" else stream

            with mock.patch.object(Path, "open", open_with_failure):
                result = run_command([sys.executable, "-c", "print('done')"], output_dir=root / "run")
            self.assertEqual(result["process_exit_code"], 0)
            self.assertEqual(result["exit_code"], 125)
            self.assertFalse(result["capture_complete"])
            self.assertIsNone(result["stdout_bytes"])
            self.assertIn("simulated position failure", result["capture_error"])
            self.assertEqual(json.loads((root / "run" / "result.json").read_text(encoding="utf-8")), result)

    def test_capture_write_failure_reports_command_already_ran(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original_open = Path.open

            class FailingWrite:
                def __init__(self, stream):
                    self.stream = stream

                def __getattr__(self, name):
                    return getattr(self.stream, name)

                def write(self, data):
                    self.stream.write(data[:2])
                    raise OSError("simulated full disk")

            def open_with_failure(path, *args, **kwargs):
                stream = original_open(path, *args, **kwargs)
                return FailingWrite(stream) if path.name == "stdout.bin" else stream

            with mock.patch.object(Path, "open", open_with_failure):
                result = run_command([sys.executable, "-c", "from pathlib import Path; import os; Path('marker').write_text('ran'); os.write(1,b'output')"],
                                     cwd=root, output_dir=root / "run")
            self.assertEqual((root / "marker").read_text(), "ran")
            self.assertEqual(result["status"], "FAIL")
            self.assertEqual(result["exit_code"], 125)
            self.assertFalse(result["capture_complete"])
            self.assertIn("simulated full disk", result["capture_error"])
            self.assertEqual(result["stdout_bytes"], 2)
            self.assertEqual((root / "run" / "stdout.bin").read_bytes(), b"ou")
            self.assertEqual(json.loads((root / "run" / "result.json").read_text(encoding="utf-8")), result)

    def test_capture_close_failure_is_reported_in_saved_result(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original_open = Path.open

            class FailingClose:
                def __init__(self, stream):
                    self.stream = stream

                def __getattr__(self, name):
                    return getattr(self.stream, name)

                def close(self):
                    self.stream.close()
                    raise OSError("simulated close failure")

            def open_with_failure(path, *args, **kwargs):
                stream = original_open(path, *args, **kwargs)
                return FailingClose(stream) if path.name == "stdout.bin" else stream

            with mock.patch.object(Path, "open", open_with_failure):
                result = run_command([sys.executable, "-c", "print('done')"], output_dir=root / "run")
            self.assertEqual(result["process_exit_code"], 0)
            self.assertEqual(result["exit_code"], 125)
            self.assertFalse(result["capture_complete"])
            self.assertIn("simulated close failure", result["capture_error"])
            self.assertEqual(json.loads((root / "run" / "result.json").read_text(encoding="utf-8")), result)

    def test_an_empty_argument_reaches_the_program_and_an_empty_program_is_refused(self):
        result = run_command([sys.executable, "-c", "import sys; print(sys.argv[1:])", "a", ""])
        self.assertEqual((result["status"], result["stdout"].strip()), ("PASS", "['a', '']"))
        for argv in ([], [""], ["", "a"], [sys.executable, "a\x00b"], [sys.executable, 3], "ls"):
            with self.subTest(argv=argv), self.assertRaisesRegex(AgfError, "starts with a program"):
                run_command(argv)

    def test_unlimited_capture_waits_for_inherited_output_before_success(self):
        child = "import sys,time; time.sleep(0.5); print('late output', flush=True); print('late error', file=sys.stderr, flush=True)"
        parent = "import subprocess,sys; subprocess.Popen([sys.executable,'-c',sys.argv[1]])"
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "run"
            result = run_command([sys.executable, "-c", parent, child], output_dir=output, timeout=5)
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["stdout"].strip(), "late output")
            self.assertEqual(result["stderr"].strip(), "late error")
            self.assertEqual(result["stdout_bytes"], len((output / "stdout.bin").read_bytes()))
            self.assertEqual(result["stderr_bytes"], len((output / "stderr.bin").read_bytes()))
            self.assertEqual(json.loads((output / "result.json").read_text(encoding="utf-8")), result)

    def test_unlimited_capture_times_out_when_descendant_keeps_output_open(self):
        child = "import time; time.sleep(5)"
        parent = "import subprocess,sys; subprocess.Popen([sys.executable,'-c',sys.argv[1]])"
        result = run_command([sys.executable, "-c", parent, child], timeout=1.5)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(result["timed_out"])
        self.assertEqual(result["exit_code"], 124)
        self.assertFalse(result["capture_complete"])
        self.assertEqual(result["process_exit_code"], 0)

    def test_raw_output_limit_bounds_combined_evidence_and_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "run"
            result = run_command([sys.executable, "-c", "import os; os.write(1,b'x'*4096); os.write(2,b'y'*4096)"],
                                 max_output_bytes=128, output_dir=output)
            self.assertEqual(sum((output / name).stat().st_size for name in ("stdout.bin", "stderr.bin")), 128)
            self.assertEqual(result["stdout_bytes"] + result["stderr_bytes"], 128)
            self.assertTrue(result["output_limit_exceeded"])
            self.assertFalse(result["capture_complete"])
            self.assertFalse(result["timed_out"])
            self.assertEqual(result["exit_code"], 125)
            self.assertEqual(result["status"], "FAIL")
            self.assertEqual(json.loads((output / "result.json").read_text(encoding="utf-8")), result)

    def test_raw_output_at_exact_limit_remains_complete(self):
        result = run_command([sys.executable, "-c", "import os; os.write(1,b'x'*64); os.write(2,b'y'*64)"], max_output_bytes=128)
        self.assertEqual(result["stdout"], "x" * 64)
        self.assertEqual(result["stderr"], "y" * 64)
        self.assertTrue(result["capture_complete"])
        self.assertFalse(result["output_limit_exceeded"])
        self.assertEqual(result["status"], "PASS")

    def test_raw_output_limit_stops_verbose_process(self):
        result = run_command([sys.executable, "-c", "import os\nwhile True: os.write(1,b'x'*65536)"], timeout=10, max_output_bytes=1024)
        self.assertEqual(result["stdout_bytes"], 1024)
        self.assertEqual(result["exit_code"], 125)
        self.assertFalse(result["timed_out"])

    def test_concurrent_pipes_share_one_capture_budget(self):
        program = "import os,threading\na=threading.Thread(target=lambda: os.write(1,b'x'*1000000))\na.start()\nos.write(2,b'y'*1000000)\na.join()"
        result = run_command([sys.executable, "-c", program], max_output_bytes=100001)
        self.assertEqual(result["stdout_bytes"] + result["stderr_bytes"], 100001)
        self.assertTrue(result["output_limit_exceeded"])
        self.assertEqual(result["exit_code"], 125)

    def test_byte_budget_cut_inside_utf8_is_not_invalid_child_encoding(self):
        result = run_command([sys.executable, "-c", "import os; os.write(1,'中'.encode())"], max_output_bytes=2)
        self.assertEqual(result["exit_code"], 125)
        self.assertFalse(result["stdout_decode_errors"])
        self.assertFalse(result["capture_complete"])

    def test_quality_check_applies_raw_budget(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp) / "quality.json"
            config.write_text(json.dumps({"version": 1, "checks": [{"name": "verbose", "argv": ["{python}", "-c", "print('x'*1000)"], "max_output_bytes": 20}]}))
            result = check_project(temp, config)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["checks"][0]["exit_code"], 125)

    def test_invalid_raw_limit_has_no_command_or_evidence_side_effect(self):
        with tempfile.TemporaryDirectory() as temp:
            for limit in (0, -1, True, 1.5, "128"):
                with self.subTest(limit=limit), self.assertRaises(AgfError):
                    run_command([sys.executable, "-c", "from pathlib import Path; Path('marker').touch()"],
                                cwd=temp, max_output_bytes=limit, output_dir=Path(temp) / "evidence")
                self.assertFalse((Path(temp) / "marker").exists())
                self.assertFalse((Path(temp) / "evidence").exists())

    def test_bounded_capture_timeout_preserves_prefix(self):
        result = run_command([sys.executable, "-c", "import os,time; os.write(1,b'before'); time.sleep(10)"],
                             timeout=1, max_output_bytes=1024)
        self.assertTrue(result["timed_out"])
        self.assertEqual(result["exit_code"], 124)
        self.assertEqual(result["stdout"], "before")
        self.assertEqual(result["status"], "FAIL")

    def test_argument_boundaries_and_bounded_output(self):
        value = "中文 space & $() ' ;"
        with tempfile.TemporaryDirectory() as temp:
            result = run_command([sys.executable, "-X", "utf8", "-c", "import sys; print(sys.argv[1]); print('x'*1000)", value], cwd=temp, max_chars=100)
        self.assertEqual(result["exit_code"], 0)
        self.assertIn(value, result["stdout"])
        self.assertTrue(result["stdout_truncated"])
        self.assertLessEqual(len(result["stdout"]), 100)

    def test_output_encoding_is_explicit(self):
        argv = [sys.executable, "-c", "import sys; sys.stdout.buffer.write('中文'.encode('cp950'))"]
        wrong = run_command(argv)
        self.assertTrue(wrong["stdout_decode_errors"])
        correct = run_command(argv, encoding="cp950")
        self.assertEqual(correct["stdout"], "中文")
        self.assertFalse(correct["stdout_decode_errors"])

    def test_invalid_codec_is_rejected_before_command_side_effect(self):
        with tempfile.TemporaryDirectory() as temp:
            marker = Path(temp) / "marker"
            with self.assertRaises(AgfError):
                run_command([sys.executable, "-c", "from pathlib import Path; Path('marker').touch()"], cwd=temp, encoding="utf8-typo")
            self.assertFalse(marker.exists())

    def test_nontext_codecs_are_rejected_before_command_side_effect(self):
        with tempfile.TemporaryDirectory() as temp:
            marker = Path(temp) / "marker"
            argv = [sys.executable, "-c", "from pathlib import Path; Path('marker').touch(); print('ok')"]
            for encoding in ("rot_13", "base64_codec", "hex_codec", "idna"):
                with self.subTest(encoding=encoding):
                    with self.assertRaisesRegex(AgfError, "bytes-to-text"):
                        run_command(argv, cwd=temp, encoding=encoding, output_dir=Path(temp) / encoding)
                    self.assertFalse(marker.exists())
                    self.assertFalse((Path(temp) / encoding).exists())

    def test_check_rejects_nontext_codec_before_any_check_runs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config = root / "quality.json"
            config.write_text(json.dumps({"version": 1, "checks": [
                {"name": "first", "argv": ["{python}", "-c", "from pathlib import Path; Path('marker').touch()"]},
                {"name": "bad-codec", "argv": ["{python}", "--version"], "encoding": "rot_13"}
            ]}))
            with self.assertRaisesRegex(AgfError, "bytes-to-text"):
                check_project(root, config)
            self.assertFalse((root / "marker").exists())

    def test_truncation_inside_utf8_character_is_not_a_decoding_error(self):
        result = run_command([sys.executable, "-c", "import sys; sys.stdout.buffer.write('中中中'.encode())"], max_chars=1)
        self.assertEqual(result["stdout"], "中")
        self.assertTrue(result["stdout_truncated"])
        self.assertFalse(result["stdout_decode_errors"])

    def test_a_failed_command_also_keeps_the_end_of_its_cut_output(self):
        # 2026-12-12: CI showed only the start of the test output, so the failing test at its end was not in the log.
        for size in (300, 5000):  # the part read at once is 4 * max_chars + 4 bytes: cut inside it, and far past it
            with self.subTest(size=size):
                script = f"import sys; sys.stderr.write('start' + '.' * {size} + 'FAILED last_test'); sys.exit(1)"
                result = run_command([sys.executable, "-c", script], max_chars=100)
                self.assertTrue(result["stderr"].startswith("start"))
                self.assertTrue(result["stderr_tail"].endswith("FAILED last_test"))
                self.assertLessEqual(len(result["stderr_tail"]), 100)
                self.assertNotIn("stdout_tail", result, "nothing was cut there")

    def test_the_end_does_not_repeat_what_the_start_already_shows(self):
        result = run_command([sys.executable, "-c", "import sys; sys.stdout.write('a' * 100 + 'b' * 5); sys.exit(1)"], max_chars=100)
        self.assertEqual((result["stdout"], result["stdout_tail"]), ("a" * 100, "b" * 5))

    def test_a_passing_command_has_no_end_part(self):
        result = run_command([sys.executable, "-c", "print('x' * 1000)"], max_chars=100)
        self.assertTrue(result["stdout_truncated"])
        self.assertNotIn("stdout_tail", result)

    def test_a_command_stopped_at_its_time_limit_shows_the_end_of_what_it_printed(self):
        script = "import sys, time; sys.stdout.write('.' * 5000 + 'test_slow ... '); sys.stdout.flush(); time.sleep(30)"
        result = run_command([sys.executable, "-c", script], timeout=3, max_chars=100)
        self.assertTrue(result["timed_out"])
        self.assertTrue(result["stdout_tail"].endswith("test_slow ... "))

    def test_the_end_part_is_decoded_from_a_whole_character(self):
        for encoding in ("utf-8", "utf-16", "utf-16-le", "utf-32"):
            with self.subTest(encoding=encoding):
                script = f"import sys; sys.stdout.buffer.write(('頭' + '中文x' * 2000 + '結尾').encode({encoding!r})); sys.exit(1)"
                result = run_command([sys.executable, "-c", script], max_chars=100, encoding=encoding)
                self.assertTrue(result["stdout_tail"].endswith("中文x結尾"), result["stdout_tail"][-20:])
                self.assertNotIn("\ufffd", result["stdout_tail"])
                self.assertFalse(result["stdout_decode_errors"])

    def test_the_check_report_names_the_test_that_failed_last(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "noisy.py").write_text("import sys\nsys.stderr.write('ok\\n' * 20000 + 'FAIL: test_planted')\nsys.exit(1)\n", encoding="utf-8")
            config = root / "quality.json"
            config.write_text(json.dumps({"version": 1, "checks": [{"name": "tests", "argv": ["{python}", "noisy.py"]}]}), encoding="utf-8")
            report = root / "report.json"
            result = check_project(root, config, report=report)
            self.assertEqual(result["status"], "FAIL")
            self.assertIn("FAIL: test_planted", json.loads(report.read_text(encoding="utf-8"))["checks"][0]["stderr_tail"])

    def test_failure_is_not_pass(self):
        result = run_command([sys.executable, "-c", "raise SystemExit(7)"])
        self.assertEqual(result["exit_code"], 7)
        self.assertEqual(result["status"], "FAIL")

    def test_optional_evidence_preserves_complete_raw_bytes_and_failed_result(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "run"
            result = run_command([sys.executable, "-c",
                                  "import sys; sys.stdout.buffer.write(b'x'*10000+b'\\xff'); sys.stderr.buffer.write(b'failure\\x00\\x80'); sys.exit(7)"],
                                 cwd=temp, max_chars=30, output_dir=output)
            self.assertEqual((output / "stdout.bin").read_bytes(), b"x" * 10000 + b"\xff")
            self.assertEqual((output / "stderr.bin").read_bytes(), b"failure\x00\x80")
            self.assertEqual(result["stdout_bytes"], 10001)
            self.assertTrue(result["stdout_truncated"])
            self.assertTrue(result["stderr_decode_errors"])
            self.assertEqual(result["exit_code"], 7)
            self.assertEqual(result["status"], "FAIL")
            self.assertEqual(json.loads((output / "result.json").read_text(encoding="utf-8")), result)

    def test_default_run_creates_no_evidence_files(self):
        with tempfile.TemporaryDirectory() as temp:
            result = run_command([sys.executable, "-c", "print('ok')"], cwd=temp)
            self.assertNotIn("evidence", result)
            self.assertEqual(list(Path(temp).iterdir()), [])

    @unittest.skipUnless(os.name == "posix", "POSIX permission bits only")
    def test_evidence_directory_is_private(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "run"
            run_command([sys.executable, "-c", "print('ok')"], cwd=temp, output_dir=output)
            self.assertEqual(output.stat().st_mode & 0o077, 0)

    def test_relative_evidence_path_uses_invoking_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            caller = Path(temp).resolve() / "caller"  # macOS: the temporary folder is reached through a symlink
            child = Path(temp).resolve() / "child"
            caller.mkdir()
            child.mkdir()
            with chdir(caller):
                result = run_command([sys.executable, "-c", "print('ok')"], cwd=child, output_dir="run")
            self.assertEqual(Path(result["evidence"]["directory"]), caller / "run")
            self.assertTrue((caller / "run" / "result.json").is_file())
            self.assertFalse((child / "run").exists())

    def test_existing_evidence_destination_rejected_before_command(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "folder"
            folder.mkdir()
            file = root / "file"
            file.write_bytes(b"keep")
            for destination in (folder, file):
                with self.subTest(destination=destination):
                    with self.assertRaises(AgfError):
                        run_command([sys.executable, "-c", "from pathlib import Path; Path('marker').touch()"],
                                    cwd=temp, output_dir=destination)
                    self.assertFalse((root / "marker").exists())
            self.assertEqual(list(folder.iterdir()), [])
            self.assertEqual(file.read_bytes(), b"keep")

    def test_evidence_path_prepare_failure_does_not_start_command(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            blocked = root / "file"
            blocked.write_text("keep")
            with self.assertRaises(AgfError):
                run_command([sys.executable, "-c", "from pathlib import Path; Path('marker').touch()"],
                            cwd=temp, output_dir=blocked / "run")
            self.assertFalse((root / "marker").exists())
            self.assertEqual(blocked.read_text(), "keep")

    def test_all_evidence_files_are_opened_before_command_starts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original_open = Path.open
            def fail_metadata(path, *args, **kwargs):
                if path.name == "result.json":
                    raise OSError("cannot open metadata")
                return original_open(path, *args, **kwargs)
            with mock.patch.object(Path, "open", fail_metadata):
                with self.assertRaises(AgfError):
                    run_command([sys.executable, "-c", "from pathlib import Path; Path('marker').touch()"],
                                cwd=temp, output_dir=root / "run")
            self.assertFalse((root / "marker").exists())

    def test_metadata_save_failure_preserves_actual_command_result(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "run"
            with mock.patch("agf.execution.json_text", side_effect=OSError("disk full")):
                result = run_command([sys.executable, "-c", "from pathlib import Path; Path('marker').write_text('once'); print('done')"],
                                     cwd=temp, output_dir=output)
            self.assertEqual(result["exit_code"], 0)
            self.assertEqual(result["status"], "PASS")
            self.assertFalse(result["evidence"]["metadata_saved"])
            self.assertIn("Command already ran", result["evidence"]["error"])
            self.assertEqual((Path(temp) / "marker").read_text(), "once")
            self.assertIn(b"done", (output / "stdout.bin").read_bytes())

    def test_timeout_evidence_is_retained(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "run"
            result = run_command([sys.executable, "-c", "import sys,time; sys.stdout.buffer.write(b'started'); sys.stdout.buffer.flush(); time.sleep(10)"],
                                 cwd=temp, timeout=1, output_dir=output)
            self.assertTrue(result["timed_out"])
            self.assertEqual(result["exit_code"], 124)
            self.assertEqual((output / "stdout.bin").read_bytes(), b"started")
            self.assertTrue(json.loads((output / "result.json").read_text())["timed_out"])

    def test_timeout(self):
        result = run_command([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.15)
        self.assertTrue(result["timed_out"])
        self.assertEqual(result["exit_code"], 124)

    def test_batch_shims_require_adapter(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "unsafe.cmd"
            path.write_text("@echo off\n", encoding="utf-8")
            with self.assertRaises(AgfError):
                run_command([str(path)])

    def test_empty_gate_and_escape_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config = root / "quality.json"
            config.write_text(json.dumps({"version": 1, "checks": []}))
            with self.assertRaises(AgfError):
                check_project(root, config)
            config.write_text(json.dumps({"version": 1, "checks": [{"name": "outside", "cwd": "..", "argv": ["{python}", "--version"]}]}))
            with self.assertRaises(AgfError):
                check_project(root, config)

    def test_profile_selection_and_failed_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "quality.json"
            path.write_text(json.dumps({"version": 1, "checks": [
                {"name": "fast", "argv": ["{python}", "-c", "print('ok')"], "profiles": ["quick", "full"]},
                {"name": "regression", "argv": ["{python}", "-c", "raise SystemExit(3)"], "profiles": ["full"]}]}))
            self.assertEqual(check_project(temp, path, "quick")["status"], "PASS")
            self.assertEqual(check_project(temp, path, "full")["status"], "FAIL")

    def test_the_periodic_profile_runs_only_the_checks_that_list_it(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "quality.json"
            path.write_text(json.dumps({"version": 1, "checks": [
                {"name": "unit", "argv": ["{python}", "-c", "print('unit')"]},
                {"name": "demo", "argv": ["{python}", "-c", "print('demo')"], "profiles": ["periodic"]}]}))
            self.assertEqual([item["name"] for item in check_project(temp, path, "periodic")["checks"]], ["demo"])
            self.assertEqual([item["name"] for item in check_project(temp, path, "full")["checks"]], ["unit"])
            path.write_text(json.dumps({"version": 1, "checks": [{"name": "unit", "argv": ["{python}", "-c", "print(1)"]}]}))
            with self.assertRaises(AgfError):
                check_project(temp, path, "periodic")

    def test_the_shipped_quality_template_is_valid_for_every_profile(self):
        template = Path(__file__).resolve().parents[1] / "templates" / "quality.example.json"
        data = json.loads(template.read_text(encoding="utf-8"))
        self.assertTrue(any("periodic" in check.get("profiles", []) for check in data["checks"]))
        with tempfile.TemporaryDirectory() as temp:
            for profile in ("quick", "full", "periodic"):
                self.assertTrue(validate_checks(temp, template, profile), profile)

    def test_all_selected_checks_are_validated_before_any_check_runs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config = root / "quality.json"
            first = {"name": "first", "argv": ["{python}", "-c", "from pathlib import Path; Path('marker').touch()"]}
            for second in ({"name": "empty-argument", "argv": ["{python}", ""]},
                           {"name": "missing-cwd", "argv": ["{python}", "--version"], "cwd": "missing"},
                           {"name": "bad-budget", "argv": ["{python}", "--version"], "max_output_bytes": 0}):
                with self.subTest(second=second):
                    config.write_text(json.dumps({"version": 1, "checks": [first, second]}))
                    with self.assertRaises(AgfError):
                        check_project(root, config)
                    self.assertFalse((root / "marker").exists())


def _repo(root):
    def git(*args):
        subprocess.run(["git", "-C", str(root), "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", *args],
                       check=True, capture_output=True)
    git("init", "-q")
    (root / "src.c").write_text("int x;\n", encoding="utf-8")
    git("add", "src.c")
    git("commit", "-q", "-m", "first")


class CheckStatusTests(unittest.TestCase):
    """agf check tells a check that could not run from one that failed, and notices sources changing under it
    (micro-os BLOCKED/NOT_RUN and receipts; shm_ipc F018, F019; studies/research-2026-11/Z6-project-lessons.md P2)."""

    def write(self, root, checks):
        path = Path(root) / "quality.json"
        path.write_text(json.dumps({"version": 1, "checks": checks}), encoding="utf-8")
        return path

    def test_a_missing_program_blocks_its_check_and_the_others_still_run(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.write(temp, [{"name": "lint", "argv": ["agf-no-such-tool-xyz", "--version"]},
                                     {"name": "unit", "argv": ["{python}", "-c", "print('ok')"]}])
            result = check_project(temp, path)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["_exit_code"], 3)
        self.assertEqual([item["status"] for item in result["checks"]], ["BLOCKED", "PASS"])
        self.assertIn("agf-no-such-tool-xyz", result["checks"][0]["reason"])
        self.assertIsNone(result["checks"][0]["exit_code"])

    def test_a_real_failure_outranks_a_blocked_check(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.write(temp, [{"name": "lint", "argv": ["agf-no-such-tool-xyz"]},
                                     {"name": "unit", "argv": ["{python}", "-c", "raise SystemExit(4)"]}])
            result = check_project(temp, path)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["_exit_code"], 1)

    def test_sources_that_change_during_the_checks_make_the_result_stale(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _repo(root)
            path = self.write(temp, [{"name": "edits", "argv": ["{python}", "-c", "open('src.c','a').write('int y;')"]}])
            result = check_project(temp, path)
        self.assertEqual(result["status"], "STALE")
        self.assertEqual(result["_exit_code"], 1)
        self.assertTrue(result["sources"]["changed"])
        self.assertNotEqual(result["sources"]["before"], result["sources"]["after"])

    def test_unchanged_sources_are_recorded_with_a_pass(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _repo(root)
            path = self.write(temp, [{"name": "unit", "argv": ["{python}", "-c", "open('out.log','w').write('x')"],
                                      "proves": "the unit tests pass; says nothing about hardware"}])
            result = check_project(temp, path)
        self.assertEqual(result["status"], "PASS")
        self.assertFalse(result["sources"]["changed"])
        self.assertEqual(result["sources"]["before"]["head"], result["sources"]["after"]["head"])
        self.assertEqual(result["checks"][0]["proves"], "the unit tests pass; says nothing about hardware")

    def test_outside_git_the_fingerprint_is_marked_unavailable(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.write(temp, [{"name": "unit", "argv": ["{python}", "-c", "print(1)"]}])
            result = check_project(temp, path)
        self.assertEqual(result["status"], "PASS")
        self.assertFalse(result["sources"]["available"])

    def test_proves_must_be_text(self):
        with tempfile.TemporaryDirectory() as temp:
            for proves in ("", 3, ["x"]):
                with self.subTest(proves=proves):
                    path = self.write(temp, [{"name": "unit", "argv": ["{python}", "-c", "print(1)"], "proves": proves}])
                    with self.assertRaises(AgfError):
                        check_project(temp, path)

    def test_the_report_is_written_after_the_checks(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.write(temp, [{"name": "unit", "argv": ["{python}", "-c", "print(1)"]}])
            report = Path(temp) / "reports" / "latest-quick.json"
            result = check_project(temp, path, report=report)
            saved = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(saved["status"], "PASS")
        self.assertEqual(saved["checks"][0]["name"], "unit")
        self.assertNotIn("_exit_code", saved)
        self.assertEqual(result["report"], str(report.resolve()))

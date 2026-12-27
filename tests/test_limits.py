import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

from agf import cli, limits
from agf.common import AgfError

ROOM = {"total_mb": 8000, "available_mb": 6000, "cache_mb": 1000}
MEMINFO = "MemTotal:       8819728 kB\nMemFree:        5242880 kB\nMemAvailable:   7864320 kB\nSwapTotal:      3145728 kB\nSwapFree:       3145728 kB\n"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class ReadingTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in ("PROC", "CGROUP", "POWER"):
            patch = mock.patch.object(limits, name, self.root / name.lower())
            patch.start()
            self.addCleanup(patch.stop)

    @unittest.skipIf(os.name == "nt" or sys.platform == "darwin", "reads the files of Linux")
    def test_the_battery_is_read(self):
        def supply(name, **values):
            (limits.POWER / name).mkdir(parents=True, exist_ok=True)
            for key, value in values.items():
                (limits.POWER / name / key).write_text(f"{value}\n")
        self.assertIsNone(limits.power())  # a desktop computer
        supply("mouse", type="Battery", scope="Device", capacity=5, status="Discharging")
        supply("AC1", type="Mains", online=0)
        self.assertIsNone(limits.power())
        supply("BAT1", type="Battery", capacity=19, status="Discharging")
        self.assertEqual(limits.power(), {"plugged_in": False, "battery_percent": 19})
        supply("AC1", online=1)
        supply("BAT1", status="Charging")
        self.assertEqual(limits.power(), {"plugged_in": True, "battery_percent": 19})

    def test_sizes(self):
        self.assertEqual([limits.size_mb(text) for text in ("1500m", "4g", "1.5G", "512 MB", "2GiB")], [1500, 4096, 1536, 512, 2048])
        for text in ("4", "", "-1g", "4t", "g"):
            with self.assertRaises(Exception):
                limits.size_mb(text)

    @unittest.skipIf(os.name == "nt", "Windows has no /proc")
    def test_the_memory_of_the_system(self):
        self.assertIsNone(limits.memory())  # not readable is not the same as enough
        write(self.root / "proc/meminfo", MEMINFO)
        self.assertEqual(limits.memory(), {"total_mb": 8613, "available_mb": 7680, "cache_mb": 2560, "swap_total_mb": 3072, "swap_free_mb": 3072})

    @unittest.skipIf(os.name == "nt", "Windows has no control groups")
    def test_a_container_with_less_memory_than_the_system_counts(self):
        write(self.root / "proc/meminfo", MEMINFO)
        write(self.root / "proc/self/cgroup", "0::/work/inner\n")
        write(self.root / "cgroup/work/inner/memory.max", "max\n")
        write(self.root / "cgroup/work/memory.max", str(1000 * limits.MB))
        write(self.root / "cgroup/work/memory.current", str(700 * limits.MB))
        write(self.root / "cgroup/work/memory.stat", f"anon 5\ninactive_file {100 * limits.MB}\n")
        room = limits.memory()
        self.assertEqual((room["total_mb"], room["available_mb"]), (1000, 400))
        self.assertIn("container", room["limited_by"])

    def test_the_share_of_time_in_which_everything_waited(self):
        self.assertEqual(limits.stalled(), 0.0)
        write(self.root / "proc/pressure/memory", "some avg10=80.00 avg60=1.00 avg300=0.00 total=1\nfull avg10=41.50 avg60=1.00 avg300=0.00 total=1\n")
        self.assertEqual(limits.stalled(), 41.5)

    def test_a_forgotten_browser_a_safety_net_and_nothing_private(self):
        write(self.root / "proc/uptime", "100000.0 1.0")
        for number, name, resident, start in ((10, "chrome-headless", 90000, 100), (11, "chrome-headless", 90000, 9_999_000), (12, "compiler", 1_500_000, 100), (13, "earlyoom", 2000, 100)):
            write(self.root / f"proc/{number}/status", f"Name:\t{name}\nVmRSS:\t{resident} kB\n")
            write(self.root / f"proc/{number}/stat", f"{number} (a) b) " + " ".join(["S", *["0"] * 18, str(start)]))
            write(self.root / f"proc/{number}/cmdline", "--password=secret")
        with mock.patch("os.sysconf", return_value=100, create=True):
            found, net = limits.programs()
        self.assertTrue(net)
        self.assertEqual([item["pid"] for item in found], [12, 10])
        self.assertNotIn("secret", json.dumps(found))

    def test_when_memory_ran_out_before(self):
        lines = ("2026-12-24T01:17:09+08:00 host kernel: chrome-headless: page allocation failure: order:4, mode:0x40\n"
                 "2026-12-24T01:18:00+08:00 host kernel: cicc invoked oom-killer: gfp_mask=0x1\n"
                 "2026-12-24T01:18:01+08:00 host kernel: Out of memory: Killed process 77 (cicc) total-vm:1kB\n")
        with mock.patch.object(limits, "_ask", side_effect=[lines, ""]):
            self.assertEqual(limits.ran_out(), ["2026-12-24T01:17 chrome-headless", "2026-12-24T01:18 cicc"])

    def test_windows_gives_the_memory_that_linux_grows_into(self):
        self.assertEqual(limits.largest_job(ROOM, 1200, None), 4800)
        self.assertEqual(limits.largest_job(ROOM, 1200, {"total_mb": 16000, "free_mb": 2500}), 2476)
        self.assertEqual(limits.largest_job(ROOM, 1200, {"total_mb": 16000, "free_mb": 10}), 0)
        self.assertEqual(limits.advice(ROOM, 16, {"total_mb": 16000, "free_mb": 2500})["compile_jobs"], 1)
        self.assertEqual(limits.advice(ROOM, 16)["compile_jobs"], 3)

    def test_giving_back_stops_before_a_running_command_misses_the_memory(self):
        for cache, available, pieces in ((2048, 7000, 8), (6000, 3000, 6), (900, 7000, 0)):  # little cache is left; little room is left; nothing to do
            borrowed = []
            def look():
                return {"total_mb": 8000, "available_mb": available - 128 * len(borrowed), "cache_mb": cache - 128 * len(borrowed)}
            with mock.patch.object(limits, "memory", side_effect=look), mock.patch.object(limits, "MB", 1), \
                    mock.patch.object(limits, "stalled", side_effect=lambda: borrowed.append(1) or 0.0):  # asked once before each piece
                self.assertEqual(limits.give_back(1100), 128 * pieces, (cache, available))
        with mock.patch.object(limits, "memory", return_value={**ROOM, "limited_by": "a container"}):
            self.assertEqual(limits.give_back(1000), 0)

    def test_the_report_names_what_can_go_wrong(self):
        values = {"memory": ROOM, "stalled": 0.0, "folders": ([{"folder": "/tmp", "used_mb": 2000, "may_grow_to_mb": 4000}], [{"folder": "/", "free_gb": 3.0, "used_percent": 97}]),
                  "programs": ([{"pid": 7, "name": "chrome-headless", "mb": 90, "hours": 9.0}], False), "graphics": [], "containers": [{"name": "db", "memory_limit_mb": None}],
                  "windows_host": {"total_mb": 16000, "free_mb": 900}, "ran_out": ["2026-12-24T01:17 cicc"]}
        with contextlib.ExitStack() as stack:
            for name, value in values.items():
                stack.enter_context(mock.patch.object(limits, name, return_value=value))
            result = limits.report(None)
        text = "\n".join(item["message"] for item in result["findings"])
        for words in ("do not start heavy work now", "/tmp lives in memory and holds 2000 MB", "process 7", "container db has no memory limit", "/ has 3.0 GB left",
                      "Windows has only 900 MB free", "Memory ran out before: 2026-12-24T01:17 cicc"):
            self.assertIn(words, text)
        self.assertEqual(result["status"], "WARNING")

    def test_unknown_memory_is_said_and_nothing_is_started(self):
        with mock.patch.object(limits, "memory", return_value=None):
            with self.assertRaisesRegex(AgfError, "not started"):
                limits.run([sys.executable, "-c", "pass"], need_mb=1)


class RunTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name, value in (("STATE", self.root / "state"),):
            patch = mock.patch.object(limits, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        for name, value in (("windows_host", None), ("_running", set()), ("stalled", 0.0), ("memory", dict(ROOM)), ("power", None), ("programs", ([], False))):
            patch = mock.patch.object(limits, name, return_value=value)
            setattr(self, name, patch.start())
            self.addCleanup(patch.stop)

    def test_it_names_what_already_holds_the_memory(self):
        # 2026-12-24: a job was stopped twice before anybody saw that a gateway beside it held 1000 MB.
        self.programs.return_value = ([{"pid": 7, "name": "litellm", "mb": 1013, "hours": 0.1}], False)
        done = self.python("pass", need_mb=10**6)
        self.assertEqual((done["status"], done["other_large_programs"][0]["name"]), ("NOT_STARTED", "litellm"))
        self.assertIn("Already running: litellm (1013 MB)", done["summary"])

    def test_an_almost_empty_battery_stops_it_from_starting(self):
        self.power.return_value = {"plugged_in": False, "battery_percent": 20}
        done = self.python("open('started', 'w')")
        self.assertEqual((done["status"], done["_exit_code"], done["battery_percent"]), ("NOT_STARTED", 1, 20))
        self.assertIn("not plugged in", done["summary"])
        self.assertEqual(self.python("pass", battery=15)["status"], "PASS")
        self.power.return_value = {"plugged_in": True, "battery_percent": 20}
        self.assertEqual(self.python("pass")["status"], "PASS")

    def test_it_stops_when_the_battery_runs_down(self):
        self.power.side_effect = [{"plugged_in": False, "battery_percent": 60}] + [{"plugged_in": False, "battery_percent": 9}] * 50
        clock = iter(range(0, 100000, 4))  # every look at the clock is four seconds later
        with mock.patch.object(limits.time, "monotonic", side_effect=lambda: next(clock)):
            done = self.python("import time; time.sleep(30)")
        self.assertEqual(done["status"], "STOPPED")
        self.assertIn("9 percent", done["summary"])

    def python(self, code: str, **options):
        return limits.run([sys.executable, "-c", code], need_mb=options.pop("need_mb", 100), log=str(self.root / "log"), **options)

    def test_a_command_with_room_runs_and_its_result_counts(self):
        good, bad = self.python("print('hello')"), self.python("raise SystemExit(7)")
        self.assertEqual((good["status"], good["_exit_code"], good["lowest_available_mb"]), ("PASS", 0, 6000))
        self.assertEqual((bad["status"], bad["_exit_code"], bad["command_exit_code"]), ("FAIL", 1, 7))
        self.assertIn("hello", (self.root / "log").read_text(encoding="utf-8"))

    def test_without_room_nothing_is_started(self):
        marker = self.root / "started"
        result = self.python(f"open({str(marker)!r}, 'w')", need_mb=5000)  # 6000 available, 1200 stay free
        self.assertEqual((result["status"], result["_exit_code"]), ("NOT_STARTED", 1))
        self.windows_host.return_value = {"total_mb": 16000, "free_mb": 1200}
        with mock.patch.object(limits.time, "sleep") as pause:
            self.assertIn("Windows has 1200 MB free after 30 seconds of waiting", self.python(f"open({str(marker)!r}, 'w')", need_mb=4000)["summary"])
            self.assertEqual(pause.call_count, 10)
            pause.reset_mock()
            self.assertNotIn("waiting", self.python(f"open({str(marker)!r}, 'w')", need_mb=5000)["summary"])  # Linux itself is too small: waiting would not help
            pause.assert_not_called()
        self.assertFalse(marker.exists())

    def test_the_whole_group_is_ended_when_memory_gets_short(self):
        alive = self.root / "alive"
        child = f"import time\nwhile True:\n open({str(alive)!r}, 'a').write('x'); time.sleep(0.05)"
        self.memory.side_effect = lambda: {**ROOM, "available_mb": 300 if alive.exists() else 6000}
        result = self.python(f"import subprocess, sys, time\nsubprocess.Popen([sys.executable, '-c', {child!r}])\ntime.sleep(60)")
        self.assertEqual((result["status"], result["_exit_code"], result["lowest_available_mb"]), ("STOPPED", 1, 300))
        self.assertLess(result["seconds"], 30)
        time.sleep(0.3)
        size = alive.stat().st_size
        time.sleep(0.5)
        self.assertEqual(alive.stat().st_size, size)  # the child of the command writes no more

    def test_a_system_that_only_waits_for_memory_ends_the_command_too(self):
        self.stalled.return_value = 60.0
        self.memory.side_effect = lambda: {**ROOM, "available_mb": 6000 if self.memory.call_count == 1 else 2000}
        self.assertIn("waited for memory 60 percent", self.python("import time; time.sleep(60)")["summary"])

    def test_a_command_at_its_own_limit_goes_on_while_the_computer_has_plenty(self):
        self.stalled.return_value = 60.0  # what a container at its --memory looks like from outside
        result = self.python("import time; time.sleep(0.6)")
        self.assertEqual((result["status"], result["command_exit_code"]), ("PASS", 0))
        self.assertIn("a limit of its own", result["findings"][0]["message"])

    def test_the_time_limit(self):
        self.assertIn("longer than 0.5 seconds", self.python("import time; time.sleep(60)", timeout=0.5)["summary"])

    def test_programs_that_are_left_are_ended_and_named(self):
        alive = self.root / "alive"
        child = f"import time\nwhile True:\n open({str(alive)!r}, 'a').write('x'); time.sleep(0.05)"
        result = self.python(f"import os, subprocess, sys, time\nsubprocess.Popen([sys.executable, '-c', {child!r}])\nwhile not os.path.exists({str(alive)!r}): time.sleep(0.05)")
        self.assertEqual(result["status"], "PASS")
        self.assertIn("left programs running", result["findings"][0]["message"])
        size = alive.stat().st_size
        time.sleep(0.5)
        self.assertEqual(alive.stat().st_size, size)

    def test_windows_that_runs_out_ends_the_command_after_the_cache_was_given_back(self):
        started = self.root / "started"
        with mock.patch.object(limits, "WINDOWS_EVERY", 0.1), mock.patch.object(limits, "give_back", return_value=0) as give:
            self.windows_host.side_effect = lambda: {"total_mb": 16000, "free_mb": 5000 if not started.exists() else 400 if give.called else 1500}
            result = self.python(f"import time; open({str(started)!r}, 'w').close(); time.sleep(60)")
        self.assertEqual((result["status"], result["lowest_windows_mb"]), ("STOPPED", 400))
        self.assertIn("Windows had only 400 MB left", result["summary"])
        self.assertTrue(give.called)

    def test_a_container_of_a_stopped_script_is_named(self):  # 2026-12-24: the script was ended, its container went on compiling
        self._running.side_effect = [{"db"}, {"db", "build"}]
        self.assertIn("still runs: build. If it is yours: docker stop build", self.python("import time; time.sleep(60)", timeout=0.3)["summary"])

    def test_a_full_windows_gets_the_cache_back_before_the_command_starts(self):
        self.windows_host.side_effect = [{"total_mb": 16000, "free_mb": 900}, {"total_mb": 16000, "free_mb": 4000}]
        with mock.patch.object(limits, "give_back", return_value=3000) as give, mock.patch.object(limits.time, "sleep"):
            self.assertEqual(self.python("pass", need_mb=2500)["status"], "PASS")
        give.assert_called_once()

    def test_the_memory_of_a_job_that_just_ended_is_waited_for(self):  # 2026-12-24: 1747 MB free, a minute later 3647; the job was refused and nobody saw it
        self.windows_host.side_effect = [{"total_mb": 16000, "free_mb": free} for free in (1800, 2100, 5200)]
        with mock.patch.object(limits, "give_back", return_value=100) as give, mock.patch.object(limits.time, "sleep"):
            result = self.python("pass", need_mb=4000)
        self.assertEqual((result["status"], result["waited_seconds"]), ("PASS", 6))
        give.assert_called_once()

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "needs bash; on Windows it may be the one of WSL, which does not know C:\\")
    def test_a_script_that_can_hide_a_failed_step_is_named(self):  # 2026-12-24: three times in two days a failed step was followed by one that worked
        script = self.root / "steps.sh"
        for text, warned in (("cd /\nfalse\ntrue\n", True), ("# two renders\nset -o pipefail\nfalse\necho done\n", True), ("set -euo pipefail\ntrue\ntrue\n", False),
                             ("#!/bin/bash -e\ntrue\ntrue\n", False), ("# one step\ncd /\ntrue\n", False)):
            with self.subTest(text=text):
                script.write_text(text, encoding="utf-8")
                result = limits.run(["bash", str(script)], need_mb=100, log=str(self.root / "log"))
                self.assertEqual((result["status"], "steps.sh has several steps" in str(result.get("findings"))), ("PASS", warned))
        script.write_text("true\nfalse\n", encoding="utf-8")
        self.assertNotIn("findings", limits.run(["bash", str(script)], need_mb=100, log=str(self.root / "log")))  # it fails anyway

    def test_one_heavy_command_at_a_time(self):
        handle, _ = limits._hold("compiler")
        result = self.python("pass")
        self.assertEqual(result["status"], "NOT_STARTED")
        self.assertIn("compiler", result["summary"])
        handle.close()
        self.assertEqual(self.python("pass")["status"], "PASS")

    @unittest.skipIf(os.name == "nt" or os.geteuid() == 0, "needs a folder that cannot be written")
    def test_a_sandbox_that_writes_nothing_there_still_runs_it(self):
        """Codex could not start any heavy command through agf (trial of 2026-12-27)."""
        for made in (False, True):  # no lock file yet, and one that an earlier command left
            with self.subTest(made=made):
                if made:
                    limits._hold("earlier")[0].close()
                limits.STATE.mkdir(parents=True, exist_ok=True)
                limits.STATE.chmod(0o500)
                if made:
                    (limits.STATE / "heavy.lock").chmod(0o400)
                try:
                    self.assertEqual(self.python("pass")["status"], "PASS")
                    if made:
                        with (limits.STATE / "heavy.lock").open(encoding="utf-8") as other:
                            import fcntl
                            fcntl.flock(other, fcntl.LOCK_EX)
                            self.assertEqual(self.python("pass")["status"], "NOT_STARTED")
                finally:
                    limits.STATE.chmod(0o700)

    def test_a_container_needs_a_limit_of_its_own(self):
        for words in (["docker", "run", "--rm", "image"], ["podman", "container", "run", "image"], ["docker.exe", "create", "image"]):
            self.assertIn("--memory", limits._needs_limit(words) or "")
        for words in (["docker", "run", "--memory", "2g", "image"], ["docker", "run", "--memory=2g", "image"], ["docker", "run", "-m", "2g", "image"], ["docker", "build", "."], ["docker", "ps"], ["docker", "logs", "run"], ["cmake", "run"]):
            self.assertIsNone(limits._needs_limit(words))

    def test_the_command_line(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["limits", "--root", "."]), 0)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = cli.main(["limits", "run", "--need", "100m", "--log", str(self.root / "log"), "--", sys.executable, "-c", "print('--json')", "--json"])
        self.assertEqual((code, json.loads(output.getvalue())["command"]), (0, "limits run"))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["limits", "run", "--need", "100m"]), 2)


if __name__ == "__main__":
    unittest.main()

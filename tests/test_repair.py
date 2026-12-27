import datetime
import hashlib
import http.client
import io
import json
import lzma
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

from agf import alerts, outside, repair
from agf.common import AgfError
from tests.test_outside import tar

OLD = "https://github.com/o/r/releases/download/v1.0.0/x-1.0.0.tar.gz"


class RepairTests(unittest.TestCase):
    """The user, 2026-12-26: AGF updates, goes back or stops by itself; a repair is taken at once when the scan finds nothing."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.top = Path(temp.name)
        self.shown, self.tried = {}, mock.Mock(return_value=(True, None))
        for change in (mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(self.top / "data"), "GITHUB_ACTIONS": ""}), mock.patch.object(outside, "TABLE", self.top / "tools.json"),
                       mock.patch.object(alerts, "STATE", self.top / "state/alerts.json"), mock.patch("sys.stderr", io.StringIO()),
                       mock.patch.object(outside.urllib.request, "urlopen", self.answer), mock.patch.object(repair, "_tried", self.tried)):
            change.start()
            self.addCleanup(change.stop)
        self.files = {number: tar(**{"bin/x": number.encode()}) for number in ("1.0.0", "1.0.1", "0.9.0")}
        part = {"files": [{"url": OLD, "sha256": hashlib.sha256(self.files["1.0.0"]).hexdigest(), "take": ["bin/x"]}], "program": "bin/x"}
        outside.TABLE.write_text(json.dumps({"tools": {"x": {"listed": "Tool X", "version": "1.0.0", "home": "https://github.com/o/r", "any": part}}}), encoding="utf-8")

    def answer(self, request, timeout=0):
        address = request.full_url
        number = next(number for number in self.files if number in address)
        if "api.github.com" in address:
            digest = self.shown.get(number, hashlib.sha256(self.files[number]).hexdigest())
            return io.BytesIO(json.dumps({"assets": [{"name": f"x-{number}.tar.gz", "digest": digest and f"sha256:{digest}"}]}).encode())
        return io.BytesIO(self.files[number])

    def finding(self, **more):
        today = datetime.date.today().isoformat()
        return {"kind": "weakness", "tool": "Tool X", "version": "1.0.0", "level": "HIGH", "message": "HIGH: a hole", "do": "Update.", "notices": [{"id": "A"}],
                "update_to": "v1.0.1", "update_released": today, "go_back_to": "v0.9.0", "go_back_released": "2026-01-01", **more}

    def keep(self, *findings):
        alerts._keep({"findings": list(findings), "failed": []})

    def runs(self):
        return Path(outside.program("x")).read_bytes()

    def test_a_serious_hole_moves_to_the_repaired_version_the_same_day(self):
        self.assertEqual(self.runs(), b"1.0.0")
        row = repair.repair([self.finding()])[0]
        self.assertEqual((row["did"], row["from"], row["to"]), ("changed", "1.0.0", "1.0.1"))
        self.assertEqual((self.runs(), outside.version("x")), (b"1.0.1", "1.0.1"))
        self.assertTrue((outside.shelf() / "x-1.0.0/bin/x").is_file())
        (outside.shelf() / outside.MOVED).unlink()  # what "undo" says
        self.assertEqual(self.runs(), b"1.0.0")

    def test_an_archive_that_cannot_be_opened_is_one_more_reason_and_no_crash(self):
        self.files["1.0.1"] = b"no archive"
        row = repair.repair([self.finding()])[0]
        self.assertEqual((row["did"], row["to"]), ("changed", "0.9.0"))
        self.assertIn("1.0.1: ", row["not_taken"][0])

    def test_whatever_a_damaged_archive_raises_or_an_answer_that_breaks_off_stops_nothing(self):
        for error in (lzma.LZMAError("Corrupt"), UnicodeDecodeError("utf-8", b"x", 0, 1, "no"), ValueError("no")):
            with self.subTest(error=type(error).__name__), mock.patch.object(outside, "_unpack", side_effect=error):
                self.assertEqual(repair.repair([self.finding()])[0]["did"], "stopped")
        with mock.patch.object(outside.urllib.request, "urlopen", return_value=mock.MagicMock(__enter__=lambda _: mock.Mock(read=mock.Mock(side_effect=http.client.IncompleteRead(b""))))):
            self.assertEqual(repair.repair([self.finding()])[0]["did"], "stopped")

    def test_a_version_with_only_a_small_notice_left_is_better_than_none(self):
        row = repair.repair([self.finding(still_open="1.0.1 still has a notice of level low", still_serious=False)])[0]
        self.assertEqual((row["did"], row["to"], row["still_open"]), ("changed", "1.0.1", "1.0.1 still has a notice of level low"))
        row = repair.repair([self.finding(version="1.0.1", still_open="still high", still_serious=True, go_back_to=None)])[0]
        self.assertEqual(row["did"], "stopped")

    def test_when_a_source_did_not_answer_no_other_version_is_taken(self):
        row = repair.repair([self.finding(unanswered=["GitHub did not answer about Tool X: HTTPError 403"])])[0]
        self.assertEqual((row["did"], self.tried.call_count), ("stopped", 0))
        self.assertIn("did not answer", row["not_taken"][0])

    def test_what_was_found_is_kept_before_anything_is_repaired(self):
        found = {"findings": [self.finding()], "asked": [], "not_checked": [], "failed": [], "unclear": []}
        with mock.patch.object(alerts, "framework", return_value=found), mock.patch.object(repair, "repair", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            alerts.alerts()
        self.assertIsNotNone(repair.stopped("x"))

    def test_going_back_to_the_version_agf_names_itself_takes_the_checksum_agf_knows(self):
        repair.repair([self.finding()])
        shutil.rmtree(outside.shelf() / "x-1.0.0", ignore_errors=True)
        self.files["1.0.0"] = tar(**{"bin/x": b"another 1.0.0"})  # replaced by whoever holds the release, with its new checksum beside it
        with self.assertRaises(AgfError):
            outside.move("x", "1.0.0", lambda *_: None)
        self.assertEqual(self.runs(), b"1.0.1")

    def test_when_agf_names_another_version_itself_that_one_counts(self):
        repair.repair([self.finding()])
        table = outside.TABLE.read_text(encoding="utf-8")
        outside.TABLE.write_text(table.replace("1.0.0", "0.9.0").replace(hashlib.sha256(self.files["1.0.0"]).hexdigest(), hashlib.sha256(self.files["0.9.0"]).hexdigest()), encoding="utf-8")
        self.assertEqual(self.runs(), b"0.9.0")

    def test_what_does_not_pass_is_thrown_away_and_the_older_one_is_taken(self):
        for name, prepare in {"trial": lambda: setattr(self.tried, "side_effect", lambda folder, program, number, old: (True, "it wants the network" if number == "1.0.1" else None)),
                              "another file": lambda: self.shown.update({"1.0.1": "0" * 64}), "no checksum": lambda: self.shown.update({"1.0.1": ""}),
                              "too young to go without a trial": lambda: setattr(self.tried, "side_effect", lambda *_: (False, "docker is not on PATH"))}.items():
            with self.subTest(name):
                self.shown.clear()
                self.tried.side_effect = None
                (outside.shelf() / outside.MOVED).unlink(missing_ok=True)
                prepare()
                row = repair.repair([self.finding()])[0]
                self.assertEqual((row["did"], row["to"]), ("changed", "0.9.0"))
                self.assertIn("1.0.1: ", row["not_taken"][0])
                self.assertFalse((outside.shelf() / "x-1.0.1").exists())

    def test_without_a_good_version_the_program_is_off_until_somebody_judges(self):
        item = self.finding(update_to=None, go_back_to=None)
        self.assertEqual(repair.repair([item])[0]["did"], "stopped")
        self.keep(item)
        with self.assertRaisesRegex(outside.Unavailable, "is off.*a hole"):
            outside.program("x")
        with self.assertRaisesRegex(AgfError, "Say why"):
            repair.judge("Tool X", "vulnerable_code_not_in_execute_path", "ok", [item])
        repair.judge("tool x", "vulnerable_code_not_in_execute_path", "The hole is in the server mode, which AGF never starts.", [item])
        self.assertEqual(self.runs(), b"1.0.0")
        self.assertEqual(repair.repair([item])[0]["did"], "kept")
        self.assertIsNone(alerts.monthly())
        self.keep({**item, "notices": [{"id": "A"}, {"id": "B"}]})  # a new notice asks again
        with self.assertRaises(outside.Unavailable):
            outside.program("x")

    def test_a_poisoned_release_cannot_be_judged_away_and_waits_for_a_settled_version(self):
        item = self.finding(kind="malicious", level="MALICIOUS", note="younger than 7 days", go_back_to=None)
        with self.assertRaisesRegex(AgfError, "poisoned"):
            repair.judge("Tool X", "vulnerable_code_not_in_execute_path", "We never call that part of it at all.", [item])
        self.assertEqual(repair.repair([item])[0]["did"], "stopped")
        self.assertEqual(repair.repair([{**item, "go_back_to": "0.9.0"}])[0]["to"], "0.9.0")

    def test_small_holes_other_tools_and_packages_of_a_project_are_left_alone(self):
        for item in (self.finding(level="MODERATE"), self.finding(tool="Codex CLI"), self.finding(project="/p")):
            self.assertEqual(repair.repair([item]), [])
        self.keep(self.finding(level="LOW"))
        self.assertEqual(self.runs(), b"1.0.0")

    def test_it_can_be_turned_off_and_never_acts_on_github(self):
        self.keep(self.finding())
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            self.assertFalse(repair.by_itself())
            self.assertEqual(self.runs(), b"1.0.0")
        self.assertIsNotNone(repair.stopped("x"))
        repair.switch("off")
        self.assertEqual((repair.by_itself(), repair.stopped("x")), (False, None))
        repair._file().write_text('{"by_itself": "of', encoding="utf-8")
        self.assertFalse(repair.by_itself(), "a broken file is no yes")

    def test_no_answer_does_not_switch_a_stopped_program_on_again(self):
        self.keep(self.finding())
        alerts._keep({"findings": [], "failed": ["no network"]})
        self.assertIsNotNone(repair.stopped("x"))
        alerts._keep({"findings": [], "failed": ["no network"]}, ["Tool X"])  # it was repaired meanwhile
        self.assertIsNone(repair.stopped("x"))

    def test_a_poisoned_release_is_not_replaced_by_one_of_today_in_either_direction(self):
        day = datetime.date.today().isoformat()
        row = repair.repair([self.finding(kind="malicious", level="MALICIOUS", go_back_released=day)])[0]
        self.assertEqual((row["did"], len(row["not_taken"])), ("stopped", 2))

    def test_a_failed_trial_never_removes_a_copy_that_was_there(self):
        self.runs()
        repair.repair([self.finding()])  # now 1.0.1, and 1.0.0 is the way back
        with self.assertRaises(AgfError):
            outside.move("x", "1.0.0", lambda *_: "no")
        self.assertTrue((outside.shelf() / "x-1.0.0/bin/x").is_file())
        with self.assertRaises(AgfError):
            outside.move("x", "1.0.1", lambda *_: "no")
        self.assertEqual(self.runs(), b"1.0.1")

    def test_odd_names_and_damaged_files_stop_nothing(self):
        self.assertIn("v2: ", repair.repair([self.finding(update_to="v2", go_back_to=None)])[0]["not_taken"][0])
        self.assertEqual(self.runs(), b"1.0.0")
        for text in ('{"x": "1.0.1"}', '{"x": {"instead_of": "1.0.0", "version": "1.0.1"}}', "[]", "{"):
            (outside.shelf() / outside.MOVED).write_text(text, encoding="utf-8")
            self.assertEqual(self.runs(), b"1.0.0")
        alerts.STATE.parent.mkdir(parents=True, exist_ok=True)
        alerts.STATE.write_text(json.dumps({"checked": datetime.datetime.now().isoformat(), "findings": [{"tool": "Tool X"}]}), encoding="utf-8")
        self.assertIsNone(repair.stopped("x"))
        self.assertIsNone(alerts.monthly())


class TrialTests(unittest.TestCase):
    """What counts as a scan that found nothing, and what cannot be tried here."""

    def tried(self, program="bin/x", level="INFO", message="LOW y"):
        scan = {"status": "ran", "findings": [{"level": level, "message": message}]}
        said = mock.Mock(returncode=0, stdout=b"x 1.0.1", stderr=b"")
        with mock.patch.object(repair.gate, "run_scanner", return_value=scan), mock.patch.object(repair.gate, "available", return_value=(True, "")), \
                mock.patch.object(repair.gate, "_docker", return_value="docker"), mock.patch.object(repair.subprocess, "run", return_value=said) as run:
            return repair._tried(Path("/f"), program, "1.0.1"), run.call_count

    def test_what_trivy_says(self):
        self.assertEqual(self.tried(), ((True, None), 1))
        for level, message in (("BLOCK", "a key"), ("WARNING", "CRITICAL openssl"), ("WARNING", "HIGH zlib")):
            (could, problem), runs = self.tried(level=level, message=message)
            self.assertEqual((could, runs), (True, 0))
            self.assertIn(message, problem)

    def test_only_what_the_old_version_did_not_have_speaks_against_the_new_one(self):
        def scan(tool, folder):
            rules = {"/new": ["CVE-1", "CVE-2"], "/same": ["CVE-1"], "/old": ["CVE-1"]}[Path(folder).as_posix()]
            return {"status": "ran", "findings": [{"level": "WARNING", "rule": rule, "message": f"HIGH {rule}"} for rule in rules]}
        with mock.patch.object(repair.gate, "run_scanner", side_effect=scan), mock.patch.object(repair.gate, "available", return_value=(False, "no Docker")):
            self.assertIn("CVE-2", repair._tried(Path("/new"), "x", "1", Path("/old"))[1])
            self.assertEqual(repair._tried(Path("/same"), "x", "1", Path("/old")), (False, "no Docker"))
            self.assertIn("CVE-1", repair._tried(Path("/same"), "x", "1")[1])

    def test_a_windows_program_is_not_started_in_a_linux_container(self):
        for program in ("lychee.exe", "bin/codegraph.cmd"):
            (could, _), runs = self.tried(program)
            self.assertEqual((could, runs), (False, 0))


class TableTests(unittest.TestCase):

    def test_a_conversation_is_reminded_once_a_month_or_while_something_is_open(self):
        self.assertIn("agf check alerts", alerts.monthly())
        self.keep()
        self.assertIsNone(alerts.monthly())
        self.keep(self.finding())
        self.assertIn("Tool X", alerts.monthly())
        alerts.STATE.write_text(json.dumps({"checked": (datetime.datetime.now() - datetime.timedelta(days=31)).isoformat(), "findings": [], "complete": True}), encoding="utf-8")
        self.assertIn("超過一個月", alerts.monthly())

    def test_only_a_poisoned_release_makes_a_newer_version_wait(self):
        day = datetime.date.today().isoformat()
        for level, waits in (("HIGH", False), ("MALICIOUS", True)):
            notice = {"id": "A", "level": level, "summary": "s", "published": day, "url": "", "fixed": [], "hits": lambda version: version == "1.0.0"}
            found = alerts.judge({"name": "Tool X", "watch": {}}, "1.0.0", [notice], [], lambda watch: {"1.0.0": "2026-01-01", "1.0.1": day})
            self.assertEqual("note" in found, waits, level)


class TableTests(unittest.TestCase):
    def test_a_computer_that_agf_has_no_programs_for_is_still_checked(self):
        with mock.patch.object(outside, "version", side_effect=outside.Unavailable("none for darwin")), \
                mock.patch.object(alerts, "ask_about", return_value={"notices": [], "failed": [], "unclear": []}):
            self.assertIn("lychee 0.", " ".join(alerts.framework()["asked"]))

    def test_a_release_named_after_its_project_is_a_version(self):
        rows = [{"tag_name": name, "published_at": "2026-12-01T00:00:00Z", "prerelease": False, "draft": False} for name in ("lychee-v0.24.3", "v0.15.1", "lychee-lib-v9.0.0")]
        with mock.patch.object(alerts, "_get", return_value=rows):
            found = alerts.releases({"github": "lycheeverse/lychee"})
        self.assertEqual([name for name in found if alerts.order(name)], ["v0.24.3", "v0.15.1"])

    def test_every_download_is_listed_with_its_notices(self):
        listed = {item["name"] for item in alerts.tools()}
        self.assertLessEqual(set(repair.own()), listed)
        self.assertEqual(set(repair.own().values()), set(json.loads(outside.TABLE.read_text(encoding="utf-8"))["tools"]))


if __name__ == "__main__":
    unittest.main()

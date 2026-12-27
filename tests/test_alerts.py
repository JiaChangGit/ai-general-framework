"""agf check alerts with stored answers; no test goes to the network. The notices are shaped like real ones of 2026."""
import datetime
import http.client
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import urllib.error

from agf import alerts, ask, overview

TODAY = datetime.date(2026, 12, 25)
ITEM = {"name": "LiteLLM", "version": "1.111.0", "watch": {"ecosystem": "PyPI", "name": "litellm", "github": "BerriAI/litellm"}}
POISON = {"id": "MAL-2026-2144", "aliases": ["PYSEC-2026-2"], "summary": "Malicious code in litellm (PyPI)", "published": "2026-03-24T00:00:00Z",
          "affected": [{"package": {"name": "litellm", "ecosystem": "PyPI"}, "versions": ["1.82.7", "1.82.8", "1.107.0"]}]}
OLD_HOLE = {"id": "GHSA-g5ff-637f-6q2m", "aliases": ["CVE-2026-145673"], "summary": "local file read", "database_specific": {"severity": "HIGH"},
            "affected": [{"package": {"name": "litellm"}, "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": "1.95.0"}]}]}]}
OWN = {"ghsa_id": "GHSA-pr9m-xfj5-j534", "cve_id": None, "severity": "critical", "summary": "Unauthenticated takeover", "published_at": "2026-12-18T07:16:12Z",
       "html_url": "https://github.com/x", "vulnerabilities": [{"package": {"name": "litellm"}, "vulnerable_version_range": "< 1.108.21", "patched_versions": "1.108.21"},
                                                              {"package": {"name": "litellm"}, "vulnerable_version_range": ">= 1.109.0, < 1.111.1", "patched_versions": "1.111.1"}]}
OPEN_END = {"ghsa_id": "GHSA-mpqq-3cc5-fgh2", "severity": "low", "summary": "no upper end", "vulnerabilities": [
    {"package": {"name": "litellm"}, "vulnerable_version_range": ">= 1.86.0", "patched_versions": "1.86.3"}]}
KNOWN = {"1.82.6": "2026-03-22", "1.82.8": "2026-03-24", "1.86.1": "2026-06-01", "1.106.12": "2026-11-20", "1.107.0": "2026-10-21", "1.108.35": "2026-12-10", "1.111.0": "2026-11-25",
         "1.111.1": "2026-11-29", "1.112.0rc1": "2026-11-30", "1.115.1": "2026-12-25"}


def answers(address, body=None, seconds=25):
    if address == alerts.OSV:
        return {"vulns": [POISON, OLD_HOLE]}
    if address.endswith("per_page=100"):
        return [OWN, OPEN_END]
    if address.startswith("https://pypi.org/"):
        return {"releases": {version: [{"upload_time": day + "T00:00:00", "yanked": False}] for version, day in KNOWN.items()}}
    raise AssertionError(address)


class VersionTests(unittest.TestCase):
    def test_versions_are_sorted_as_people_mean_them(self):
        names = ["1.9.0", "1.10.0.dev1", "1.10.0a2", "1.10.0rc1", "1.10", "1.10.0.post1", "v1.10.1", "2.0.0-beta.3", "2.0.0"]
        self.assertEqual(sorted(reversed(names), key=alerts.order), names)
        self.assertEqual(alerts.order("1.10"), alerts.order("v1.10.0"))
        self.assertEqual(alerts.order("15.1.0-1ubuntu1"), alerts.order("15.1.0"))
        self.assertIsNone(alerts.order("commit abc"))

    def test_ranges_of_github(self):
        for version, text, expected in (("1.111.0", ">= 1.109.0, < 1.111.1", True), ("1.111.1", ">= 1.109.0, < 1.111.1", False), ("1.2", "= 1.2.0", True), ("3", "<= 3.0", True),
                                        ("1.0", "all versions", True), ("1.0", "", None), ("1.0", "see the text", None), ("2.0", "< 1.0", False), ("1.104.0rc1", ">= 1.104.0rc1, < 1.104.0rc2", True), ("1.5", ">=1.0.0 <2.0.0", True), ("1.5", "1.0.0 - 1.4.0", False),
                                        ("1.3", "1.0.0 - 1.4.0", True), ("2.0.5", "< 1.4 || >= 2.0, < 2.1", True), ("1.4", "< 1.4 || >= 2.0, < 2.1", False),
                                        # review 2026-12-25: a list of single versions, and suffixes that come after a release
                                        ("1.82.7", "1.82.7, 1.82.8", True), ("1.82.8", "= 1.82.7, = 1.82.8", True), ("1.82.9", "1.82.7, 1.82.8", False), ("1.5", ">= 1.0, < 1.2, 1.5", True),
                                        ("2.0.0-patch.1", ">= 2.0.0, < 2.1.0", True), ("2.0.0-hotfix.2", "<= 2.0.0", False), ("2.0.0-preview.1", ">= 2.0.0", False), ("2.0.0-next.1", ">= 2.0.0", False)):
            self.assertIs(alerts.in_range(version, text), expected, (version, text))

    def test_a_trial_version_is_never_advised(self):
        """Review 2026-12-25: 1.1.0-next.1 counted as finished and was advised."""
        for trial in ("1.1.0-next.1", "1.1.0-insiders", "1.1.0-experimental.3", "1.1.0-M1", "1.1.0rc1", "1.1.0-nightly"):
            self.assertLess(alerts.order(trial), alerts.order("1.1.0"), trial)
        for done in ("1.1.0-stable", "v1.1.0-stable.1", "1.1.0-jre", "1.1.0+build7", "1.1.0.post1"):
            self.assertGreaterEqual(alerts.order(done), alerts.order("1.1.0"), done)
        bad = [{"level": "HIGH", "hits": lambda version: version == "1.0.0"}]
        self.assertNotIn("update_to", alerts.choose("1.0.0", bad, {"1.0.0": "2026-01-01", "1.1.0-next.1": "2026-02-01"}, TODAY))

    def test_osv_ranges_with_several_repairs(self):
        events = [{"introduced": "0"}, {"fixed": "1.88.6"}, {"introduced": "1.89.0"}, {"fixed": "1.89.7"}, {"introduced": "2.0"}, {"last_affected": "2.1"}]
        self.assertEqual([alerts._between(version, events) for version in ("1.0", "1.88.6", "1.89.0", "1.89.7", "2.1", "2.1.1")], [True, False, True, False, True, False])

    def test_an_answer_that_breaks_off_is_no_answer(self):
        with mock.patch.object(alerts.urllib.request, "urlopen", return_value=mock.MagicMock(__enter__=lambda _: mock.Mock(read=mock.Mock(side_effect=http.client.IncompleteRead(b""))))):
            answer = alerts.ask_about({"name": "X", "watch": {"ecosystem": "PyPI", "name": "x", "github": "o/x"}})
        self.assertEqual(len(answer["failed"]), 2)


@mock.patch.object(alerts, "_get", side_effect=answers)
class JudgeTests(unittest.TestCase):
    def judge(self, version):
        found = alerts.ask_about(ITEM)
        self.assertEqual(found["failed"], [])
        with mock.patch.object(alerts.datetime, "date", wraps=datetime.date) as day:
            day.today.return_value = TODAY
            return alerts.judge(ITEM, version, found["notices"], [])

    def test_a_poisoned_release_is_told_apart_and_leads_back(self, _):
        for version in ("1.82.8", "1.107.0"):
            found = self.judge(version)
            self.assertEqual((found["kind"], found["level"]), ("malicious", "MALICIOUS"))
            self.assertIn("Stop using it now", found["do"])
            self.assertIn("then install 1.108.35.", found["do"], "the nearest that is a week old and has nothing known against it")

    def test_a_notice_that_only_the_project_published_counts(self, _):
        found = self.judge("1.111.0")
        self.assertEqual((found["level"], found["update_to"], found["go_back_to"]), ("CRITICAL", "1.111.1", "1.108.35"))
        self.assertNotIn("still_open", found)

    def test_a_clean_version_has_no_finding(self, _):
        self.assertIsNone(self.judge("1.111.1"))
        named = {version: [notice["id"] for notice in self.judge(version)["notices"]] for version in ("1.86.1", "1.86.3")}
        self.assertIn("GHSA-mpqq-3cc5-fgh2", named["1.86.1"])
        self.assertNotIn("GHSA-mpqq-3cc5-fgh2", named["1.86.3"], "the repair named beside an open range counts")

    def test_a_version_younger_than_a_week_is_advised_only_with_a_note(self, _):
        notices = alerts.ask_about(ITEM)["notices"]
        found = alerts.choose("1.111.0", notices, {"1.111.0": "2026-11-25", "1.111.1": "2026-12-24"}, TODAY)
        self.assertEqual(found["update_to"], "1.111.1")
        self.assertIn("younger than 7 days", found["note"])
        self.assertEqual(alerts.choose("1.111.0", notices, {"1.111.0": "2026-11-25"}, TODAY), {})

    def test_the_least_bad_version_when_none_is_clean(self, _):
        notices = [alerts._own_notice({"ghsa_id": name, "severity": level, "vulnerabilities": [{"vulnerable_version_range": text}]}, None)
                   for name, level, text in (("A", "critical", ">= 2.0"), ("B", "high", ">= 1.0"), ("C", "medium", "< 1.0"))]
        found = alerts.choose("2.1", notices, {"0.9": "2026-01-01", "1.5": "2026-02-01", "2.1": "2026-03-01"}, TODAY)
        self.assertEqual((found["go_back_to"], found["go_back_still_open"], found["go_back_still_serious"]), ("0.9", "0.9 still has a notice of level moderate: C", False))

    def test_a_notice_without_a_level_is_not_called_a_small_one(self, _):
        notices = [alerts._own_notice({"ghsa_id": name, "severity": level, "vulnerabilities": [{"vulnerable_version_range": text}]}, None) for name, level, text in (("A", "high", "< 1.0.1"), ("B", None, "= 1.0.1"))]
        found = alerts.choose("1.0.0", notices, {"1.0.0": "2026-01-01", "1.0.1": "2026-01-02"}, TODAY)
        self.assertEqual((found["update_to"], found["still_serious"]), ("1.0.1", True))
        self.assertIn("nobody rated: B", found["still_open"])


class NextStepTests(unittest.TestCase):
    """2026-12-26, the user: change an installed tool with a serious hole at once and say so afterwards; a project's packages still need a grant."""

    def test_a_grant_decides_between_changing_and_asking(self):
        serious = {"kind": "weakness", "level": "HIGH", "tool": "Tool", "update_to": "2.0"}
        package = {**serious, "project": "/some/project"}
        with mock.patch.object(alerts.grants, "active", return_value={"id": "x"}):
            self.assertIn("change it now", alerts.next_step([package])[0])
        with mock.patch.object(alerts.grants, "active", return_value=None):
            self.assertIn("ask the user", alerts.next_step([package])[0])
            told = alerts.next_step([serious])[0]
            for part in ("change it now", "scan it", "how to go back", "agf start step"):
                self.assertIn(part, told)
            self.assertIn("ask the user", alerts.next_step([{**serious, "kind": "malicious", "level": "MALICIOUS", "note": "young"}])[0])
            self.assertEqual(alerts.next_step([{**serious, "level": "LOW"}]), [])

    def test_no_young_or_unnamed_version_and_no_grant_for_another_folder(self):
        """Review 2026-12-25."""
        serious = {"kind": "weakness", "level": "HIGH", "tool": "Tool", "update_to": "2.0"}
        with mock.patch.object(alerts.grants, "active", side_effect=lambda folder, kind: folder == alerts.SOURCE):
            for item, now in ((serious, True), ({**serious, "note": "every better version is younger than 7 days"}, False), ({**serious, "update_to": None}, False),
                              ({**serious, "project": "/some/project"}, False), ({**serious, "kind": "malicious", "note": "young", "go_back_to": "1.0"}, True),
                              ({**serious, "kind": "malicious", "note": "young"}, False)):
                with self.subTest(item=item):
                    self.assertIn("change it now" if now else "ask the user", alerts.next_step([item])[0])
            self.assertEqual(len(alerts.next_step([serious, {**serious, "tool": "Other", "project": "/some/project"}])), 2)


class RunTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for patch in (mock.patch.object(alerts, "STATE", self.root / "state" / "alerts.json"),):
            patch.start()
            self.addCleanup(patch.stop)
        (self.root / "docs").mkdir()
        (self.root / "docs/third-party.json").write_text(json.dumps({"items": [
            {**ITEM, "status": "in use"}, {"name": "Gone", "version": "1.0", "status": "removed 2026-12-06", "watch": {"ecosystem": "npm", "name": "gone"}},
            {"name": "ctags", "version": None, "status": "in use", "no_watch": "from the system packages"}]}), encoding="utf-8")
        (self.root / "install.sh").write_text("# x\nGATEWAY=litellm:v1.111.0\nOTHER=11.111.0\n", encoding="utf-8")

    def test_the_whole_look_and_the_reminder(self):
        self.assertIn("Nobody has looked", alerts.reminder())
        self.assertIsNone(alerts.reminder(only_found=True))
        with mock.patch.object(alerts, "_get", side_effect=answers):
            value = alerts.alerts(source=self.root)
        self.assertEqual((value["status"], value["_exit_code"], value["asked"]), ("FAIL", 1, ["LiteLLM 1.111.0"]))
        self.assertEqual(value["findings"][0]["pinned_in"], ["install.sh:2", "docs/third-party.json:1"])
        self.assertEqual(value["not_checked"], ["ctags: from the system packages"])
        self.assertIn("LiteLLM 1.111.0 (critical): Update to 1.111.1", alerts.reminder())
        self.assertIn("LiteLLM", overview.overview([self.root])["security_news"])
        self.assertTrue(any("Update to" in row for row in alerts._view(value)))

    def test_every_package_of_the_teaching_pages_is_asked_about(self):
        (self.root / "docs/third-party.json").write_text(json.dumps({"items": [{"name": "VitePress", "version": "2.0.0-alpha.21", "watch": {"ecosystem": "npm", "name": "vitepress"}}]}), encoding="utf-8")
        (self.root / "templates/site").mkdir(parents=True)
        (self.root / "templates/site/package-lock.json").write_text(json.dumps({"packages": {"": {}, "node_modules/vitepress": {"version": "2.0.0-alpha.21"},
            "node_modules/a/node_modules/@b/c": {"version": "1.2.3"}}}, indent=1), encoding="utf-8")
        notice = {"level": "HIGH", "id": "GHSA-1", "names": ["GHSA-1"], "summary": "", "published": "", "url": "", "unclear": False, "fixed": [], "hits": lambda version: alerts.in_range(version, "< 2.0.0-alpha.22")}
        with mock.patch.object(alerts, "ask_about", lambda item: {"notices": [notice], "failed": [], "unclear": []}), mock.patch.object(alerts, "releases", lambda watch: {}):
            value = alerts.framework(self.root)
        self.assertEqual(value["asked"], ["VitePress 2.0.0-alpha.21", "1 packages in templates/site/package-lock.json"])
        self.assertEqual({item["tool"]: item["pinned_in"][0].split(":")[0] for item in value["findings"]}, {"VitePress": "templates/site/package-lock.json", "@b/c": "templates/site/package-lock.json"})

    def test_no_answer_is_not_a_pass(self):
        with mock.patch.object(alerts, "_get", side_effect=urllib.error.URLError("down")):
            value = alerts.alerts(source=self.root)
        self.assertEqual((value["status"], value["_exit_code"], len(value["failed"])), ("INCOMPLETE", 3, 2))
        self.assertIn("not complete", value["summary"])

    def test_after_a_look_without_answers_the_reminder_says_so(self):
        with mock.patch.object(alerts, "_get", side_effect=urllib.error.URLError("down")):
            alerts.alerts(source=self.root)
        self.assertIn("no answer", alerts.reminder())

    def test_a_notice_that_cannot_be_read_is_named_and_is_no_pass(self):
        """Review 2026-12-25: a critical notice with an odd range, or with none, was passed over in silence."""
        for odd in ({"vulnerabilities": []}, {"vulnerabilities": [{"package": {"name": "litellm"}, "vulnerable_version_range": "see the text"}]}):
            own = {"ghsa_id": "GHSA-odd", "severity": "critical", "summary": "odd", "html_url": "https://github.com/x", **odd}
            with mock.patch.object(alerts, "_get", side_effect=lambda address, body=None, seconds=25: {"vulns": []} if address == alerts.OSV else [own]):
                value = alerts.alerts(source=self.root)
                self.assertEqual((value["status"], value["_exit_code"], len(value["unclear"])), ("INCOMPLETE", 3, 1), odd)
                self.assertIn("https://github.com/x", value["unclear"][0])
                self.assertIn("readable", alerts.before_use("LiteLLM", "1.111.0", False, self.root)["warn"])
        other = {"ghsa_id": "GHSA-other", "severity": "critical", "vulnerabilities": [{"package": {"name": "litellm-proxy-extras"}, "vulnerable_version_range": "< 9"}]}
        self.assertIsNone(alerts._own_notice(other, "litellm"), "about another package of the same project")

    def test_before_the_gateway_gets_text(self):
        def use(version, commercial=False):
            return alerts.before_use("LiteLLM", version, commercial, self.root)
        with mock.patch.object(alerts, "_get", side_effect=answers) as get:
            self.assertIn("refuse", use("1.82.8"))
            self.assertIn("warn", use("1.111.0"))
            asked = get.call_count
            self.assertIn("refuse", use("1.111.0", commercial=True))
            self.assertEqual(get.call_count, asked, "the answer of today is kept")
            self.assertEqual(use("1.111.1"), {})
        with mock.patch.object(alerts, "_get", side_effect=urllib.error.URLError("down")):
            self.assertEqual(use("1.111.1"), {}, "kept from before")
            self.assertIn("nobody could look up", use("1.112.0")["warn"])
            self.assertIn("nobody could look up", use("1.112.0", commercial=True)["refuse"])
        self.assertEqual(alerts.before_use("no such tool", "1.0", True, self.root), {})

    def test_ask_does_not_use_a_refused_gateway(self):
        models = {"gateway": {"url": "http://127.0.0.1:9/v1/chat/completions", "tool": "LiteLLM"}, "models": {"groq/x": {"backend": "gateway", "provider": "groq"}}}
        report = {"spent_usd": 0.0}
        with mock.patch.object(alerts, "before_use", return_value={"refuse": "poisoned"}) as news, mock.patch.object(ask, "call_gateway") as call:
            attempts, result, _ = ask._try_models("text", ["groq/x", "groq/x"], models, "public", "personal", self.root, 5, False, report, {})
        self.assertEqual(([attempt["error"] for attempt in attempts], result, news.call_count, call.called), (["poisoned", "poisoned"], None, 1, False))
        self.assertEqual(ask._news({"url": "http://127.0.0.1:9/v1/x"}, "personal"), {}, "a gateway that names no tool is not looked up")

    def test_a_token_is_used_only_on_github_actions(self):
        seen = []

        class Answer:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def read(self, _):
                return b"{}"

        def opened(request, timeout):
            seen.append(request.get_header("Authorization"))
            return Answer()
        with mock.patch.object(alerts.urllib.request, "urlopen", opened):
            for more in ({"GITHUB_TOKEN": "t"}, {"GITHUB_TOKEN": "t", "GITHUB_ACTIONS": "true"}):
                with mock.patch.dict("os.environ", more, clear=True):
                    alerts._get(f"{alerts.GITHUB}/repos/a/b")
                    alerts._get(alerts.OSV, {})
        self.assertEqual(seen, [None, None, "Bearer t", None])


class ProjectTests(unittest.TestCase):
    def test_the_packages_of_a_project(self):
        answer = {"results": [{"source": {"path": "/src/requirements.txt"}, "packages": [
            {"package": {"name": "litellm", "version": "1.82.8", "ecosystem": "PyPI"}, "vulnerabilities": [POISON]}]}]}
        for commercial in (False, True):
            done = mock.Mock(returncode=1, stdout=json.dumps(answer).encode(), stderr=b"")
            with mock.patch.object(alerts.gate, "available", return_value=(True, "")), mock.patch.object(alerts.subprocess, "run", return_value=done) as run, \
                    mock.patch.object(alerts, "_get", side_effect=answers) as get:
                value = alerts.project(Path("/x/shop"), commercial)
            command = run.call_args.args[0]
            self.assertEqual("--offline-vulnerabilities" in command, commercial)
            self.assertEqual(get.called, not commercial, "a commercial project's packages are named to nobody")
            self.assertEqual([command[command.index(word) + 1] for word in ("--pull", "--memory")], ["never", "2g"])
            self.assertEqual((value["findings"][0]["kind"], value["findings"][0]["pinned_in"]), ("malicious", ["requirements.txt"]))

    def test_with_sending_off_the_packages_are_named_to_nobody_either(self):
        for mode, quiet in (("off", True), ("commercial", True), ("personal", False)):
            with tempfile.TemporaryDirectory() as folder, mock.patch("agf.ask.mode_of", return_value=mode), \
                    mock.patch.object(alerts, "project", return_value={"findings": [], "failed": []}) as project:
                alerts.alerts(folder, only_target=True)
            self.assertEqual(project.call_args.args[1], quiet, mode)

    def test_without_a_list_of_versions_the_notice_says_which_one_repairs_it(self):
        """Review 2026-12-25: every finding of a commercial project said that there was no fixed version yet."""
        hole = {"id": "GHSA-x", "database_specific": {"severity": "HIGH"}, "affected": [{"package": {"name": "requests"}, "ranges": [
            {"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": "2.32.0"}, {"introduced": "3.0"}, {"fixed": "3.0.4"}]}]}]}
        never = {"id": "GHSA-y", "database_specific": {"severity": "LOW"}, "affected": [{"package": {"name": "requests"}, "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}]}]}]}
        item = {"name": "requests", "watch": {"ecosystem": "PyPI", "name": "requests"}}
        found = alerts.judge(item, "2.31.0", alerts.merge([alerts._notice(hole, "requests")]), [], lambda watch: {})
        self.assertEqual((found["update_to"], "later" in found["do"]), ("2.32.0", True))
        found = alerts.judge(item, "2.31.0", alerts.merge([alerts._notice(hole, "requests"), alerts._notice(never, "requests")]), [], lambda watch: {})
        self.assertIn("was not looked up", found["do"])
        self.assertNotIn("update_to", found)

    def test_what_could_not_be_read_is_said(self):
        with mock.patch.object(alerts.gate, "available", return_value=(False, "no image")):
            self.assertIn("no image", alerts.project(Path("/x/shop"), False)["failed"][0])
        with mock.patch.object(alerts.gate, "available", return_value=(True, "")), \
                mock.patch.object(alerts.subprocess, "run", return_value=mock.Mock(returncode=127, stdout=b"", stderr=b"boom")):
            self.assertIn("boom", alerts.project(Path("/x/shop"), False)["failed"][0])


if __name__ == "__main__":
    unittest.main()

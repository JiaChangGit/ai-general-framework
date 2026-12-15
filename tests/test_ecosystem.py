import json
from pathlib import Path
import tempfile
import unittest

from agf import ecosystem


def entry(**changes):
    value = {
        "id": "demo-tool", "name": "Demo", "category": "shell-utilities", "type": "cli",
        "urls": {"source": "https://github.com/example/demo"}, "summary": "示範用的工具。",
        "license": {"spdx": "MIT", "label": "usable"}, "tier": 2, "evidence": "docs", "confidence": "medium",
        "checked": "2026-11-21", "references": [{"url": "https://github.com/example/demo", "level": "READ"}],
    }
    value.update(changes)
    return value


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        folder = self.root / "docs" / "ecosystem"
        (folder / "categories").mkdir(parents=True)
        (folder / "README.md").write_text("# 索引\n\n<!-- ecosystem:index -->\n<!-- /ecosystem -->\n\n<!-- ecosystem:tier1 -->\n<!-- /ecosystem -->\n", encoding="utf-8")
        (folder / "categories" / "shell-utilities.md").write_text("# Shell\n\n<!-- ecosystem:table shell-utilities -->\n<!-- /ecosystem -->\n", encoding="utf-8")
        self.write([entry()])

    def tearDown(self):
        self.temp.cleanup()

    def write(self, entries):
        data = {"schema": 1, "categories": {"shell-utilities": {"title": "Shell 工具", "page": "categories/shell-utilities.md"}},
                "entries": entries}
        (self.root / "docs" / "ecosystem" / "entries.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def test_missing_catalog_is_skipped(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(ecosystem.check(temp)["status"], "SKIPPED")

    def test_stale_table_fails_until_rendered(self):
        result = ecosystem.check(self.root)
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("out of date", result["errors"][0])
        self.assertEqual(len(ecosystem.render(self.root)["changed"]), 2)
        self.assertEqual(ecosystem.check(self.root)["status"], "PASS")
        page = (self.root / "docs" / "ecosystem" / "categories" / "shell-utilities.md").read_text(encoding="utf-8")
        self.assertIn("[Demo](https://github.com/example/demo) | CLI | 2 | 可使用（MIT）", page)

    def test_invalid_fields_are_reported(self):
        self.write([entry(category="nope"), entry(id="Bad_ID", tier=7, license={"label": "maybe"}, alternatives=["ghost"])])
        errors = ecosystem.check(self.root)["errors"]
        joined = "\n".join(errors)
        for expected in ("unknown category nope", "id must be lowercase", "tier must be 1-4", "license.label", "ghost is not an entry id"):
            self.assertIn(expected, joined)

    def test_duplicate_ids_and_missing_fields_fail(self):
        self.write([entry(), entry(), entry(id="other", summary="")])
        errors = "\n".join(ecosystem.check(self.root)["errors"])
        self.assertIn("duplicate id demo-tool", errors)
        self.assertIn("other: missing summary", errors)

    def test_record_references_must_be_relative_and_exist(self):
        (self.root / "docs" / "old-study.md").write_text("# 舊紀錄\n", encoding="utf-8")
        good = {"path": "docs/old-study.md", "level": "RECORD"}
        self.write([entry(references=[good])])
        ecosystem.render(self.root)
        self.assertEqual(ecosystem.check(self.root)["status"], "PASS")
        for bad, message in (({"path": "/abs/old-study.md", "level": "RECORD"}, "relative to the framework root"),
                             ({"path": "docs/../docs/old-study.md", "level": "RECORD"}, "relative to the framework root"),
                             ({"path": "docs/old-study.md", "level": "READ"}, "level RECORD"),
                             ({"path": "docs/missing.md", "level": "RECORD"}, "does not exist")):
            self.write([entry(references=[bad])])
            self.assertIn(message, "\n".join(ecosystem.check(self.root)["errors"]), bad)

    def test_pipes_in_text_do_not_break_the_table(self):
        self.write([entry(summary="a | b")])
        ecosystem.render(self.root)
        page = (self.root / "docs" / "ecosystem" / "categories" / "shell-utilities.md").read_text(encoding="utf-8")
        self.assertIn("a \\| b", page)

    def test_refresh_stores_facts_and_reports_failures(self):
        self.write([entry(), entry(id="no-repo", urls={"official": "https://example.org"}), entry(id="broken", urls={"source": "https://github.com/example/broken"})])
        calls = []

        def runner(arguments):
            calls.append(arguments[1])
            if "broken" in arguments[1]:
                raise ecosystem.AgfError("HTTP 404")
            return {"full_name": "example/demo", "pushed_at": "2026-10-01T00:00:00Z", "archived": False, "stars": 5, "license": "MIT"}

        result = ecosystem.refresh(self.root, runner=runner, today="2026-11-21")
        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(calls, ["repos/example/demo", "repos/example/broken"])
        data = ecosystem.load(self.root)
        self.assertEqual(data["entries"][0]["github"]["fetched"], "2026-11-21")
        self.assertNotIn("github", data["entries"][1])
        ecosystem.render(self.root)
        page = (self.root / "docs" / "ecosystem" / "categories" / "shell-utilities.md").read_text(encoding="utf-8")
        self.assertIn("| 2026-10-01 |", page)

    def test_find_is_bounded_and_requires_every_term(self):
        self.write([entry(), entry(id="pdf-tool", name="PDF Tool", summary="解析 PDF 表格。"), entry(id="pdf-other", name="Other", summary="PDF 轉 Markdown。")])
        result = ecosystem.find(self.root, ["pdf", "表格"], limit=5)
        self.assertEqual([r["id"] for r in result["results"]], ["pdf-tool"])
        self.assertEqual(ecosystem.find(self.root, ["pdf"], limit=1)["shown"], 1)


if __name__ == "__main__":
    unittest.main()


class CandidateTests(unittest.TestCase):
    """The first gate of docs/security-process.md (2026-12-15): thresholds the user chose, from facts fetched by programs."""

    TODAY = "2026-12-15"

    def runner(self, repo=None, commit="2026-12-10T00:00:00Z", release=None):
        repo = {"full_name": "acme/tool", "stars": 6000, "archived": False, "fork": False, "parent": None,
                "license": "MIT", "created_at": "2022-01-01T00:00:00Z", "default_branch": "main", **(repo or {})}

        def run(arguments):
            path = arguments[1]
            if path.endswith("/releases/latest"):
                if release is None:
                    raise ecosystem.AgfError("gh: Not Found (HTTP 404)")
                return {"tag": "v1.2.0", "published_at": release}
            if "/commits/" in path:
                return {"date": commit}
            return repo
        return run

    def scorecard(self, score=7.5, checks=None):
        return lambda owner, name: {"score": score, "date": "2026-12-08",
                                    "checks": checks if checks is not None else [{"name": "Maintained", "score": 10}]}

    def check(self, runner, scorecard=None, slug="acme/tool"):
        return ecosystem.candidate(slug, runner=runner, scorecard=scorecard or self.scorecard(), today=self.TODAY)

    def test_many_stars_and_a_recent_commit_pass(self):
        result = self.check(self.runner(release="2026-11-01T00:00:00Z"))
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual(result["facts"]["stars"], 6000)
        self.assertEqual(result["facts"]["last_commit"], "2026-12-10")
        self.assertEqual(result["facts"]["scorecard"]["score"], 7.5)

    def test_fewer_stars_or_an_older_commit_only_pass_the_relaxed_bar(self):
        for repo, commit in (({"stars": 1500}, "2026-12-10T00:00:00Z"), ({}, "2026-08-01T00:00:00Z")):
            with self.subTest(repo=repo, commit=commit):
                result = self.check(self.runner(repo, commit))
                self.assertEqual(result["verdict"], "RELAXED")
                self.assertTrue(any("only when" in note for note in result["reasons"]))

    def test_below_both_bars_fails(self):
        for repo, commit in (({"stars": 900}, "2026-12-10T00:00:00Z"), ({}, "2026-05-01T00:00:00Z")):
            with self.subTest(repo=repo, commit=commit):
                self.assertEqual(self.check(self.runner(repo, commit))["verdict"], "FAIL")

    def test_an_official_vendor_project_may_have_fewer_stars(self):
        result = self.check(self.runner({"full_name": "ossf/tool", "stars": 300}), slug="ossf/tool")
        self.assertEqual(result["verdict"], "PASS")
        self.assertIn("vendor", " ".join(result["reasons"]))
        self.assertEqual(self.check(self.runner({"full_name": "ossf/tool"}), slug="ossf/tool")["reasons"], [])
        self.assertEqual(self.check(self.runner({"full_name": "ossf/tool", "stars": 300}, "2026-06-01T00:00:00Z"), slug="ossf/tool")["verdict"], "FAIL")

    def test_archived_forks_and_licences_outside_the_list_fail(self):
        for repo in ({"archived": True}, {"fork": True, "parent": "someone/tool"}, {"license": "CC-BY-NC-4.0"}, {"license": None},
                     {"license": "MPL-1.1"}, {"license": "CC-BY-4.0"}):
            with self.subTest(repo=repo):
                result = self.check(self.runner(repo))
                self.assertEqual(result["verdict"], "FAIL", result)
        self.assertIn("someone/tool", " ".join(self.check(self.runner({"fork": True, "parent": "someone/tool"}))["reasons"]))

    def test_a_licence_github_cannot_name_needs_a_reader(self):
        result = self.check(self.runner({"license": "NOASSERTION"}))
        self.assertEqual(result["verdict"], "NEEDS_REVIEW")
        for spdx in ("Apache-2.0", "BSD-3-Clause", "ISC", "GPL-3.0", "LGPL-2.1", "AGPL-3.0", "MPL-2.0", "CC0-1.0"):  # last two: 2026-12-15
            with self.subTest(spdx=spdx):
                self.assertEqual(self.check(self.runner({"license": spdx}))["verdict"], "PASS")

    def test_weak_scorecard_checks_are_warnings_and_a_missing_scorecard_is_said(self):
        weak = self.scorecard(3.1, [{"name": "Dangerous-Workflow", "score": 0}, {"name": "Code-Review", "score": 9}])
        result = self.check(self.runner(), weak)
        self.assertEqual(result["verdict"], "PASS")
        self.assertTrue(any("Dangerous-Workflow" in item for item in result["warnings"]))
        result = self.check(self.runner(), lambda owner, name: None)
        self.assertEqual(result["verdict"], "PASS")
        self.assertTrue(any("no Scorecard" in item for item in result["warnings"]))
        old = lambda owner, name: {"score": 6.4, "date": "2026-03-16", "checks": []}
        self.assertTrue(any("2026-03-16" in item for item in self.check(self.runner(), old)["warnings"]))

    def test_a_commit_dated_in_the_future_fails(self):
        # Codex review 2026-12-15: commit dates are written by the committer, and a negative age passed "within 90 days".
        result = self.check(self.runner(commit="2099-01-01T00:00:00Z"))
        self.assertEqual(result["verdict"], "FAIL")
        self.assertIn("future", " ".join(result["reasons"]))

    def test_a_bad_name_is_refused_before_anything_is_fetched(self):
        def runner(arguments):
            raise AssertionError("fetched")
        for slug in ("acme", "acme/tool/extra", "../x/y", "acme/tool;rm"):
            with self.subTest(slug=slug), self.assertRaises(ecosystem.AgfError):
                ecosystem.candidate(slug, runner=runner, scorecard=self.scorecard(), today=self.TODAY)

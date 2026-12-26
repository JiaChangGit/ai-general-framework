"""The license list covers every third party the repository runs (Phase 6, docs/details/security-process.md)."""
import json
from pathlib import Path
import tempfile
import unittest

from agf import audit

ROOT = Path(__file__).resolve().parents[1]


class ThirdPartyTests(unittest.TestCase):
    def make(self, items, uses=("actions/checkout@0123456789abcdef0123456789abcdef01234567",)):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / "adapters").mkdir()
        (root / "adapters/scanners.json").write_text(json.dumps(
            {"runtime": {"image": "python"}, "scanners": {"gitleaks": {"image": "zricethezav/gitleaks"}}}), encoding="utf-8")
        (root / ".github/workflows").mkdir(parents=True)
        (root / ".github/workflows/ci.yml").write_text("".join(f"      - uses: {use}\n" for use in uses), encoding="utf-8")
        (root / "docs").mkdir()
        (root / "docs/third-party.json").write_text(json.dumps({"schema": 1, "items": items}), encoding="utf-8")
        return root

    def entry(self, name, covers, status="in use", spdx="MIT"):
        return {"name": name, "url": "https://example.invalid/" + name, "license": {"spdx": spdx, "basis": "LICENSE"},
                "use": "container", "tier": 2, "checked": "2026-12-05", "status": status, "covers": covers}

    def test_the_shipped_list_covers_the_repository(self):
        self.assertEqual(audit.third_party_errors(ROOT), [])

    def test_an_unlisted_scanner_runtime_or_action_is_an_error(self):
        root = self.make([self.entry("Gitleaks", ["scanner:gitleaks"])])
        errors = audit.third_party_errors(root)
        self.assertTrue(any("runtime:python" in error for error in errors), errors)
        self.assertTrue(any("action:actions/checkout" in error for error in errors), errors)
        self.assertFalse(any("scanner:gitleaks" in error for error in errors), errors)

    def test_a_downloaded_program_and_what_the_pages_ask_npm_for_are_listed_too(self):
        root = self.make([])
        (root / "adapters/tools.json").write_text('{"tools": {"d2": {}}}', encoding="utf-8")
        (root / "templates/site").mkdir(parents=True)
        (root / "templates/site/package.json").write_text('{"devDependencies": {"vue": "3.5.43"}}', encoding="utf-8")
        errors = "\n".join(audit.third_party_errors(root))
        self.assertIn("covers tool:d2;", errors)
        self.assertIn("covers npm:vue;", errors)
        (root / "adapters/tools.json").write_text("{", encoding="utf-8")
        self.assertIn("adapters/tools.json: ", "\n".join(audit.third_party_errors(root)))

    def test_a_removed_item_no_longer_covers_anything(self):
        root = self.make([self.entry("Gitleaks", ["scanner:gitleaks"], status="removed"),
                          self.entry("Python", ["runtime:python"]), self.entry("checkout", ["action:actions/checkout"])])
        self.assertTrue(any("scanner:gitleaks" in error for error in audit.third_party_errors(root)))

    def test_a_missing_list_is_an_error_only_when_something_needs_it(self):
        root = self.make([])
        (root / "docs/third-party.json").unlink()
        self.assertTrue(audit.third_party_errors(root))
        with tempfile.TemporaryDirectory() as bare:
            self.assertEqual(audit.third_party_errors(Path(bare)), [])

    def test_quoted_and_sub_path_actions_are_found(self):
        root = self.make([self.entry("Gitleaks", ["scanner:gitleaks"]), self.entry("Python", ["runtime:python"])],
                         uses=("'actions/checkout@0123456789abcdef0123456789abcdef01234567'", "github/codeql-action/init@0123456789abcdef0123456789abcdef01234567"))
        errors = audit.third_party_errors(root)
        self.assertTrue(any("action:actions/checkout" in error for error in errors), errors)
        self.assertTrue(any("action:github/codeql-action" in error for error in errors), errors)

    def test_items_need_a_license_tier_and_check_date(self):
        broken = self.entry("Python", ["runtime:python"])
        broken["license"] = {"spdx": "", "basis": ""}
        del broken["checked"]
        root = self.make([broken, self.entry("Gitleaks", ["scanner:gitleaks"]), self.entry("checkout", ["action:actions/checkout"])])
        errors = audit.third_party_errors(root)
        self.assertTrue(any("license" in error for error in errors), errors)
        self.assertTrue(any("checked" in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()

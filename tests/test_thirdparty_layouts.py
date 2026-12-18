"""Round 4 (2026-12-19): skill projects without module.json, licences on the user's list, declared permissions,
approval under an install grant, and the optional SkillSpector run."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from agf import gate, grants, thirdparty
from agf.common import AgfError
from tests.third_party_support import GRANT, Registry, git, scanners_ran, skillspector_skipped, trial_clean

MIT = "MIT License\n\nPermission is hereby granted, free of charge, to any person obtaining a copy\n"
APACHE = "                                 Apache License\n                           Version 2.0, January 2004\n"


def skill(name, body="Steps.\n", extra=""):
    return f"---\nname: {name}\ndescription: Do the {name} task when asked.\n{extra}---\n{body}"


def repository(root, files):
    root = Path(root)
    for relative, text in files.items():
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        (root / relative).write_text(text, encoding="utf-8")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "fixture")
    return root


@unittest.skipUnless(shutil.which("git"), "Git is needed to pin a checkout")
class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        registry = Registry(self.base / "config" / "registry.json")
        registry.__enter__()
        self.addCleanup(registry.__exit__)
        started = {}
        for target, name, value in ((gate, "run_scanner", {"side_effect": scanners_ran}), (gate, "trial", {"side_effect": trial_clean}),
                                    (thirdparty, "skillspector", {"side_effect": skillspector_skipped}),
                                    (thirdparty, "_install_grant", {"return_value": GRANT}), (grants, "record_use", {"return_value": None})):
            patcher = patch.object(target, name, **value)
            started[name] = patcher.start()
            self.addCleanup(patcher.stop)
        self.grant = started["_install_grant"]

    def repo(self, name, files):
        return repository(self.base / name, files)

    def test_skills_are_found_in_the_known_layouts_without_module_json(self):
        root = self.repo("many", {"LICENSE": MIT, "skills/flat/SKILL.md": skill("flat"), "skills/eng/nested/SKILL.md": skill("nested"),
                                  "skills/eng/nested/references/more.md": "More.\n", "tests/fixtures/fake/SKILL.md": skill("fake")})
        report = thirdparty.vet(str(root), apply=True)
        self.assertEqual(report["status"], "PASS", report["findings"])
        self.assertEqual(report["skills"], {"flat": {"folder": "skills/flat", "license": "MIT"}, "nested": {"folder": "skills/eng/nested", "license": "MIT"}})
        entry = thirdparty.load_registry()["modules"]["many"]
        self.assertEqual(entry["version"], entry["commit"][:12])
        self.assertEqual(entry["module"]["paths"], {"flat": "skills/flat", "nested": "skills/eng/nested"})

    def test_only_the_named_skills_are_reviewed_and_recorded(self):
        root = self.repo("pick", {"LICENSE": MIT, "skills/a/SKILL.md": skill("a"), "skills/g/b/SKILL.md": skill("b")})
        report = thirdparty.vet(str(root), apply=True, skills=["b"], name="Picked One")
        self.assertEqual((report["name"], list(report["skills"])), ("picked-one", ["b"]))
        with self.assertRaises(AgfError) as caught:
            thirdparty.vet(str(root), skills=["missing"])
        self.assertIn("found: a, b", str(caught.exception))

    def test_a_plugin_manifest_names_the_skill_folders(self):
        text = skill("human")
        root = self.repo("plugin", {"LICENSE": MIT, "SKILL.md": text, "skills/human/SKILL.md": text, "README.md": "Read me.\n",
                                    ".claude-plugin/plugin.json": json.dumps({"name": "human-plugin", "description": "One skill.", "skills": ["./"]})})
        report = thirdparty.vet(str(root))
        self.assertEqual((report["name"], report["skills"]["human"]["folder"]), ("human-plugin", "."))
        self.assertEqual(report["status"], "PASS", "a top-level SKILL.md is checked against the folder it is installed into")

    def test_a_skill_name_that_is_not_a_plain_folder_name_is_left_out(self):
        root = self.repo("names", {"LICENSE": MIT, "skills/ok/SKILL.md": skill("ok"), "skills/bad/SKILL.md": skill("../escape")})
        report = thirdparty.vet(str(root))
        self.assertEqual(report["status"], "BLOCK")
        self.assertEqual(list(report["skills"]), ["ok"])
        self.assertIn("skill-name", {item["rule"] for item in report["findings"]})

    def test_identical_copies_count_once_and_different_ones_block(self):
        text = skill("twin")
        same = thirdparty.vet(str(self.repo("same", {"LICENSE": MIT, "SKILL.md": text, "skills/twin/SKILL.md": text})))
        self.assertEqual(same["skills"]["twin"]["folder"], "skills/twin", "the copy in a skills folder wins")
        different = thirdparty.vet(str(self.repo("different", {"LICENSE": MIT, "SKILL.md": text, "skills/twin/SKILL.md": skill("twin", "Other.\n")})))
        self.assertEqual(different["status"], "BLOCK")
        self.assertIn("skill-duplicate", {item["rule"] for item in different["findings"]})

    def test_a_top_level_skill_installs_only_its_skill_parts(self):
        paths = {"top": ["", "scripts"]}  # the SKILL.md mentions scripts/ (acceptance 2026-12-19: humanizer's scripts/ was a repo tool)
        self.assertEqual(thirdparty.install_name("SKILL.md", paths), "top/SKILL.md")
        self.assertEqual(thirdparty.install_name("scripts/run.py", paths), "top/scripts/run.py")
        for name in ("README.md", "tests/test_x.py", "package.json", "scripts/.cache/x", "scripts", "assets/logo.svg"):
            self.assertIsNone(thirdparty.install_name(name, paths), name)
        self.assertIsNone(thirdparty.install_name("scripts/run.py", {"top": ""}))
        root = self.repo("top", {"LICENSE": MIT, "SKILL.md": skill("top", "Run scripts/check.py first.\n"), "scripts/check.py": "print(1)\n",
                                 "assets/logo.svg": "<svg/>", "references/r.md": "R.\n"})
        entry = thirdparty.vet(str(root), apply=True)
        self.assertEqual(thirdparty.load_registry()["modules"]["top"]["module"]["paths"], {"top": ["", "scripts"]})
        self.assertEqual(entry["to_read"], ["SKILL.md", "scripts/check.py"])
        self.assertEqual(thirdparty.install_name("skills/g/b/x.md", {"b": "skills/g/b"}), "b/x.md")
        self.assertTrue(thirdparty.installed("skills/tp/x.md", ["tp"]), "modules recorded before round 4 still read")

    def test_licences_must_be_on_the_users_list(self):
        closed = thirdparty.vet(str(self.repo("closed", {"LICENSE": "Copyright Example. All rights reserved.\n", "skills/c/SKILL.md": skill("c")})))
        self.assertEqual(closed["status"], "BLOCK")
        self.assertIn("not a recognised licence", " ".join(item["message"] for item in closed["findings"]))
        none = thirdparty.vet(str(self.repo("none", {"skills/n/SKILL.md": skill("n")})))
        self.assertEqual(none["status"], "BLOCK")
        own = thirdparty.vet(str(self.repo("own", {"skills/o/SKILL.md": skill("o"), "skills/o/LICENSE.txt": APACHE})))
        self.assertEqual((own["status"], own["skills"]["o"]["license"]), ("PASS", "Apache-2.0"))
        declared = self.repo("declared", {"LICENSE": "Proprietary.\n", "skills/d/SKILL.md": skill("d"),
                                          "module.json": json.dumps({"schema": 1, "name": "declared", "version": "1", "summary": "x",
                                                                     "license": "LicenseRef-Proprietary", "skills": ["d"]})})
        self.assertEqual(thirdparty.vet(str(declared))["status"], "BLOCK")
        for kind in ("MIT", "Apache-2.0", "BSD-3-Clause", "ISC", "MPL-2.0", "CC0-1.0", "GPL-3.0-or-later", "LGPL-2.1-only", "AGPL-3.0"):
            self.assertTrue(thirdparty.allowed_license(kind), kind)
        for kind in ("Unlicense", "CC-BY-NC-4.0", "BUSL-1.1", None):
            self.assertFalse(thirdparty.allowed_license(kind), kind)

    def test_declared_permissions_must_cover_what_a_skill_ships(self):
        narrow = thirdparty.vet(str(self.repo("narrow", {"LICENSE": MIT, "skills/n/SKILL.md": skill("n", extra="allowed-tools: Read, Grep\n"),
                                                         "skills/n/scripts/run.sh": "#!/bin/sh\necho hi\n"})))
        self.assertEqual(narrow["status"], "BLOCK")
        self.assertIn("declared-permissions", {item["rule"] for item in narrow["findings"]})
        offline = thirdparty.vet(str(self.repo("offline", {"LICENSE": MIT, "skills/o/SKILL.md": skill("o", "Fetch with curl -s https://example.invalid\n",
                                                                                                         extra="allowed-tools: Read\n")})))
        self.assertIn("without network tools", " ".join(item["message"] for item in offline["findings"]))
        wide = thirdparty.vet(str(self.repo("wide", {"LICENSE": MIT, "skills/w/SKILL.md": skill("w", "```bash\nmake test\n```\n", extra="allowed-tools: Read, Bash(make:*)\n")})))
        self.assertNotIn("declared-permissions", {item["rule"] for item in wide["findings"]})
        self.assertEqual(wide["permissions"], ["run_commands"])

    def test_undeclared_commands_need_a_person_and_the_approval_needs_a_grant(self):
        root = self.repo("loose", {"LICENSE": MIT, "skills/l/SKILL.md": skill("l", "Run this:\n\n```bash\nmake check\n```\n")})
        report = thirdparty.vet(str(root), apply=True)
        self.assertEqual((report["status"], report["to_read"]), ("NEEDS_REVIEW", ["skills/l/SKILL.md"]))
        self.grant.return_value = None
        refused = thirdparty.approve("loose", "reader", apply=True)
        self.assertEqual((refused["status"], refused["_exit_code"]), ("NO_GRANT", 5))
        self.assertIn("NEEDS_REVIEW", thirdparty.usable("loose")[1], "nothing was recorded without the grant")
        self.assertEqual(thirdparty.approve("loose", "reader")["status"], "PASS", "the preview needs no grant")
        self.grant.return_value = GRANT
        thirdparty.approve("loose", "reader", apply=True)
        entry, problem = thirdparty.usable("loose")
        self.assertIsNone(problem)
        self.assertEqual(entry["human"]["grant"], "fixture-grant")

    def test_module_json_and_skill_options_do_not_mix(self):
        root = self.repo("mixed", {"LICENSE": MIT, "skills/m/SKILL.md": skill("m"),
                                   "module.json": json.dumps({"schema": 1, "name": "mixed", "version": "1", "summary": "x", "license": "MIT", "skills": ["m"]})})
        with self.assertRaises(AgfError):
            thirdparty.vet(str(root), skills=["m"])


class SkillSpectorTests(unittest.TestCase):
    def test_it_is_skipped_without_docker_or_an_image(self):
        with patch.object(thirdparty.shutil, "which", return_value=None):
            self.assertEqual(thirdparty.skillspector(Path("/nowhere"), {"a": "skills/a"})["status"], "skipped")

    def test_critical_blocks_and_high_warns(self):
        reports = iter([json.dumps({"risk_assessment": {"severity": "CRITICAL", "recommendation": "DO_NOT_INSTALL"}, "issues": [1, 2]}),
                        json.dumps({"risk_assessment": {"severity": "HIGH", "recommendation": "REVIEW"}, "issues": [1]}),
                        json.dumps({"risk_assessment": {"severity": "LOW", "recommendation": "SAFE"}, "issues": []})])

        def run(argv, **kwargs):
            if argv[1] == "images":
                return subprocess.CompletedProcess(argv, 0, "agf-vet/skillspector:fixture\n", "")
            self.assertIn("--network", argv)
            self.assertIn("none", argv)
            return subprocess.CompletedProcess(argv, 0, next(reports).encode(), b"")

        with patch.object(thirdparty.shutil, "which", return_value="/usr/bin/docker"), patch.object(thirdparty.subprocess, "run", side_effect=run):
            result = thirdparty.skillspector(Path("/copy"), {"a": "skills/a", "b": "skills/b", "c": "skills/c"})
        self.assertEqual(result["image"], "agf-vet/skillspector:fixture")
        self.assertEqual([(item["path"], item["level"]) for item in result["findings"]], [("a", "BLOCK"), ("b", "WARNING")])


if __name__ == "__main__":
    unittest.main()

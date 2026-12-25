import json
from pathlib import Path
import tempfile
import unittest

from agf import modules
from agf.audit import audit
from agf.common import AgfError


SOURCE = Path(__file__).resolve().parents[1]


def write_module(source, name, **fields):
    value = {"schema": 1, "name": name, **fields}
    path = Path(source) / "modules" / name / "module.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name)
        (self.source / "templates").mkdir()
        (self.source / "templates/project-rules.md").write_bytes(b"Keep task scope.\n")  # LF on Windows too: the size is checked
        (self.source / "docs").mkdir()
        (self.source / "docs/workflow.md").write_text("guide\n", encoding="utf-8")
        skill = self.source / "skills/trace"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: trace\ndescription: Trace a repository\n---\nRead evidence.\n", encoding="utf-8")
        write_module(self.source, "basic", summary="core", default=True, rules="templates/project-rules.md",
                     guides=["docs/workflow.md"], permissions=["project_files"], maturity="Stable")
        write_module(self.source, "trace", skills=["trace"], requires=["basic"], maturity="Draft")

    def test_the_framework_modules_cover_every_skill_once(self):
        registry = modules.load(SOURCE)
        owners = {}
        for module in registry.values():
            for skill in module["skills"]:
                self.assertNotIn(skill, owners, f"{skill} is in {owners.get(skill)} and {module['name']}")
                owners[skill] = module["name"]
        self.assertEqual(set(owners), {path.parent.name for path in (SOURCE / "skills").glob("*/SKILL.md")})
        self.assertTrue(registry["basic"]["default"])
        self.assertEqual([name for name, module in registry.items() if module["default"]], ["basic"])

    def test_basic_keeps_every_guide_the_resident_rules_point_to(self):
        basic = modules.load(SOURCE)["basic"]
        names = [Path(guide).name for guide in basic["guides"]]
        self.assertEqual(sorted(names), sorted(["workflow.md", "writing.md", "tools.md", "delivery.md", "practices.md"]))
        rules = (SOURCE / basic["rules"]).read_text(encoding="utf-8")
        self.assertIn("writing 指引", rules)
        for directory in ("agf", "scripts", "templates", "adapters", "modules", "profiles"):
            self.assertIn(directory, basic["runtime"])

    def test_the_public_rules_and_owner_profile_hold_no_personal_habits(self):
        # 2026-12-15: the owner's language and named special cases moved to the owner's own profile (~/.config/ai-general-framework).
        rules = (SOURCE / modules.load(SOURCE)["basic"]["rules"]).read_text(encoding="utf-8")
        owner = json.loads((SOURCE / "profiles/owner.json").read_text(encoding="utf-8"))
        for word in ("台灣", "STM32", "券商"):
            self.assertNotIn(word, rules)
            self.assertNotIn(word, json.dumps(owner, ensure_ascii=False))
        self.assertNotIn("language", owner)

    def test_a_single_skill_module_takes_its_summary_from_the_skill(self):
        registry = modules.load(self.source)
        self.assertEqual(registry["trace"]["summary"], "Trace a repository")
        self.assertEqual(registry["trace"]["version"], None)
        self.assertEqual(registry["trace"]["hosts"], list(modules.HOSTS))

    def test_built_in_modules_take_the_framework_version(self):
        (self.source / "VERSION").write_text("9.8.7\n", encoding="utf-8")
        self.assertEqual(modules.load(self.source)["basic"]["version"], "9.8.7")

    def test_resident_bytes_count_what_hosts_load_every_session(self):
        registry = modules.load(self.source)
        self.assertEqual(modules.resident_bytes(self.source, registry["trace"]), len("Trace a repository".encode("utf-8")))
        self.assertEqual(modules.resident_bytes(self.source, registry["basic"]), len(b"Keep task scope.\n"))

    def test_unknown_fields_and_values_are_rejected(self):
        cases = [
            {"surprise": True},
            {"permissions": ["everything"]},
            {"maturity": "Great"},
            {"hosts": ["cursor"]},
            {"requires": ["missing"]},
            {"skills": ["missing"]},
            {"guides": ["../outside.md"]},
            {"guides": ["docs\\workflow.md"]},
            {"rules": "C:/framework/rules.md"},
            {"guides": ["docs/absent.md"]},
            {"option": "--anything"},
        ]
        for extra in cases:
            with self.subTest(extra=extra):
                write_module(self.source, "extra", summary="x", **extra)
                with self.assertRaises(AgfError) as caught:
                    modules.load(self.source)
                self.assertIn("modules/extra/module.json", str(caught.exception).replace("\\", "/"))

    def test_the_reading_lines_of_a_pack_name_each_of_its_guides(self):
        module = {"pack": {"title": "T", "when": "W"}, "guides": ["docs/a.md", "docs/b.md"], "default": False, "scope": "project"}
        for read, right in ((None, True), ({"docs/a.md": "x", "docs/b.md": "y"}, True), ({"docs/a.md": "x"}, False), ({"docs/a.md": "x", "docs/c.md": "y"}, False),
                            ({"docs/a.md": "x", "docs/b.md": "two\nlines"}, False), (["x"], False)):
            with self.subTest(read=read):
                given = {**module, "pack": {**module["pack"], **({} if read is None else {"read": read})}}
                if right:
                    modules._pack(given, "here")
                else:
                    with self.assertRaisesRegex(AgfError, "each of its guides"):
                        modules._pack(given, "here")

    def test_folder_and_name_must_match(self):
        path = write_module(self.source, "other", summary="x")
        path.write_text(json.dumps({"schema": 1, "name": "renamed", "summary": "x"}), encoding="utf-8")
        with self.assertRaises(AgfError):
            modules.load(self.source)

    def test_a_skill_in_two_modules_is_rejected(self):
        write_module(self.source, "again", skills=["trace"])
        with self.assertRaises(AgfError) as caught:
            modules.load(self.source)
        self.assertIn("trace", str(caught.exception))

    def test_a_source_without_modules_says_which_version_is_needed(self):
        empty = self.source / "old"
        empty.mkdir()
        with self.assertRaises(AgfError) as caught:
            modules.load(empty)
        self.assertIn("0.3.0", str(caught.exception))

    def test_a_symlinked_guide_is_rejected(self):
        link = self.source / "docs/linked.md"
        try:
            link.symlink_to(self.source / "docs/workflow.md")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        write_module(self.source, "linked", guides=["docs/linked.md"])
        with self.assertRaises(AgfError):
            modules.load(self.source)

    def test_skill_owner_maps_each_skill_to_its_module(self):
        self.assertEqual(modules.skill_owners(modules.load(self.source)), {"trace": "trace"})

    def test_requires_and_conflicts_are_checked_for_a_selection(self):
        write_module(self.source, "loner", summary="x", conflicts=["trace"])
        registry = modules.load(self.source)
        self.assertEqual(modules.selection_errors(registry, ["basic", "trace"]), [])
        self.assertTrue(modules.selection_errors(registry, ["trace"]))
        self.assertTrue(modules.selection_errors(registry, ["basic", "trace", "loner"]))

    def test_policy_denies_declared_permissions(self):
        registry = modules.load(self.source)
        policy = {"version": 1, "deny": ["project_files"]}
        violations = modules.policy_violations(registry, ["basic", "trace"], policy)
        self.assertEqual(violations, [{"module": "basic", "permission": "project_files"}])
        self.assertEqual(modules.policy_violations(registry, ["trace"], policy), [])

    def test_policy_files_are_validated(self):
        for value in ({"version": 2}, {"version": 1, "deny": ["unknown"]}, {"version": 1, "allow": []}, []):
            with self.subTest(value=value):
                with self.assertRaises(AgfError):
                    modules.validate_policy(value, "policy.json")
        self.assertEqual(modules.validate_policy({"version": 1}, "p")["deny"], [])

    def test_cli_lists_modules_with_their_cost(self):
        result = modules.list_modules(str(self.source))
        names = [item["name"] for item in result["modules"]]
        self.assertEqual(names, ["basic", "trace"])
        self.assertIn("resident_bytes", result["modules"][0])
        with self.assertRaises(AgfError):
            modules.show_module(str(self.source), "absent")
        self.assertEqual(modules.show_module(str(self.source), "trace")["module"]["skills"], ["trace"])


class ComponentTests(unittest.TestCase):
    COMPONENT = {"name": "rules", "kind": "rules", "paths": ["templates/project-rules.md"], "purpose": "p", "trigger": "t", "io": "i",
                 "dependencies": [], "permissions": [], "failure": "f", "validation": "v", "removal": "r"}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name)
        (self.source / "templates").mkdir()
        (self.source / "templates/project-rules.md").write_text("rules\n", encoding="utf-8")

    def basic(self, **fields):
        write_module(self.source, "basic", summary="core", default=True, rules="templates/project-rules.md", **fields)

    def test_components_are_validated_and_listed(self):
        self.basic(components=[self.COMPONENT])
        registry = modules.load(self.source)
        self.assertEqual(registry["basic"]["components"][0]["name"], "rules")
        self.assertEqual(modules.show_module(str(self.source), "basic")["module"]["components"][0]["kind"], "rules")
        broken = [dict(self.COMPONENT, kind="magic"), dict(self.COMPONENT, purpose=""), dict(self.COMPONENT, permissions=["root"]),
                  dict(self.COMPONENT, paths=["../x"]),
                  {key: value for key, value in self.COMPONENT.items() if key != "removal"}, dict(self.COMPONENT, extra=1)]
        for component in broken:
            with self.subTest(component=component):
                self.basic(components=[component])
                with self.assertRaises(AgfError):
                    modules.load(self.source)

    def test_missing_component_paths_are_for_audit_not_install(self):
        self.basic(components=[dict(self.COMPONENT, paths=["templates/absent.md"])])
        registry = modules.load(self.source)
        self.assertTrue(modules.missing_component_paths(self.source, registry))

    def test_component_names_are_unique_across_modules(self):
        self.basic(components=[self.COMPONENT])
        write_module(self.source, "other", summary="x", components=[self.COMPONENT])
        with self.assertRaises(AgfError) as caught:
            modules.load(self.source)
        self.assertIn("rules", str(caught.exception))

    def test_the_roadmap_counts_modules_and_skills_right(self):
        # 2026-12-23: it still said 17 and 11 after skills had been retired twice.
        registry, skills = modules.load(SOURCE), len(list((SOURCE / "skills").glob("*/SKILL.md")))
        self.assertIn(f"| {len(registry)} 個模組、{skills} 個 skill，", (SOURCE / "docs/roadmap.md").read_text(encoding="utf-8"))
        self.assertIn(f"| {len(registry)} modules and {skills} skills,", (SOURCE / "docs/en/roadmap.md").read_text(encoding="utf-8"))

    def test_framework_scope_modules_are_not_installable(self):
        self.basic()
        write_module(self.source, "maintainer", summary="framework only", scope="framework")
        registry = modules.load(self.source)
        self.assertEqual(registry["maintainer"]["scope"], "framework")
        self.assertFalse(registry["maintainer"]["default"])
        write_module(self.source, "maintainer", summary="framework only", scope="elsewhere")
        with self.assertRaises(AgfError):
            modules.load(self.source)

    def test_the_framework_lists_every_component_once(self):
        registry = modules.load(SOURCE)
        names = [item["name"] for module in registry.values() for item in module["components"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(modules.uncovered(SOURCE, registry), [], "every skill, guide, CLI module, adapter, hook and workflow has a component")


class TriggerCaseTests(unittest.TestCase):
    RETIRED = ("write-plan", "receive-review", "isolate-work", "delegate-work", "debug-root-cause",  # 2026-12-18
               "test-first", "finish-branch", "write-skill", "design-ui", "humanize-text",  # 2026-12-23: no better than no skill
               "trace-code", "review-change", "read-research", "guide-learning")  # 2026-12-23, measured the same day

    def test_every_skill_has_a_case_where_it_should_be_used(self):
        scenarios = json.loads((SOURCE / "evals/scenarios.json").read_text(encoding="utf-8"))["scenarios"]
        positive = {item["expected_skill_if_available"] for item in scenarios}
        skills = {path.parent.name for path in (SOURCE / "skills").glob("*/SKILL.md")}
        self.assertEqual(sorted(skills - positive - {"align-with-me"}), [], "align-with-me is only called by the user")
        for item in scenarios:
            for skill in item.get("negative_for", []):
                self.assertNotEqual(item["expected_skill_if_available"], skill, item["id"])

    def test_a_retired_skill_is_gone_where_a_reader_or_a_program_looks_for_it(self):
        data = json.loads((SOURCE / "evals/scenarios.json").read_text(encoding="utf-8"))
        named = set(data["skill_policy"]["candidates"])
        for item in data["scenarios"]:
            named |= {item["expected_skill_if_available"], *item.get("negative_for", [])}
        named |= set(modules.skill_owners(modules.load(SOURCE)))
        named |= {path.parent.name for path in (SOURCE / "skills").glob("*/SKILL.md")}
        self.assertEqual(sorted(named & set(self.RETIRED)), [])
        for name in ("README.md", "README.en.md", "templates/project-rules.md"):
            text = (SOURCE / name).read_text(encoding="utf-8")
            self.assertEqual([skill for skill in self.RETIRED if skill in text], [], name)

    def test_removing_a_worktree_first_lists_what_git_ignores(self):
        # 2026-12-13: removing worktrees took git-ignored files with them, and nothing listed them first; Superpowers 7.1.0
        # (2026-12-11) saw the same in 24 of 24 runs. The step was in finish-branch until 2026-12-23.
        for name in ("docs/delivery.md", "docs/en/delivery.md"):
            self.assertIn("status --short --ignored", (SOURCE / name).read_text(encoding="utf-8"), name)


class AuditModuleTests(unittest.TestCase):
    def test_audit_reports_a_skill_without_a_module(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("trace", "orphan"):
                (root / "skills" / name).mkdir(parents=True)
                (root / "skills" / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: Do {name}\n---\nBody.\n", encoding="utf-8")
            (root / "templates").mkdir()
            (root / "templates/project-rules.md").write_text("rules\n", encoding="utf-8")
            write_module(root, "basic", summary="core", default=True, rules="templates/project-rules.md")
            write_module(root, "trace", skills=["trace"])
            result = audit(root)
            self.assertTrue(any("orphan" in error and "module" in error for error in result["errors"]), result["errors"])

    def test_audit_reports_missing_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "skills/trace").mkdir(parents=True)
            (root / "skills/trace/SKILL.md").write_text("---\nname: trace\ndescription: Do trace\n---\nBody.\n", encoding="utf-8")
            (root / "templates").mkdir()
            (root / "templates/project-rules.md").write_text("rules\n", encoding="utf-8")
            write_module(root, "basic", summary="core", default=True, rules="templates/project-rules.md")
            write_module(root, "trace", skills=["trace"], evidence=["studies/absent.md"])
            result = audit(root)
            self.assertTrue(any("studies/absent.md" in error for error in result["errors"]), result["errors"])

    def test_the_framework_audit_passes_with_modules(self):
        result = audit(SOURCE)
        self.assertFalse([error for error in result["errors"] if "module" in error], result["errors"])



class DescriptionTests(unittest.TestCase):
    def test_a_block_scalar_description_is_read_as_text(self):
        # Phase 4 review, L7: the module summary read the "> " marker instead of the description.
        from agf import modules
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "SKILL.md"
            path.write_text("---\nname: demo\ndescription: >-\n  Do the demo\n  task.\n---\nBody.\n", encoding="utf-8")
            self.assertEqual(modules._description(path), "Do the demo task.")


if __name__ == "__main__":
    unittest.main()

import argparse
import json
import os
import shutil
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
from unittest.mock import patch

from agf import manage, steps
from agf.common import AgfError
from tests.support import GUIDES, write_module, write_modules
from tests.third_party_support import Registry, git, make_checkout, scanners_ran, skillspector_skipped, trial_clean
from agf import backup, gate, thirdparty
from tests.support import isolate_user_settings


class ProjectTests(unittest.TestCase):
    def setUp(self):
        isolate_user_settings(self)
        self.tmp = tempfile.TemporaryDirectory(prefix=".agf-manage-test-", dir=manage.SOURCE)
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.source = base / "source"
        self.root = base / "專案 with spaces & $"
        self.root.mkdir()
        skill = self.source / "skills" / "trace"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: trace\ndescription: Trace a repository\n---\nRead evidence.\n", encoding="utf-8")
        (self.source / "templates").mkdir()
        (self.source / "templates" / "project-rules.md").write_text("Keep task scope.\n", encoding="utf-8")
        (self.source / "scripts").mkdir()
        (self.source / "scripts/agf.py").write_text("print('fixture tools')\n", encoding="utf-8")
        (self.source / "docs").mkdir()
        for name in GUIDES:
            (self.source / "docs" / name).write_text(f"Fixture guide: {name}\n", encoding="utf-8")
        write_modules(self.source, ["trace"])
        (self.source / "profiles/owner.json").write_text('{"version": 1}\n', encoding="utf-8")

    def run_project(self, operation="plan", apply=False, hosts=None, skills=None, tools="copy", data_mode=None):
        return manage.project(argparse.Namespace(operation=operation, target=str(self.root), source=str(self.source), host=hosts,
                                                 skill=["trace"] if skills is None else skills, tools=tools, apply=apply, data_mode=data_mode))

    def test_plan_is_read_only_and_uses_opencode_by_default(self):
        result = self.run_project()
        self.assertTrue(result["ready"])
        self.assertEqual(result["hosts"], ["opencode"])
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertFalse(result["applied"])

    def preview(self, **fields):
        values = dict(operation="plan", target=str(self.root), source=str(self.source), host=None, skill=["trace"], tools="copy", apply=False,
                      data_mode=None, ai_traces=None, module=None, accept_warn=None)
        values.update(fields)
        return manage.project(argparse.Namespace(**values))

    @unittest.skipUnless(shutil.which("git"), "Git")
    def test_the_preview_names_what_it_writes_outside_the_managed_files(self):
        # 2026-12-15 outside review: the scope said no hooks are installed, and install wrote a commit-msg hook.
        subprocess.run(["git", "-C", str(self.root), "init", "-q"], check=True)
        result = self.preview()
        written = " ".join(result["outside_managed_files"]).replace("\\", "/")  # Windows shows its own separators
        for part in (".git/info/exclude", "commit-msg", "--keep-ai-traces"):
            self.assertIn(part, written)
        self.assertNotIn("No external dependencies, hooks", result["scope"])
        self.assertFalse((self.root / ".git/hooks/commit-msg").exists(), "a preview writes nothing")
        self.assertEqual(self.preview(ai_traces="keep")["outside_managed_files"], [])

    def test_a_new_install_says_what_agf_ask_may_send(self):
        write_module(self.source, "model-routing", summary="fixture routing", option="--data-mode", requires=["basic"], permissions=["network"])
        notices = " ".join(self.preview()["notices"])
        self.assertIn("--data-mode commercial", notices)
        self.assertNotIn("--data-mode commercial", " ".join(self.preview(data_mode="commercial")["notices"]))

    def test_a_module_with_nothing_to_install_says_so(self):
        write_module(self.source, "app-web", summary="fixture place", components=[])
        result = self.preview(module=["app-web"])
        self.assertIn("app-web has nothing to install", " ".join(result["notices"]))

    def test_a_commercial_project_is_reminded_of_every_licence(self):
        # The user, 2026-12-15: MPL-2.0 and CC0 join the default list, but in a commercial product every licence
        # (the permissive ones too) is pointed out before third-party material is used.
        self.run_project("install", True, data_mode="commercial")
        rules = (self.root / ".agf/managed/project-rules.md").read_text(encoding="utf-8")
        line = next(item for item in rules.splitlines() if "商用產品" in item and "授權" in item)
        for name in ("MIT", "Apache-2.0", "MPL-2.0", "GPL", "AGPL", "CC0"):
            self.assertIn(name, line)
        self.run_project("update", True, data_mode="personal")
        self.assertNotIn("商用產品", (self.root / ".agf/managed/project-rules.md").read_text(encoding="utf-8"))

    def test_the_users_own_rules_are_added_at_the_end(self):
        # 2026-12-15: the owner's habits left the public rules for the owner's own profile; install brings them back for that user.
        profile = Path(self.tmp.name) / "user-profile.json"
        profile.write_text(json.dumps({"version": 1, "rules": ["用台灣繁體中文回答", "給使用者的命令要能直接貼上"]}, ensure_ascii=False), encoding="utf-8")
        with patch("agf.profiles.user_path", return_value=profile):
            result = self.run_project("install", True)
        rules = (self.root / ".agf/managed/project-rules.md").read_text(encoding="utf-8")
        self.assertIn("- 用台灣繁體中文回答\n- 給使用者的命令要能直接貼上\n", rules)
        self.assertIn(str(profile), " ".join(result["notices"]))
        # Codex review 2026-12-15: \r and Unicode line separators also start a new Markdown line, so a rule could add a heading.
        lines = [json.dumps({"version": 1, "rules": [f"ok{brk}# new heading"]}) for brk in ("\r", "\u2028", "\u2029", "\x0b", "\x0c", "\x85")]
        for bad in ['{"version": 1, "rules": "one string"}', '{"version": 1, "rules": [""]}', '{"version": 1, "rules": [3]}',
                    '{"version": 1, "rules": ["tab\\tor bell\\u0007"]}', *lines]:
            with self.subTest(bad=bad):
                profile.write_text(bad, encoding="utf-8")
                with patch("agf.profiles.user_path", return_value=profile), self.assertRaises(AgfError):
                    self.run_project("update", False)

    def test_a_password_among_the_habits_is_not_copied_into_the_project(self):
        key = "gh" + "p_" + "aZ3" * 12  # made up, in two parts so that no scanner takes this file for a leak
        profile = Path(self.tmp.name) / "user-profile.json"
        likes = profile.with_name("likes.md")
        likes.write_text(f"# 喜好\n\n短的句子\nGitHub 用 {key}\n", encoding="utf-8")
        with patch("agf.profiles.user_path", return_value=profile):
            result = self.run_project("install", True)
            self.assertFalse((self.root / ".agf/managed/guides/likes.md").exists())
            told = " ".join(result["notices"])
            self.assertIn("line 4", told)
            self.assertNotIn(key, told)
            likes.write_text("# 喜好\n\n短的句子\n", encoding="utf-8")
            self.run_project("update", True)
            self.assertTrue((self.root / ".agf/managed/guides/likes.md").exists())
            profile.write_text(json.dumps({"version": 1, "rules": ["短的句子", f"GitHub 用 {key}"]}), encoding="utf-8")
            told = " ".join(self.run_project("update", True)["notices"])
            self.assertIn("rule 2 was left out", told)
            self.assertNotIn(key, told)
            self.assertIn("- 短的句子\n", (self.root / ".agf/managed/project-rules.md").read_text(encoding="utf-8"))
            for data in (("password=" + key[-12:]).encode("utf-8-sig"), ("密碼：" + key[-12:]).encode("utf-16")):  # what Windows writes
                likes.write_bytes(data)
                self.assertIn("likes.md was not copied", " ".join(self.run_project("update", True)["notices"]))
                self.assertFalse((self.root / ".agf/managed/guides/likes.md").exists())
        self.assertFalse([path for path in self.root.rglob("*") if path.is_file() and key.encode() in path.read_bytes()])

    def test_a_password_copied_by_an_earlier_version_is_taken_out_and_told(self):
        profile = Path(self.tmp.name) / "user-profile.json"
        profile.with_name("likes.md").write_text("密碼：" + "aZ3" * 4 + "\n", encoding="utf-8")
        with patch("agf.profiles.user_path", return_value=profile):
            with patch("agf.profiles.secret_lines", return_value=[]):
                self.run_project("install", True)
            self.assertTrue((self.root / ".agf/managed/guides/likes.md").exists())
            told = " ".join(self.run_project("update", True)["notices"])
        self.assertFalse((self.root / ".agf/managed/guides/likes.md").exists())
        self.assertIn(".agf/history keeps the earlier copy", told)

    def test_a_project_that_keeps_ai_files_in_git_is_told_its_habits_go_along(self):
        said = {mode: " ".join(self.preview(ai_traces=mode)["notices"]) for mode in ("keep", "exclude")}
        self.assertIn(".agf/profile.json", said["keep"])
        self.assertNotIn(".agf/profile.json", said["exclude"])

    def test_without_a_profile_no_personal_rules_are_added(self):
        with patch("agf.profiles.user_path", return_value=Path(self.tmp.name) / "missing.json"):
            self.run_project("install", True)
        self.assertNotIn("使用者自己的設定", (self.root / ".agf/managed/project-rules.md").read_text(encoding="utf-8"))

    def test_update_without_an_install_names_the_target(self):
        with self.assertRaises(AgfError) as caught:
            self.run_project("update", True)
        self.assertIn(str(self.root.resolve()), str(caught.exception))
        self.assertIn("agf install plan", str(caught.exception))

    def test_the_home_directory_is_not_suggested_as_a_place_to_install(self):
        with patch.object(manage.Path, "home", return_value=self.root.resolve()):
            with self.assertRaises(AgfError) as caught:
                self.run_project("update", True)
            notices = self.run_project("plan")["notices"]
        message = str(caught.exception)
        self.assertIn("home directory", message)
        self.assertIn("--target", message)
        self.assertNotIn("use agf install exact", message)
        self.assertTrue(any("home directory" in notice for notice in notices), notices)
        self.assertFalse((self.root / ".agf").exists())

    def test_install_is_dry_run_without_apply(self):
        self.run_project("install")
        self.assertFalse((self.root / ".agf").exists())

    def test_install_all_hosts_and_status(self):
        result = self.run_project("install", True, list(manage.HOSTS))
        self.assertTrue(result["applied"])
        self.assertEqual((self.root / ".agents/skills/trace/SKILL.md").read_bytes(), (self.root / ".claude/skills/trace/SKILL.md").read_bytes())
        self.assertIn("@AGENTS.md", (self.root / "CLAUDE.md").read_text(encoding="utf-8"))
        self.assertIn("@AGENTS.md", (self.root / "GEMINI.md").read_text(encoding="utf-8"))
        status = self.run_project("status")
        self.assertTrue(status["clean"])
        self.assertGreaterEqual(status["managed_files"], 6)

    def test_preserves_existing_rules_without_claiming_automatic_integration(self):
        original = b"Existing project rules\r\n"
        for name in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
            (self.root / name).write_bytes(original)
        result = self.run_project("install", True, list(manage.HOSTS))
        self.assertEqual(len(result["notices"]), 4)  # the last: this folder's name has a $, which a hook command cannot hold
        self.assertIn("a hook command cannot hold safely", result["notices"][-1])
        for name in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
            self.assertEqual((self.root / name).read_bytes(), original)
        self.run_project("rollback", True)
        self.assertEqual((self.root / "AGENTS.md").read_bytes(), original)

    def taken(self, name):
        """A file of the user's own where the host's second entry file would go, so only the first entry can lead to the rules."""
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("My own notes.\n", encoding="utf-8")

    def test_a_projects_own_entry_files_stay_and_every_host_gets_a_second_one(self):
        # The user, 2026-12-25: connect every AI tool found, and never rewrite what is theirs.
        for name in ("AGENTS.md", "CLAUDE.md"):
            (self.root / name).write_text("Build with make.\n", encoding="utf-8")
        self.run_project("install", True, list(manage.HOSTS))
        for name in ("AGENTS.md", "CLAUDE.md"):
            self.assertEqual((self.root / name).read_text(encoding="utf-8"), "Build with make.\n")
        status = self.run_project("status")
        self.assertEqual((status["warnings"], status["handoff_notices"]), ([], []))
        self.assertEqual({entry["hosts"][0]: entry["path"] for entry in status["rule_entries"]}, {host: door for host, (door, _) in manage.DOORS.items()})
        self.assertEqual((self.root / ".claude/rules/agf.md").read_text(encoding="utf-8"), "@../../.agf/managed/project-rules.md\n")
        for name in ("AGENTS.override.md", ".agents/rules/agf.md", manage.START):
            text = (self.root / name).read_text(encoding="utf-8")
            self.assertIn("project-rules.md", text)
            self.assertIn("HANDOFF.md", text)
        listed = json.loads((self.root / "opencode.json").read_text(encoding="utf-8"))["instructions"]
        self.assertTrue(all((self.root / name).is_file() for name in listed), listed)
        self.assertFalse((self.root / ".opencode").exists(), "OpenCode would download packages into that folder")
        self.run_project("uninstall", True)
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ["AGENTS.md", "CLAUDE.md"])

    def test_the_second_entry_file_goes_when_the_project_points_to_the_rules_itself(self):
        (self.root / "AGENTS.md").write_text("Build with make.\n", encoding="utf-8")
        self.run_project("install", True, ["codex"])
        self.assertTrue((self.root / "AGENTS.override.md").is_file())
        (self.root / "AGENTS.md").write_text(f"Build with make. Read `{manage.RULES}`.\n", encoding="utf-8")
        self.run_project("update", True)
        self.assertFalse((self.root / "AGENTS.override.md").exists())
        self.assertEqual(self.run_project("status")["warnings"], [])

    def test_status_warns_while_an_existing_claude_md_only_mentions_the_rules(self):
        self.taken(".claude/rules/agf.md")
        (self.root / "CLAUDE.md").write_text("Notes. Rules live in `.agf/managed/project-rules.md`.\n", encoding="utf-8")
        result = self.run_project("install", True, ["claude"])
        notice = next(item for item in result["notices"] if item.startswith("Preserved existing CLAUDE.md"))
        self.assertIn("`@.agf/managed/project-rules.md`", notice)
        status = self.run_project("status")
        self.assertEqual(status["rule_entries"], [{"path": "CLAUDE.md", "hosts": ["claude"], "rules": "mentioned"}])
        self.assertEqual(len(status["warnings"]), 1)
        self.assertIn("`@.agf/managed/project-rules.md`", status["warnings"][0])
        self.assertTrue(status["clean"])
        self.assertEqual(status["_exit_code"], 0)

    def test_status_follows_imports_relative_to_the_importing_file(self):
        self.taken(".claude/rules/agf.md")
        (self.root / "CLAUDE.md").write_text("@docs/rules.md\n", encoding="utf-8")
        (self.root / "docs").mkdir()
        (self.root / "docs/rules.md").write_text("Shared rules.\n", encoding="utf-8")
        self.run_project("install", True, ["claude"])
        self.assertEqual(self.run_project("status")["rule_entries"][0]["rules"], "not_found")
        (self.root / "docs/rules.md").write_text("Shared rules.\n@../.agf/managed/project-rules.md\n", encoding="utf-8")
        status = self.run_project("status")
        self.assertEqual(status["rule_entries"][0]["rules"], "imported")
        self.assertEqual(status["warnings"], [])

    def test_imports_inside_code_are_not_imports(self):
        self.taken(".claude/rules/agf.md")
        (self.root / "CLAUDE.md").write_text("```\n@.agf/managed/project-rules.md\n```\nWrite `@.agf/managed/project-rules.md` to import.\nMail admin@example.com.\n", encoding="utf-8")
        self.run_project("install", True, ["claude"])
        self.assertEqual(self.run_project("status")["rule_entries"][0]["rules"], "mentioned")

    def test_dot_claude_entry_counts_for_claude(self):
        (self.root / "CLAUDE.md").write_text("Notes only.\n", encoding="utf-8")
        (self.root / ".claude").mkdir()
        (self.root / ".claude/CLAUDE.md").write_text("@../.agf/managed/project-rules.md\n", encoding="utf-8")
        self.run_project("install", True, ["claude"])
        status = self.run_project("status")
        self.assertEqual(status["rule_entries"], [{"path": ".claude/CLAUDE.md", "hosts": ["claude"], "rules": "imported"}])
        self.assertEqual(status["warnings"], [])

    def test_generated_entries_load_the_rules_for_every_host(self):
        self.run_project("install", True, list(manage.HOSTS))
        status = self.run_project("status")
        self.assertEqual(status["warnings"], [])
        self.assertEqual([(entry["path"], entry["hosts"], entry["rules"]) for entry in status["rule_entries"]],
                         [("AGENTS.md", ["codex", "gemini", "opencode"], "mentioned"), ("CLAUDE.md", ["claude"], "imported")])

    def test_status_warns_when_agents_md_does_not_point_to_the_rules(self):
        self.taken("AGENTS.override.md")
        (self.root / "AGENTS.md").write_text("Project rules only.\n", encoding="utf-8")
        result = self.run_project("install", True, ["codex"])
        self.assertIn("does not mention .agf/managed/project-rules.md", result["notices"][0])
        status = self.run_project("status")
        self.assertEqual(status["rule_entries"], [{"path": "AGENTS.md", "hosts": ["codex"], "rules": "not_found"}])
        self.assertEqual(len(status["warnings"]), 1)
        self.assertEqual(status["_exit_code"], 0)

    def test_import_depth_stops_at_five_hops_like_claude_code(self):
        for hops, expected in ((5, "imported"), (6, "not_found")):
            with self.subTest(hops=hops):
                chain = self.root / f"chain{hops}"
                chain.mkdir()
                (self.root / "CLAUDE.md").write_text(f"@chain{hops}/1.md\n", encoding="utf-8")
                for step in range(1, hops):
                    target = f"{step + 1}.md" if step + 1 < hops else "../.agf/managed/project-rules.md"
                    (chain / f"{step}.md").write_text(f"@{target}\n", encoding="utf-8")
                self.assertEqual(manage._rules_state(self.root, "CLAUDE.md", follow=True), expected)

    def test_unusable_import_tokens_are_skipped(self):
        (self.root / "CLAUDE.md").write_text("@bad\x00name\n@also/../../../../../../../../nowhere\n", encoding="utf-8")
        self.assertEqual(manage._rules_state(self.root, "CLAUDE.md", follow=True), "not_found")

    def test_status_notes_a_parent_directory_with_its_own_claude_code_files(self):
        # S8 and S10 started sessions one level up; the project's skills and deny rules did not load.
        self.run_project("install", True, ["claude"])
        parent = self.root.parent
        (parent / ".claude").mkdir()
        (parent / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
        status = self.run_project("status")
        mine = [item for item in status["parent_claude_dirs"] if item["path"] == str(parent)]
        self.assertEqual(mine, [{"path": str(parent), "files": [".claude/settings.json"]}])
        self.assertTrue(any(str(parent) in notice and "Start Claude Code from" in notice for notice in status["launch_notices"]))
        self.assertEqual(status["warnings"], [], "a notice, not a warning: the project itself is fine")
        shutil.rmtree(parent / ".claude")
        self.assertFalse([item for item in self.run_project("status")["parent_claude_dirs"] if item["path"] == str(parent)])

    def test_status_notes_push_rules_without_a_guard(self):
        # Raft S17 close-out 2026-12-06: a Bash(git push:*) rule alone is passed by `git -C . push`; with the guard it does no
        # harm, because a granted push runs inside agf safe push.
        home = self.root.parent / "home"
        (home / ".claude").mkdir(parents=True)
        self.run_project("install", True, ["claude"])
        settings = self.root / ".claude" / "settings.json"
        settings.parent.mkdir(exist_ok=True)
        guard = {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 /x/claude-guard-hook.py /x/g.json"}]}]}

        def notices(data, start=None):
            settings.write_text(json.dumps(data), encoding="utf-8")
            with patch.dict(os.environ, {"HOME": str(home), "USERPROFILE": str(home)}), \
                    patch.object(manage.grants, "MANAGED_SETTINGS", home / "managed.json"):
                # the temporary folder may sit below a real workspace with its own settings: only this project's count
                return [notice for notice in self.run_project("status")["launch_notices"]
                        if "git push" in notice and f"Sessions started in {start or self.root} " in notice]

        alone = notices({"permissions": {"deny": ["Bash(git push:*)", "Bash(gh pr create:*)"]}})
        self.assertEqual(len(alone), 1)
        self.assertIn("`git -C . push` passes it", alone[0])
        self.assertEqual(notices({"permissions": {"deny": ["Bash(git push:*)"]}, "hooks": guard}), [])
        # a user-level rule binds every start directory, so each one without the guard says so (review 2026-12-06)
        (home / ".claude" / "settings.json").write_text(json.dumps({"permissions": {"deny": ["Bash(git push:*)"]}}), encoding="utf-8")
        parent = self.root.parent
        (parent / ".claude").mkdir(exist_ok=True)
        (parent / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
        self.assertEqual(len(notices({}, start=self.root)), 1)
        self.assertEqual(len(notices({}, start=parent)), 1)

    def test_status_without_installation_has_no_rule_entries(self):
        status = self.run_project("status")
        self.assertEqual((status["rule_entries"], status["warnings"]), ([], []))

    def test_existing_unmanaged_skill_is_not_overwritten_even_if_identical(self):
        path = self.root / ".agents/skills/trace/SKILL.md"
        path.parent.mkdir(parents=True)
        original = (self.source / "skills/trace/SKILL.md").read_bytes()
        path.write_bytes(original)
        self.assertFalse(self.run_project()["ready"])
        with self.assertRaises(AgfError):
            self.run_project("install", True)
        self.assertEqual(path.read_bytes(), original)
        self.assertFalse((self.root / ".agf").exists())

    def test_update_and_rollback_restore_actual_previous_bytes(self):
        self.run_project("install", True)
        first = (self.root / ".agents/skills/trace/SKILL.md").read_bytes()
        (self.source / "skills/trace/SKILL.md").write_bytes(first + b"New instructions.\r\n")
        self.run_project("update", True)
        self.assertNotEqual((self.root / ".agents/skills/trace/SKILL.md").read_bytes(), first)
        dry = self.run_project("rollback")
        self.assertTrue(dry["ready"])
        self.assertFalse(dry["applied"])
        self.run_project("rollback", True)
        self.assertEqual((self.root / ".agents/skills/trace/SKILL.md").read_bytes(), first)
        self.assertTrue(self.run_project("status")["clean"])
        self.run_project("rollback", True)
        self.assertFalse((self.root / ".agf/manifest.json").exists())

    def test_drift_blocks_both_update_and_rollback(self):
        self.run_project("install", True)
        path = self.root / ".agents/skills/trace/SKILL.md"
        path.write_text("Local work", encoding="utf-8")
        self.assertFalse(self.run_project("status")["clean"])
        for operation in ("update", "rollback"):
            self.assertFalse(self.run_project(operation)["ready"])
            with self.assertRaises(AgfError):
                self.run_project(operation, True)
        self.assertEqual(path.read_text(encoding="utf-8"), "Local work")

    def test_initial_rollback_preserves_unmanaged_contents(self):
        self.run_project("install", True)
        other = self.root / ".agents/skills/personal.txt"
        other.write_text("my content", encoding="utf-8")
        self.run_project("rollback", True)
        self.assertEqual(other.read_text(encoding="utf-8"), "my content")
        self.assertFalse((self.root / ".agents/skills/trace/SKILL.md").exists())

    def test_removed_managed_file_reappearing_blocks_rollback(self):
        self.run_project("install", True, ["claude"])
        self.run_project("update", True, ["opencode"])
        path = self.root / "CLAUDE.md"
        path.write_text("new local rules", encoding="utf-8")
        self.assertFalse(self.run_project("rollback")["ready"])
        with self.assertRaises(AgfError):
            self.run_project("rollback", True)
        self.assertEqual(path.read_text(encoding="utf-8"), "new local rules")

    def test_idempotent_update_does_not_create_another_transaction(self):
        first = self.run_project("install", True)
        result = self.run_project("update", True)
        self.assertTrue(result["unchanged"])
        manifest = json.loads((self.root / ".agf/manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["transaction"], first["transaction"])

    def test_manifest_cannot_escape_target(self):
        self.run_project("install", True)
        path = self.root / ".agf/manifest.json"
        value = json.loads(path.read_text(encoding="utf-8"))
        value["files"][".agents/skills/../../outside.txt"] = {"sha256": "0" * 64}
        path.write_text(json.dumps(value), encoding="utf-8")
        with self.assertRaises(AgfError):
            self.run_project("status")

    def test_failed_update_restores_previous_managed_contents(self):
        self.run_project("install", True)
        before = (self.root / ".agents/skills/trace/SKILL.md").read_bytes()
        (self.source / "skills/trace/SKILL.md").write_bytes(before + b"change")
        original = manage._replace_bytes
        failed = False

        def fail_once(path, data):
            nonlocal failed
            if path.name == "manifest.json" and not failed:
                failed = True
                raise OSError("simulated disk failure")
            return original(path, data)

        with patch.object(manage, "_replace_bytes", side_effect=fail_once):
            with self.assertRaises(AgfError):
                self.run_project("update", True)
        self.assertEqual((self.root / ".agents/skills/trace/SKILL.md").read_bytes(), before)
        self.assertTrue(self.run_project("status")["clean"])

    def test_update_preserves_edit_after_preflight(self):
        self.run_project("install", True, tools="shared")
        target = self.root / ".agents/skills/trace/SKILL.md"
        manifest = self.root / ".agf/manifest.json"
        original_manifest = manifest.read_bytes()
        (self.source / "skills/trace/SKILL.md").write_bytes(target.read_bytes() + b" source update")
        original = manage._write_snapshot
        def concurrent_edit(root, path, text):
            if path.parent.name == "history":
                target.write_bytes(b"user edit after preflight")
            return original(root, path, text)
        with patch.object(manage, "_write_snapshot", side_effect=concurrent_edit):
            with self.assertRaisesRegex(AgfError, "changed during operation"):
                self.run_project("update", True, tools="shared")
        self.assertEqual(target.read_bytes(), b"user edit after preflight")
        self.assertEqual(manifest.read_bytes(), original_manifest)

    def test_create_appearing_after_plan_is_preserved(self):
        self.run_project("install", True, skills=[], tools="shared")
        target = self.root / ".agents/skills/trace/SKILL.md"
        original = manage._plan
        def concurrent_create(*args, **kwargs):
            plan = original(*args, **kwargs)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"another process created this")
            return plan
        with patch.object(manage, "_plan", side_effect=concurrent_create):
            with self.assertRaisesRegex(AgfError, "appeared after planning"):
                self.run_project("update", True, tools="shared")
        self.assertEqual(target.read_bytes(), b"another process created this")

    def test_update_preserves_existing_edit_between_plan_and_capture(self):
        self.run_project("install", True, tools="shared")
        target = self.root / ".agents/skills/trace/SKILL.md"
        (self.source / "skills/trace/SKILL.md").write_bytes(target.read_bytes() + b" source update")
        manifest = self.root / ".agf/manifest.json"
        original_manifest = manifest.read_bytes()
        original = manage._plan
        def concurrent_edit(*args, **kwargs):
            plan = original(*args, **kwargs)
            target.write_bytes(b"user edit before capture")
            return plan
        with patch.object(manage, "_plan", side_effect=concurrent_edit):
            with self.assertRaisesRegex(AgfError, "Project changed after planning"):
                self.run_project("update", True, tools="shared")
        self.assertEqual(target.read_bytes(), b"user edit before capture")
        self.assertEqual(manifest.read_bytes(), original_manifest)

    def test_rollback_preserves_edit_between_drift_check_and_capture(self):
        self.run_project("install", True, tools="shared")
        target = self.root / ".agents/skills/trace/SKILL.md"
        (self.source / "skills/trace/SKILL.md").write_bytes(target.read_bytes() + b" updated")
        self.run_project("update", True, tools="shared")
        manifest = self.root / ".agf/manifest.json"
        original_manifest = manifest.read_bytes()
        original = manage.digest
        def concurrent_edit(path):
            result = original(path)
            if path.name == "manifest.json":
                target.write_bytes(b"new user data")
            return result
        with patch.object(manage, "digest", side_effect=concurrent_edit):
            with self.assertRaisesRegex(AgfError, "changed during rollback"):
                self.run_project("rollback", True, tools="shared")
        self.assertEqual(target.read_bytes(), b"new user data")
        self.assertEqual(manifest.read_bytes(), original_manifest)

    def test_recovery_preserves_edit_to_our_prior_write(self):
        self.run_project("install", True, tools="shared")
        first = self.root / ".agents/skills/trace/SKILL.md"
        second = self.root / ".agf/managed/guides/tools.md"
        (self.source / "skills/trace/SKILL.md").write_bytes(first.read_bytes() + b" source update")
        (self.source / "docs/tools.md").write_bytes(second.read_bytes() + b" source update")
        manifest = self.root / ".agf/manifest.json"
        manifest_before = manifest.read_bytes()
        original = manage._write_checked
        def edit_after_first(root, name, expected, data, touched):
            result = original(root, name, expected, data, touched)
            if name == ".agents/skills/trace/SKILL.md" and data and data.endswith(b" source update"):
                first.write_bytes(b"user edit of updated skill")
                second.write_bytes(b"user edit of later guide")
            return result
        with patch.object(manage, "_write_checked", side_effect=edit_after_first):
            with self.assertRaisesRegex(AgfError, "recovery incomplete"):
                self.run_project("update", True, tools="shared")
        self.assertEqual(first.read_bytes(), b"user edit of updated skill")
        self.assertEqual(second.read_bytes(), b"user edit of later guide")
        self.assertEqual(manifest.read_bytes(), manifest_before)
        self.assertTrue(list((self.root / ".agf/history").glob("*.json")))

    def test_rollback_reverts_its_own_write_and_preserves_later_edit(self):
        self.run_project("install", True, tools="shared")
        first = self.root / ".agents/skills/trace/SKILL.md"
        second = self.root / ".agf/managed/guides/tools.md"
        first_before = first.read_bytes()
        (self.source / "skills/trace/SKILL.md").write_bytes(first_before + b" updated")
        (self.source / "docs/tools.md").write_bytes(second.read_bytes() + b" updated")
        self.run_project("update", True, tools="shared")
        updated_first = first.read_bytes()
        manifest = self.root / ".agf/manifest.json"
        manifest_before = manifest.read_bytes()
        original = manage._write_checked
        def edit_after_restore(root, name, expected, data, touched):
            result = original(root, name, expected, data, touched)
            if name == ".agents/skills/trace/SKILL.md" and data == first_before:
                second.write_bytes(b"user edit during rollback")
            return result
        with patch.object(manage, "_write_checked", side_effect=edit_after_restore):
            with self.assertRaisesRegex(AgfError, "changed during operation"):
                self.run_project("rollback", True, tools="shared")
        self.assertEqual(first.read_bytes(), updated_first)
        self.assertEqual(second.read_bytes(), b"user edit during rollback")
        self.assertEqual(manifest.read_bytes(), manifest_before)

    def test_update_does_not_replace_concurrent_manifest(self):
        self.run_project("install", True, tools="shared")
        target = self.root / ".agents/skills/trace/SKILL.md"
        prior = target.read_bytes()
        (self.source / "skills/trace/SKILL.md").write_bytes(prior + b" source update")
        manifest = self.root / ".agf/manifest.json"
        original = manage._write_checked
        def concurrent_manifest(root, name, expected, data, touched):
            if name == manage.MANIFEST:
                manifest.write_bytes(b"another process updated manifest")
            return original(root, name, expected, data, touched)
        with patch.object(manage, "_write_checked", side_effect=concurrent_manifest):
            with self.assertRaisesRegex(AgfError, "changed during operation"):
                self.run_project("update", True, tools="shared")
        self.assertEqual(manifest.read_bytes(), b"another process updated manifest")
        self.assertEqual(target.read_bytes(), prior)

    @unittest.skipUnless(os.name == "posix", "POSIX permission bits only")
    def test_new_state_directory_is_private_without_changing_existing_permissions(self):
        self.run_project("install", True, tools="shared")
        self.assertEqual((self.root / ".agf").stat().st_mode & 0o077, 0)
        other = self.root.parent / (self.root.name + "-existing")
        other.mkdir()
        self.addCleanup(shutil.rmtree, other)
        state = other / ".agf"
        state.mkdir(mode=0o755)
        state.chmod(0o755)
        manage.project(argparse.Namespace(operation="install", target=str(other), source=str(self.source), host=["opencode"], skill=[], tools="shared", apply=True))
        self.assertEqual(state.stat().st_mode & 0o777, 0o755)
        self.assertEqual((state / "history").stat().st_mode & 0o077, 0)
        self.assertEqual((state / "manifest.json").stat().st_mode & 0o077, 0)

    @unittest.skipUnless(os.name == "posix", "POSIX permission bits only")
    def test_existing_public_state_and_history_keep_modes_but_new_files_are_private(self):
        state = self.root / ".agf"
        history = state / "history"
        history.mkdir(parents=True)
        state.chmod(0o755)
        history.chmod(0o755)
        self.run_project("install", True, tools="shared")
        self.assertEqual(state.stat().st_mode & 0o777, 0o755)
        self.assertEqual(history.stat().st_mode & 0o777, 0o755)
        self.assertEqual((state / "manifest.json").stat().st_mode & 0o077, 0)
        for path in (state / "managed").rglob("*"):
            if path.is_file():
                self.assertEqual(path.stat().st_mode & 0o077, 0, str(path))
        snapshots = list(history.glob("*.json"))
        self.assertEqual(len(snapshots), 1)
        self.assertEqual(snapshots[0].stat().st_mode & 0o077, 0)

    def test_snapshot_collision_preserves_existing_file(self):
        history = self.root / ".agf/history"
        history.mkdir(parents=True)
        snapshot = history / "existing.json"
        snapshot.write_bytes(b"other process")
        with self.assertRaises(AgfError):
            manage._write_snapshot(self.root, snapshot, "our snapshot")
        self.assertEqual(snapshot.read_bytes(), b"other process")

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor path only")
    def test_snapshot_fdopen_failure_closes_fd_without_removing_file(self):
        snapshot = self.root / ".agf/history/new.json"
        descriptors = []
        original_open = os.open
        def open_and_record(*args, **kwargs):
            descriptor = original_open(*args, **kwargs)
            descriptors.append(descriptor)
            return descriptor
        with patch.object(manage.os, "open", side_effect=open_and_record), patch.object(manage.os, "fdopen", side_effect=OSError("injected failure")):
            with self.assertRaisesRegex(AgfError, "inspect any partial snapshot"):
                manage._write_snapshot(self.root, snapshot, "payload")
        self.assertEqual(len(descriptors), 1)
        with self.assertRaises(OSError):
            os.fstat(descriptors[0])
        self.assertTrue(snapshot.exists())

    @unittest.skipUnless(os.name == "posix", "POSIX permission bits only")
    def test_replace_writes_private_temporary_file_and_retains_target_mode(self):
        target = self.root / "file.txt"
        target.write_bytes(b"old")
        target.chmod(0o640)
        modes = []
        original = os.fchmod
        def observe_mode(descriptor, mode):
            modes.append((os.fstat(descriptor).st_mode & 0o777, mode))
            return original(descriptor, mode)
        with patch.object(manage.os, "fchmod", side_effect=observe_mode):
            manage._replace_bytes(target, b"new")
        self.assertEqual(modes, [(0o600, 0o640)])
        self.assertEqual(target.stat().st_mode & 0o777, 0o640)
        self.assertEqual(target.read_bytes(), b"new")

    @unittest.skipUnless(os.name == "posix", "POSIX permission bits only")
    def test_update_and_rollback_preserve_private_managed_file_mode(self):
        self.run_project("install", True, tools="shared")
        target = self.root / ".agents/skills/trace/SKILL.md"
        target.chmod(0o600)
        source = self.source / "skills/trace/SKILL.md"
        source.write_bytes(source.read_bytes() + b" update")
        self.run_project("update", True, tools="shared")
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        self.run_project("rollback", True, tools="shared")
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)

    def test_existing_temporary_collision_is_never_deleted(self):
        target = self.root / "file.txt"
        target.write_bytes(b"original")
        fake_id = type("FakeId", (), {"hex": "0" * 32})()
        temporary = target.with_name(target.name + ".agf-" + fake_id.hex + ".tmp")
        temporary.write_bytes(b"other process data")
        with patch.object(manage.uuid, "uuid4", return_value=fake_id):
            with self.assertRaises(FileExistsError):
                manage._replace_bytes(target, b"updated")
        self.assertEqual(temporary.read_bytes(), b"other process data")
        self.assertEqual(target.read_bytes(), b"original")

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor path only")
    def test_fdopen_failure_closes_descriptor_and_preserves_target(self):
        target = self.root / "file.txt"
        target.write_bytes(b"original")
        descriptors = []
        original_open = os.open
        def open_and_record(*args, **kwargs):
            descriptor = original_open(*args, **kwargs)
            descriptors.append(descriptor)
            return descriptor
        with patch.object(manage.os, "open", side_effect=open_and_record), patch.object(manage.os, "fdopen", side_effect=OSError("injected fdopen failure")):
            with self.assertRaisesRegex(OSError, "injected fdopen failure"):
                manage._replace_bytes(target, b"updated")
        self.assertEqual(len(descriptors), 1)
        with self.assertRaises(OSError):
            os.fstat(descriptors[0])
        self.assertEqual(target.read_bytes(), b"original")
        self.assertEqual(list(self.root.glob("file.txt.agf-*.tmp")), [])

    @unittest.skipUnless(os.name == "posix", "Replace an open file only on POSIX")
    def test_failed_temporary_open_preserves_replacement_by_other_process(self):
        target = self.root / "file.txt"
        target.write_bytes(b"original")
        fake_id = type("FakeId", (), {"hex": "1" * 32})()
        temporary = target.with_name(target.name + ".agf-" + fake_id.hex + ".tmp")
        other = self.root / "competitor.txt"
        other.write_bytes(b"other process")
        def replace_then_fail(*args, **kwargs):
            os.replace(other, temporary)
            raise OSError("injected failure")
        with patch.object(manage.uuid, "uuid4", return_value=fake_id), patch.object(manage.os, "fdopen", side_effect=replace_then_fail):
            with self.assertRaises(OSError):
                manage._replace_bytes(target, b"updated")
        self.assertEqual(temporary.read_bytes(), b"other process")
        self.assertEqual(target.read_bytes(), b"original")

    def test_invalid_source_does_not_create_target_files(self):
        (self.source / "skills/trace/SKILL.md").unlink()
        with self.assertRaises(AgfError):
            self.run_project("install", True)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_doctor_does_not_confuse_executable_with_authentication(self):
        with patch.object(manage.shutil, "which", return_value="/fake/tool"):
            result = manage.doctor(argparse.Namespace(host="opencode"))
        self.assertTrue(result["hosts"]["opencode"]["available_on_path"])
        self.assertEqual(result["hosts"]["opencode"]["authentication"], "not_checked")
        self.assertEqual(result["hosts"]["opencode"]["native_integration"], "not_executed")

    def test_doctor_says_which_guard_claude_code_is_missing(self):
        home = self.root / "home"
        (home / ".claude").mkdir(parents=True)
        hook = lambda command: {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": command}]}]}}
        for settings, missing in (({}, ["CC Safety Net is not", "agf guard is not"]), (hook("python3 /x/claude-guard-hook.py"), ["CC Safety Net is not"]),
                                  (hook("node /x/cc-safety-net.js hook --coding-cli"), ["agf guard is not"]),
                                  ({"enabledPlugins": {"cc-safety-net@market": True, "agf-guard@market": False}}, ["agf guard is not"]),
                                  ({"enabledPlugins": {"cc-safety-net@market": True, "agf-guard@market": True}}, []),
                                  ({"enabledPlugins": {"cc-safety-net@market": False}}, ["CC Safety Net is not", "agf guard is not"])):
            (home / ".claude/settings.json").write_text(json.dumps(settings), encoding="utf-8")
            with self.subTest(settings=settings), patch.object(manage.shutil, "which", return_value="/fake/tool"), patch.object(manage.grants.Path, "home", return_value=home), \
                    patch.object(manage.grants, "MANAGED_SETTINGS", home / "none.json"):
                said = manage.doctor(argparse.Namespace(host="claude"))["next_steps"]
            self.assertEqual(len(said), len(missing), said)
            for part, line in zip(missing, said):
                self.assertIn(part, line)

    def test_parser_registers_all_project_operations(self):
        parser = argparse.ArgumentParser()
        manage.register(parser.add_subparsers(required=True))
        args = parser.parse_args(["project", "plan", "--target", str(self.root), "--source", str(self.source), "--host", "claude", "--host", "opencode"])
        self.assertTrue(args.func(args)["ready"])

    def test_targeted_update_preserves_other_installed_skills(self):
        other = self.source / "skills" / "debug"
        other.mkdir()
        (other / "SKILL.md").write_text("Debug version one", encoding="utf-8")
        write_module(self.source, "debug", summary="Debug", skills=["debug"], requires=["basic"])
        self.run_project("install", True, skills=["trace", "debug"])
        (other / "SKILL.md").write_text("Debug version two", encoding="utf-8")
        trace = self.source / "skills/trace/SKILL.md"
        trace.write_text("Trace version two", encoding="utf-8")
        result = self.run_project("update", True, skills=["trace"])
        self.assertEqual(result["refresh_skills"], ["trace"])
        self.assertEqual((self.root / ".agents/skills/debug/SKILL.md").read_text(encoding="utf-8"), "Debug version one")
        self.assertEqual((self.root / ".agents/skills/trace/SKILL.md").read_text(encoding="utf-8"), "Trace version two")

    def test_selective_install_and_unknown_skill(self):
        other = self.source / "skills" / "debug"
        other.mkdir()
        (other / "SKILL.md").write_text("Debug instructions", encoding="utf-8")
        with self.assertRaises(AgfError):
            self.run_project("install", skills=["does-not-exist"])
        self.assertEqual(list(self.root.iterdir()), [])
        self.run_project("install", True, skills=["trace"])
        self.assertTrue((self.root / ".agents/skills/trace/SKILL.md").is_file())
        self.assertFalse((self.root / ".agents/skills/debug").exists())

    def test_added_host_receives_retained_skill_without_refreshing_it(self):
        self.run_project("install", True, hosts=["opencode"], skills=["trace"], tools="shared")
        installed = (self.root / ".agents/skills/trace/SKILL.md").read_bytes()
        (self.source / "skills/trace/SKILL.md").write_text("Newer source, not selected for refresh", encoding="utf-8")
        other = self.source / "skills/debug"
        other.mkdir()
        (other / "SKILL.md").write_text("Debug instructions", encoding="utf-8")
        write_module(self.source, "debug", summary="Debug", skills=["debug"], requires=["basic"])
        self.run_project("update", True, hosts=["opencode", "claude"], skills=["debug"], tools="shared")
        self.assertEqual((self.root / ".claude/skills/trace/SKILL.md").read_bytes(), installed)
        self.assertEqual((self.root / ".agents/skills/trace/SKILL.md").read_bytes(), installed)
        self.assertTrue((self.root / ".claude/skills/debug/SKILL.md").is_file())

    def test_installed_runtime_runs_from_destination_cwd(self):
        shutil.copytree(manage.SOURCE / "agf", self.source / "agf", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"), dirs_exist_ok=True)
        shutil.copytree(manage.SOURCE / "scripts", self.source / "scripts", dirs_exist_ok=True)
        args = argparse.Namespace(operation="install", target=str(self.root), source=str(self.source), host=["opencode"], skill=["trace"], tools="copy", apply=True)
        manage.project(args)
        cli = self.root / ".agf/managed/runtime/scripts/agf.py"
        for command in (["check", "tools", "--host", "opencode"], ["read", "--help"], ["make", "--help"]):
            with self.subTest(command=command):
                process = subprocess.run([sys.executable, str(cli), *command], cwd=self.root, capture_output=True, encoding="utf-8", timeout=30, check=False)
                self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        result = json.loads(subprocess.run([sys.executable, str(cli), "check", "tools"], cwd=self.root, capture_output=True, encoding="utf-8", timeout=30, check=True).stdout)
        self.assertEqual(result["hosts"]["opencode"]["authentication"], "not_checked")
        manifest = json.loads((self.root / ".agf/manifest.json").read_text(encoding="utf-8"))
        self.assertIn(".agf/managed/runtime/agf/cli.py", manifest["files"])
        self.assertNotIn(".agf/managed/runtime/.agf", manifest["files"])

    def test_new_defaults_are_shared_rules_and_guides_without_skills(self):
        parser = argparse.ArgumentParser()
        manage.register(parser.add_subparsers(required=True))
        args = parser.parse_args(["project", "install", "--target", str(self.root), "--source", str(self.source), "--apply"])
        result = args.func(args)
        self.assertEqual(result["tools_mode"], "shared")
        self.assertEqual(result["refresh_skills"], [])
        self.assertEqual(result["available_skills"], ["trace"])
        value = json.loads((self.root / ".agf/manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(value["skills"], [])
        self.assertEqual(len(value["files"]), 2 + len(GUIDES) + 3, "rules, agf-cli.md (S20), guides, AGENTS.md, opencode.json, agf.lock")
        self.assertFalse((self.root / ".agents").exists())
        self.assertFalse((self.root / ".agf/managed/runtime").exists())
        self.assertFalse((self.root / ".agf/managed/profile.example.json").exists())
        self.assertIn(str(self.source / "scripts/agf.py"), (self.root / ".agf/managed/agf-cli.md").read_text(encoding="utf-8"))
        rules = (self.root / ".agf/managed/project-rules.md").read_text(encoding="utf-8")
        self.assertNotIn(str(self.source / "scripts/agf.py"), rules, "the path is read on demand (S20)")
        self.assertIn("`.agf/managed/agf-cli.md`", rules)

    def test_shared_status_reports_missing_tools_even_when_managed_files_are_clean(self):
        self.run_project("install", True, tools="shared")
        (self.source / "scripts/agf.py").unlink()
        result = self.run_project("status")
        self.assertTrue(result["clean"])
        self.assertFalse(result["tools_available"])
        self.assertFalse(result["ready"])
        self.assertEqual(result["_exit_code"], 1)

    def test_foreign_recorded_source_requires_explicit_native_source(self):
        self.run_project("install", True, tools="shared")
        path = self.root / ".agf/manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        # Windows would silently resolve this POSIX path against the current
        # drive/share. Linux must likewise reject an inherited Windows path.
        manifest["source"] = "/" + self.source.as_posix()[len(self.source.anchor):] if sys.platform == "win32" else "C:\\framework"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        before = path.read_bytes()
        args = argparse.Namespace(operation="update", target=str(self.root), source=None, host=None, skill=None, tools=None, apply=True)
        with self.assertRaisesRegex(AgfError, "native absolute path"):
            manage.project(args)
        self.assertEqual(path.read_bytes(), before)
        args.source = str(self.source)
        self.assertTrue(manage.project(args)["applied"])
        self.assertTrue(self.run_project("status")["ready"])

    def test_failed_create_cleans_its_partial_file_but_preserves_user_files(self):
        destination = self.root / ".agf/managed/project-rules.md"
        notes = self.root / "notes.txt"
        notes.write_text("User content", encoding="utf-8")
        class BrokenWrite:
            def __init__(self, stream):
                self.stream = stream
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.stream.close()
            def write(self, data):
                self.stream.write(data[:3])
                raise OSError("Injected write failure after partial creation")
            def fileno(self):
                return self.stream.fileno()

        original_create = manage._open_create
        def open_file(path, private):
            stream = original_create(path, private)
            return BrokenWrite(stream) if path == destination else stream

        with patch.object(manage, "_open_create", side_effect=open_file):
            with self.assertRaises(AgfError):
                self.run_project("install", True, tools="shared")
        self.assertFalse(destination.exists())
        self.assertFalse((self.root / ".agf/manifest.json").exists())
        self.assertEqual(notes.read_text(encoding="utf-8"), "User content")

    @unittest.skipUnless(os.name == "posix", "Replace an open file only on POSIX")
    def test_partial_create_replaced_by_equal_prefix_is_preserved(self):
        destination = self.root / ".agf/managed/project-rules.md"
        original_create = manage._open_create
        observed = []
        class ReplacedWrite:
            def __init__(self, stream):
                self.stream = stream
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.stream.close()
            def fileno(self):
                return self.stream.fileno()
            def write(self, data):
                prefix = data[:3]
                self.stream.write(prefix)
                self.stream.flush()
                other = destination.with_name("other-file")
                other.write_bytes(prefix)
                os.replace(other, destination)
                observed.append(prefix)
                raise OSError("injected failure after another process replaced path")
        def open_file(path, private):
            stream = original_create(path, private)
            return ReplacedWrite(stream) if path == destination else stream
        with patch.object(manage, "_open_create", side_effect=open_file):
            with self.assertRaisesRegex(AgfError, "recovery incomplete"):
                self.run_project("install", True, tools="shared")
        self.assertEqual(destination.read_bytes(), observed[0])
        self.assertFalse((self.root / ".agf/manifest.json").exists())

    def test_mode_switch_is_planned_and_rollback_restores_the_mode(self):
        self.run_project("install", True, tools="shared")
        preview = self.run_project("update", tools="copy")
        self.assertEqual(preview["previous_tools_mode"], "shared")
        self.assertTrue(any(item["path"].startswith(".agf/managed/runtime/") for item in preview["operations"]))
        self.assertFalse((self.root / ".agf/managed/runtime/scripts/agf.py").exists())
        self.run_project("update", True, tools="copy")
        self.assertTrue((self.root / ".agf/managed/runtime/scripts/agf.py").is_file())
        self.run_project("rollback", True)
        self.assertEqual(self.run_project("status")["tools_mode"], "shared")
        self.assertFalse((self.root / ".agf/managed/runtime/scripts/agf.py").is_file())

    def use_real_rules(self):
        shutil.copyfile(manage.SOURCE / "templates/project-rules.md", self.source / "templates/project-rules.md")
        return self.root / ".agf/managed/project-rules.md"

    def test_the_real_template_has_one_skill_rule_to_make_conditional(self):
        lines = (manage.SOURCE / "templates/project-rules.md").read_text(encoding="utf-8").splitlines()
        self.assertEqual(sum(line.startswith("- **skill。**") for line in lines), 1)

    def test_the_skill_rule_follows_the_skills_that_end_up_installed(self):
        rules = self.use_real_rules()
        present = lambda: "**skill。**" in rules.read_text(encoding="utf-8")
        self.run_project("install", True, skills=[])
        self.assertFalse(present())
        for kept in ("**對齊。**", "**驗證。**", "**Git 與授權。**"):
            self.assertIn(kept, rules.read_text(encoding="utf-8"))
        self.run_project("update", True, skills=["trace"])
        self.assertTrue(present())
        self.run_project("rollback", True)
        self.assertFalse(present())

    def test_an_update_that_preserves_skills_keeps_the_skill_rule(self):
        rules = self.use_real_rules()
        self.run_project("install", True, skills=["trace"])
        self.run_project("update", True, skills=[])  # nothing refreshed, trace stays installed
        self.assertTrue((self.root / ".agents/skills/trace/SKILL.md").is_file())
        self.assertIn("**skill。**", rules.read_text(encoding="utf-8"))
        shutil.rmtree(self.source / "skills/trace")
        shutil.rmtree(self.source / "modules/trace")
        (self.source / "skills").mkdir(exist_ok=True)
        self.run_project("update", True, skills=[])
        self.assertFalse((self.root / ".agents/skills/trace/SKILL.md").exists())
        self.assertNotIn("**skill。**", rules.read_text(encoding="utf-8"))

    def test_the_cli_note_follows_the_tools_mode_and_never_overwrites_a_users_file(self):
        note = self.root / ".agf/managed/agf-cli.md"
        note.parent.mkdir(parents=True)
        note.write_text("mine", encoding="utf-8")
        with self.assertRaises(AgfError):
            self.run_project("install", True)
        self.assertEqual(note.read_text(encoding="utf-8"), "mine")
        note.unlink()
        self.run_project("install", True, tools="shared")
        self.assertIn("`shared`", note.read_text(encoding="utf-8"))
        self.run_project("update", True, tools="copy")
        self.assertIn(".agf/managed/runtime/scripts/agf.py", note.read_text(encoding="utf-8"))
        self.run_project("rollback", True)
        self.assertIn("`shared`", note.read_text(encoding="utf-8"))

    def test_decisions_for_later_work_are_written_down_where_the_next_session_looks(self):
        # S22: told in chat and answered with "noted", they were gone in 9 of 12 new sessions.
        read = lambda name: (manage.SOURCE / name).read_text(encoding="utf-8")
        rules = read("templates/project-rules.md")
        self.assertEqual(sum(line.startswith("- **之後才做的決定。**") for line in rules.splitlines()), 1)
        self.assertIn("`.ai/HANDOFF.md`", rules)
        # Second change: open questions written down for later made the next session stop (7 of 18).
        self.assertIn("當下就問", rules)
        self.assertIn("照已定的做", rules)
        # Third change: details left open were asked again at the start of the next session (T report).
        self.assertIn("附上建議做法", rules)
        self.assertIn("不算開始時要問的事", rules)
        self.assertIn(".ai/HANDOFF.md", steps.PLACES, "the hook looks where the rule writes")
        for name in ("docs/practices.md", "docs/workflow.md"):
            self.assertIn("之後才要做的決定", read(name), name)

    def test_a_to_do_list_is_checked_before_it_becomes_a_plan(self):
        # 2026-12-12: an item finished 24 days earlier was offered to the user again.
        for name in ("docs/practices.md",):  # write-plan carried it too until its retirement on 2026-12-18
            text = (manage.SOURCE / name).read_text(encoding="utf-8")
            self.assertRegex(text, "每一項先(用|查)程式、測試或 git 紀錄", name)

    def test_a_check_that_passes_the_first_time_is_tried_on_a_planted_error(self):
        # shm_ipc Phase 7: 32 new cases passed at once; with a planted error 12 of 16 still did.
        text = (manage.SOURCE / "docs/practices.md").read_text(encoding="utf-8")
        rule = next(line for line in text.splitlines() if line.startswith("- **測試通過，還要證明它抓得到錯。**"))  # in test-first until 2026-12-23
        for part in ("副本", "仍然通過", "重試", "次數", "再多一次就拒絕"):
            self.assertIn(part, rule)

    def test_steps_for_the_user_quote_the_screen_of_the_installed_version(self):
        # 2026-12-13: a step named a hook by a label from our own settings; the screen never shows it.
        text = (manage.SOURCE / "docs/practices.md").read_text(encoding="utf-8")
        rule = next(line for line in text.splitlines() if line.startswith("- **給使用者的操作步驟。**"))
        for part in ("裝的是哪一版", "照抄", "已經做過", "直接問工具", "不讀憑證檔", "日期"):
            self.assertIn(part, rule)

    def test_saying_that_others_can_build_it_takes_an_empty_system(self):
        # 2026-12-14: three packages were missing from a list; the author's machine had them all.
        text = (manage.SOURCE / "docs/practices.md").read_text(encoding="utf-8")
        rule = next(line for line in text.splitlines() if line.startswith("- **說別人也能建置之前。**"))
        for part in ("空的容器", "套件清單", "重新 clone 不算", "最低版本", "容器的限制"):
            self.assertIn(part, rule)

    def test_a_false_positive_in_the_push_scan_has_narrow_steps(self):
        text = (manage.SOURCE / "docs/details/delivery.md").read_text(encoding="utf-8")
        rule = text[text.index("## 推送被掃描擋下來"):].split("\n## ")[0]
        for part in ("證明", "再問你", ".gitleaksignore", "假金鑰", "不放行整個檔案或規則"):
            self.assertIn(part, rule)

    def test_the_resident_rules_hold_only_what_was_shown_to_help_and_what_protects(self):
        # S22: asking first and writing decisions down were the two that helped; "改程式、用工具" sent 62 of 66 sessions to practices.md.
        # 2026-12-25, the user: keep only the necessary; the rest went to the pack for other models.
        rules = (manage.SOURCE / "templates/project-rules.md").read_text(encoding="utf-8")
        self.assertLess(len(rules.encode("utf-8")), 3700)
        for kept in ("**對齊。**", "**之後才做的決定。**", "**使用者的習慣。**", "**驗證。**", "**Git 與授權。**", "agf limits run", "特別權限"):
            self.assertIn(kept, rules)
        self.assertNotIn("practices.md", rules)
        other = (manage.SOURCE / "docs/packs/other-models.md").read_text(encoding="utf-8")
        for moved in ("執行結果和目前的原始碼為準", "先用已有的工具", "輸出被截斷"):
            self.assertIn(moved, other)

    def test_the_writing_guide_is_short_and_the_rewriting_rule_stands_alone(self):
        # A rule buried mid-paragraph scored lower on fidelity (S19, S21). The user, 2026-12-25: one short guide with two subjects.
        text = (manage.SOURCE / "docs/writing.md").read_text(encoding="utf-8")
        self.assertEqual(sum(line.startswith("- 改寫別人的稿子") for line in text.splitlines()), 1)
        self.assertEqual([line for line in text.splitlines() if line.startswith("## ")], ["## 不亂加內容", "## 從情境開始，用白話"])
        self.assertLess(len(text), 1000)

    def test_deployed_text_points_at_the_cli_note_for_the_path(self):
        for name in ("docs/tools.md", "docs/cli.md", "templates/diagrams/README.md"):
            text = (manage.SOURCE / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"規則所列|規則中的有效路徑|入口(依|以)專案規則|專案規則(的 CLI|指定的 CLI|替換)|project-rules\.md` 的 CLI", name)
            self.assertIn("agf-cli.md", text, name)

    def test_legacy_manifest_without_mode_keeps_copy_behavior(self):
        self.run_project("install", True, tools="copy")
        path = self.root / ".agf/manifest.json"
        value = json.loads(path.read_text(encoding="utf-8"))
        del value["tools_mode"]
        path.write_text(json.dumps(value), encoding="utf-8")
        self.assertEqual(self.run_project("status")["tools_mode"], "copy")
        result = self.run_project("update", True, tools=None)
        self.assertEqual(result["tools_mode"], "copy")
        self.assertTrue((self.root / ".agf/managed/runtime/scripts/agf.py").is_file())

    def test_retired_skill_requires_apply_and_can_be_restored(self):
        self.run_project("install", True, tools="shared")
        target = self.root / ".agents/skills/trace/SKILL.md"
        original = target.read_bytes()
        (self.source / "skills/trace/SKILL.md").unlink()
        shutil.rmtree(self.source / "modules/trace")  # retiring a skill removes its module too (agf check package)
        args = argparse.Namespace(operation="update", target=str(self.root), source=None, host=None, skill=None, tools=None, apply=False)
        preview = manage.project(args)
        self.assertEqual([item["action"] for item in preview["operations"] if item["path"].endswith("trace/SKILL.md")], ["retire"])
        self.assertEqual(target.read_bytes(), original)
        args.apply = True
        manage.project(args)
        self.assertFalse(target.exists())
        self.assertEqual(self.run_project("status")["skills"], [])
        self.run_project("rollback", True)
        self.assertEqual(target.read_bytes(), original)

    def test_empty_selection_does_not_install_new_skills_after_retirement(self):
        self.run_project("install", True, skills=[], tools="shared")
        args = argparse.Namespace(operation="update", target=str(self.root), source=None, host=None, skill=None, tools=None, apply=True)
        manage.project(args)
        self.assertEqual(self.run_project("status")["skills"], [])
        self.assertFalse((self.root / ".agents").exists())

    def test_drift_blocks_retirement(self):
        self.run_project("install", True)
        target = self.root / ".agents/skills/trace/SKILL.md"
        target.write_text("local edit", encoding="utf-8")
        (self.source / "skills/trace/SKILL.md").unlink()
        shutil.rmtree(self.source / "modules/trace")
        with self.assertRaises(AgfError):
            manage.project(argparse.Namespace(operation="update", target=str(self.root), source=None, host=None, skill=None, tools=None, apply=True))
        self.assertEqual(target.read_text(encoding="utf-8"), "local edit")


    # Phase 2: schema 2, modules, lock, policy, events.

    def manifest(self):
        return json.loads((self.root / ".agf/manifest.json").read_text(encoding="utf-8"))

    def agf_tree(self):
        """Every file under .agf/ except history, with its bytes; directories too."""
        base = self.root / ".agf"
        tree = {}
        for path in sorted(base.rglob("*")):
            relative = path.relative_to(base).as_posix()
            if relative == "history" or relative.startswith("history/"):
                continue
            tree[relative] = path.read_bytes() if path.is_file() else "<dir>"
        return tree

    def downgrade_to_schema_1(self):
        """Rewrite a fresh install the way 0.2.0 recorded it: schema 1, no lock, source_root per file,
        and a schema-1 snapshot for that transaction."""
        value = self.manifest()
        (self.root / manage.LOCK).unlink()
        files = {name: {"sha256": entry["sha256"], "source": entry["source"], "source_root": str(self.source)}
                 for name, entry in value["files"].items() if name != manage.LOCK}
        legacy = {"version": 1, "source": value["source"], "hosts": value["hosts"], "tools_mode": value["tools_mode"],
                  "ai_traces": value["ai_traces"], "skills": value["skills"], "transaction": value["transaction"],
                  "source_fingerprint": value["source_fingerprint"], "files": files}
        data = manage.json_text(legacy).encode("utf-8")
        (self.root / ".agf/manifest.json").write_bytes(data)
        snapshot = {"version": 1, "before_manifest": None, "before_files": {name: None for name in files},
                    "after_files": {name: entry["sha256"] for name, entry in files.items()},
                    "after_manifest_sha256": manage._sha(data)}
        (self.root / f".agf/history/{value['transaction']}.json").write_text(manage.json_text(snapshot), encoding="utf-8")
        return legacy

    def test_schema_2_records_modules_and_keeps_the_source_for_deployed_hooks(self):
        self.run_project("install", True, ["claude"])
        value = self.manifest()
        self.assertEqual(value["version"], 2)
        self.assertEqual(value["modules"], ["basic", "no-ai-traces", "trace"])
        self.assertEqual(value["source"], str(self.source.resolve()), "templates/git-hook.py and the OpenCode plugin read it")
        self.assertTrue(all(set(entry) == {"sha256", "source"} for entry in value["files"].values()))
        self.assertIn(manage.LOCK, value["files"])

    def test_the_lock_has_module_hashes_and_no_machine_paths(self):
        self.run_project("install", True, tools="shared")
        text = (self.root / manage.LOCK).read_text(encoding="utf-8")
        lock = json.loads(text)
        self.assertEqual(lock["lock_version"], 1)
        self.assertEqual(sorted(lock["modules"]), ["basic", "no-ai-traces", "trace"])
        self.assertNotIn(str(self.source), text)
        self.assertNotIn(str(self.root), text)
        # A second machine with the framework elsewhere gets the same lock.
        other_source = Path(self.tmp.name) / "elsewhere" / "framework"
        shutil.copytree(self.source, other_source)
        other_root = Path(self.tmp.name) / "other project"
        other_root.mkdir()
        manage.project(argparse.Namespace(operation="install", target=str(other_root), source=str(other_source), host=None,
                                          skill=["trace"], tools="shared", apply=True))
        self.assertEqual((other_root / manage.LOCK).read_bytes(), text.encode("utf-8"))
        self.assertNotEqual((other_root / manage.CLI_NOTE).read_bytes(), (self.root / manage.CLI_NOTE).read_bytes())

    def test_an_edited_lock_is_drift(self):
        self.run_project("install", True)
        lock = self.root / manage.LOCK
        lock.write_text(lock.read_text(encoding="utf-8").replace("basic", "basik"), encoding="utf-8")
        status = self.run_project("status")
        self.assertEqual([item["path"] for item in status["drift"]], [manage.LOCK])
        self.assertEqual(status["_exit_code"], 1)

    def routing(self):
        write_module(self.source, "model-routing", summary="fixture routing", option="--data-mode", requires=["basic"],
                     permissions=["network", "run_commands", "read_secrets"], maturity="Draft")

    def test_a_new_project_sends_mechanical_work_to_free_models_in_personal_mode(self):
        # Phase 5 (2026-11-29): model-routing is on for new projects; the mode says what may leave.
        self.routing()
        result = self.run_project("install", True)
        self.assertEqual((result["data_mode"], self.manifest()["data_mode"]), ("personal", "personal"))
        self.assertIn("model-routing", result["modules"])
        rules = lambda: (self.root / ".agf/managed/project-rules.md").read_text(encoding="utf-8")
        note = lambda: (self.root / manage.CLI_NOTE).read_text(encoding="utf-8")
        # 2026-12-04 (Z6 P6): the resident rule cost every session about 3.9k tokens and no small chore went to agf ask,
        # so the data mode now sits in agf-cli.md, which is read before running agf; review-change keeps its first-pass step.
        self.assertNotIn("agf ask", rules())
        self.assertIn("agf ask", note())
        self.assertIn("資料模式是「個人」", note())
        self.assertIn("agf start lesson add", note(), "Phase 6: when and how to record a lesson is in agf-cli.md for every model")
        self.run_project("update", True, data_mode="commercial")
        self.assertIn("資料模式是「商用」", note())
        self.assertIn("外部模型只收公開資料", note())
        off = self.run_project("update", True, data_mode="off")
        self.assertNotIn("model-routing", off["modules"])
        self.assertNotIn("agf ask", note())
        self.run_project("rollback", True)
        self.assertIn("資料模式是「商用」", note(), "rollback restores the earlier mode")

    def test_an_install_from_before_data_modes_stays_off_until_asked(self):
        self.routing()
        self.run_project("install", True, data_mode="off")
        manifest = self.manifest()
        manifest.pop("data_mode")
        (self.root / ".agf/manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        plan = self.run_project("update")
        self.assertEqual(plan["data_mode"], "off")
        self.assertNotIn("model-routing", plan["modules"])
        self.assertIn("--data-mode off", plan.get("apply_command", "--data-mode off"))

    def test_opencode_and_codex_are_pointed_at_the_handoff(self):
        # Phase 5: AGENTS.md is what OpenCode and Codex read first.
        self.run_project("install", True, ["opencode"])
        self.assertIn(manage.HANDOFF_SENTENCE, (self.root / "AGENTS.md").read_text(encoding="utf-8"))
        # 2026-12-13: Codex read latest.md first, chained with &&; it was missing, so .ai/HANDOFF.md was never read (1 of 6 tasks lost).
        self.assertIn("a missing one is normal", manage.HANDOFF_SENTENCE)
        # 2026-12-26: 3 of 14 new tasks stopped after three lines to wait for a yes, in projects where nothing was under way.
        self.assertLess(manage.HANDOFF_SENTENCE.index("start on the request at once"), manage.HANDOFF_SENTENCE.index("wait for the user's go-ahead"))
        self.assertEqual(self.run_project("status")["handoff_notices"], [])
        other = Path(self.tmp.name) / "own-entry"
        other.mkdir()
        (other / "AGENTS.md").write_text("Read `.agf/managed/project-rules.md` first.\n", encoding="utf-8")
        self.root, before = other, self.root
        self.run_project("install", True, ["opencode"])
        self.assertEqual((other / "AGENTS.md").read_text(encoding="utf-8"), "Read `.agf/managed/project-rules.md` first.\n", "never rewritten")
        self.assertIn("hand-off", self.run_project("status")["handoff_notices"][0])
        self.root = before

    def test_schema_1_install_migrates_and_rollback_restores_agf_byte_for_byte(self):
        self.run_project("install", True, ["claude"], tools="shared", data_mode="off")  # a schema-1 project predates data modes
        legacy = self.downgrade_to_schema_1()
        before = self.agf_tree()
        status = self.run_project("status")
        self.assertEqual((status["schema"], status["migration_needed"], status["_exit_code"]), (1, True, 0))
        self.assertEqual(status["modules"], ["basic", "no-ai-traces", "trace"])
        plan = self.run_project("update", tools=None)
        self.assertEqual(plan["migration"], {"from": 1, "to": 2})
        self.assertEqual([item["action"] for item in plan["operations"] if item["action"] != "keep"], ["create"])
        result = self.run_project("update", True, tools=None)
        self.assertTrue(result["applied"])
        self.assertEqual(self.manifest()["version"], 2)
        self.assertEqual(self.manifest()["files"].keys() - {manage.LOCK}, legacy["files"].keys(), "no file lost")
        self.run_project("rollback", True)
        self.assertEqual(self.agf_tree(), before)
        self.run_project("rollback", True)  # the schema-1 snapshot still rolls back
        left = [path for path in (self.root / ".agf").rglob("*") if path.is_file() and "history" not in path.relative_to(self.root / ".agf").parts]
        self.assertEqual(left, [], "schema-1 snapshots do not record created directories, so only files are compared")

    def test_rollback_removes_directories_its_transaction_created(self):
        (self.root / ".claude").mkdir()
        self.run_project("install", True, ["claude"])
        self.run_project("rollback", True)
        self.assertFalse((self.root / ".agents").exists())
        self.assertFalse((self.root / ".agf/managed").exists())
        self.assertEqual(list((self.root / ".claude").iterdir()), [], "a directory that existed before is kept")

    def test_policy_blocks_a_module_with_a_denied_permission(self):
        policy = self.root / manage.POLICY
        policy.parent.mkdir()
        policy.write_text(json.dumps({"version": 1, "deny": ["git_metadata"]}), encoding="utf-8")
        plan = self.run_project("install")
        self.assertFalse(plan["ready"])
        self.assertEqual(plan["_exit_code"], 5)
        self.assertEqual(plan["policy"]["violations"], [{"module": "no-ai-traces", "permission": "git_metadata"}])
        with self.assertRaises(manage.PolicyError):
            self.run_project("install", True)
        self.assertFalse((self.root / ".agf/manifest.json").exists())
        events = (self.root / manage.EVENTS).read_text(encoding="utf-8").splitlines()
        self.assertEqual(json.loads(events[-1])["event"], "policy_block")
        allowed = manage.project(argparse.Namespace(operation="install", target=str(self.root), source=str(self.source), host=None,
                                                    skill=["trace"], tools="copy", apply=True, ai_traces="keep"))
        self.assertTrue(allowed["applied"])
        self.assertEqual(policy.read_bytes(), json.dumps({"version": 1, "deny": ["git_metadata"]}).encode("utf-8"))

    def test_an_invalid_policy_is_an_operation_error(self):
        (self.root / ".agf").mkdir()
        (self.root / manage.POLICY).write_text(json.dumps({"version": 1, "deny": ["everything"]}), encoding="utf-8")
        with self.assertRaises(AgfError) as caught:
            self.run_project("plan")
        self.assertNotIsInstance(caught.exception, manage.PolicyError)

    def test_events_record_what_agf_did_without_machine_paths(self):
        self.run_project("install", True)
        self.run_project("rollback", True)
        lines = [json.loads(line) for line in (self.root / manage.EVENTS).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([item["event"] for item in lines], ["install", "rollback"])
        self.assertEqual(lines[0]["transaction"], lines[1]["transaction"])
        self.assertEqual(lines[0]["modules"], ["basic", "no-ai-traces", "trace"])
        self.assertNotIn(str(self.root), (self.root / manage.EVENTS).read_text(encoding="utf-8"))

    def test_copy_mode_snapshot_has_modules_and_profiles(self):
        self.run_project("install", True, tools="copy")
        runtime = self.root / ".agf/managed/runtime"
        self.assertTrue((runtime / "modules/basic/module.json").is_file())
        self.assertTrue((runtime / "modules/trace/module.json").is_file())
        self.assertTrue((runtime / "profiles/owner.json").is_file())

    def test_a_skill_without_a_module_is_not_available(self):
        shutil.rmtree(self.source / "modules/trace")
        with self.assertRaises(AgfError):
            self.run_project("plan")
        self.assertEqual(self.run_project("plan", skills=[])["available_skills"], [])

    def test_a_source_without_modules_names_the_version_needed(self):
        shutil.rmtree(self.source / "modules")
        with self.assertRaises(AgfError) as caught:
            self.run_project("plan")
        self.assertIn("0.3.0", str(caught.exception))

    def test_project_results_carry_the_common_fields(self):
        plan = self.run_project("plan")
        self.assertEqual(plan["status"], "READY")
        self.assertTrue(plan["changes"])
        self.assertIn("next_steps", plan)
        self.assertEqual(plan["paths"]["manifest"], str(self.root.resolve() / ".agf/manifest.json"))
        self.run_project("install", True)
        status = self.run_project("status")
        self.assertEqual((status["status"], status["findings"]), ("CLEAN", []))
        (self.root / ".agf/managed/project-rules.md").write_text("edited", encoding="utf-8")
        status = self.run_project("status")
        self.assertEqual(status["status"], "DRIFT")
        self.assertEqual(status["findings"][0]["kind"], "drift")


    def test_a_deleted_skill_copy_is_drift_not_a_crash(self):
        self.run_project("install", True, ["claude"])
        (self.root / ".agents/skills/trace/SKILL.md").unlink()
        plan = self.run_project("update", hosts=["claude"], skills=[])  # trace kept, not refreshed
        self.assertFalse(plan["ready"])
        self.assertEqual([item["path"] for item in plan["drift"]], [".agents/skills/trace/SKILL.md"])

    def test_missing_evidence_files_do_not_block_an_install(self):
        write_module(self.source, "trace", summary="fixture trace", skills=["trace"], requires=["basic"], evidence=["studies/absent.md"])
        self.assertTrue(self.run_project("install", True)["applied"])

    def test_next_steps_give_the_exact_apply_command(self):
        plan = self.run_project("plan", hosts=["claude", "opencode"], tools="shared")
        step = plan["next_steps"][0]
        self.assertNotIn("...", step)
        for part in ("install exact", "--host claude", "--host opencode", "--skill trace", "--tools shared", "--apply"):
            self.assertIn(part, step)

    @unittest.skipIf(os.name == "nt" or not hasattr(os, "O_NOFOLLOW"), "POSIX symlinks")
    def test_the_event_log_is_never_written_through_a_symlink(self):
        self.run_project("install", True)
        outside = Path(self.tmp.name) / "outside.log"
        outside.write_text("", encoding="utf-8")
        log = self.root / manage.EVENTS
        log.unlink()
        log.symlink_to(outside)
        result = self.run_project("rollback", True)
        self.assertIn("event_warning", result)
        self.assertEqual(outside.read_text(encoding="utf-8"), "")


    def test_rollback_is_checked_against_the_policy_too(self):
        self.run_project("install", True, skills=[], tools="shared")
        self.run_project("update", True, skills=["trace"], tools="shared")
        self.run_project("update", True, skills=[], tools="shared")  # nothing refreshed; trace stays
        (self.source / "skills/trace/SKILL.md").unlink()
        shutil.rmtree(self.source / "modules/trace")
        self.run_project("update", True, skills=[], tools="shared")  # retires trace
        self.assertFalse((self.root / ".agents/skills/trace/SKILL.md").exists())
        write_module(self.source, "trace", summary="fixture trace", skills=["trace"], requires=["basic"], permissions=["network"])
        (self.source / "skills/trace/SKILL.md").write_text("---\nname: trace\ndescription: Trace\n---\nBody\n", encoding="utf-8")
        (self.root / manage.POLICY).write_text(json.dumps({"version": 1, "deny": ["network"]}), encoding="utf-8")
        write_module(self.source, "basic", summary="fixture core", default=True, rules="templates/project-rules.md",
                     guides=[f"docs/{name}" for name in GUIDES], runtime=["agf", "scripts", "templates", "adapters", "modules", "profiles"],
                     permissions=["project_files"], maturity="Stable")
        preview = self.run_project("rollback")
        self.assertEqual(preview["_exit_code"], 5)
        self.assertEqual(preview["policy"]["violations"], [{"module": "trace", "permission": "network"}])
        with self.assertRaises(manage.PolicyError):
            self.run_project("rollback", True)
        self.assertFalse((self.root / ".agents/skills/trace/SKILL.md").exists())

    def test_an_installed_skill_whose_module_is_missing_is_an_error_not_a_retirement(self):
        self.run_project("install", True, tools="shared")
        shutil.rmtree(self.source / "modules/trace")
        with self.assertRaises(AgfError) as caught:
            self.run_project("update", skills=[], tools="shared")
        self.assertIn("modules/trace/module.json", str(caught.exception))
        self.assertTrue((self.root / ".agents/skills/trace/SKILL.md").is_file())

    def test_a_failed_install_removes_the_directories_it_created(self):
        original = manage._write_checked
        def failing(root, name, expected, data, touched):
            if name == manage.MANIFEST:
                raise AgfError("Injected failure before the manifest")
            return original(root, name, expected, data, touched)
        with patch.object(manage, "_write_checked", side_effect=failing):
            with self.assertRaises(AgfError):
                self.run_project("install", True, ["claude"])
        self.assertFalse((self.root / ".agents").exists())
        self.assertFalse((self.root / ".claude").exists())
        self.assertFalse((self.root / ".agf/managed").exists())


@unittest.skipUnless(shutil.which("git"), "Git is needed to pin a third-party checkout")
class RemoveTests(unittest.TestCase):
    """Round 4 (2026-12-19): project remove takes skills out, project uninstall takes the framework out; files the user
    changed stay and are listed."""

    def setUp(self):
        isolate_user_settings(self)
        self.tmp = tempfile.TemporaryDirectory(prefix=".agf-manage-test-", dir=manage.SOURCE)
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.source = base / "source"
        self.root = base / "project"
        self.root.mkdir()
        for name in ("trace", "peer"):
            (self.source / "skills" / name / "references").mkdir(parents=True)
            (self.source / "skills" / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: Do {name}\n---\nSteps.\n", encoding="utf-8")
            (self.source / "skills" / name / "references" / "more.md").write_text("More.\n", encoding="utf-8")
        (self.source / "templates").mkdir()
        (self.source / "templates/project-rules.md").write_text("Keep task scope.\n", encoding="utf-8")
        (self.source / "scripts").mkdir()
        (self.source / "scripts/agf.py").write_text("print('fixture tools')\n", encoding="utf-8")
        (self.source / "docs").mkdir()
        for name in GUIDES:
            (self.source / "docs" / name).write_text(f"Fixture guide: {name}\n", encoding="utf-8")
        write_modules(self.source, ["trace", "peer"])
        patcher = patch.object(backup, "BACKUPS", base / "backups")
        patcher.start()
        self.addCleanup(patcher.stop)

    def op(self, operation, apply=False, skills=None, traces="keep"):
        return manage.project(argparse.Namespace(operation=operation, target=str(self.root), source=str(self.source), host=["claude"], skill=skills,
                                                 tools="shared", apply=apply, ai_traces=traces, module=None, accept_warn=None, data_mode=None))

    def files(self):
        return sorted(item.relative_to(self.root).as_posix() for item in self.root.rglob("*") if item.is_file() and ".git" not in item.relative_to(self.root).parts)

    def test_remove_takes_one_skill_out_and_keeps_the_others(self):
        self.op("install", apply=True, skills=["trace", "peer"])
        preview = self.op("remove", skills=["trace"])
        self.assertTrue(preview["ready"])
        self.assertEqual({item["action"] for item in preview["changes"] if "/trace/" in item["path"]}, {"remove"})
        self.assertIn("agf install remove", preview["next_steps"][0])
        self.assertIn("--skill trace", preview["next_steps"][0])
        self.assertTrue((self.root / ".claude/skills/trace/SKILL.md").exists(), "a preview changes nothing")
        self.op("remove", apply=True, skills=["trace"])
        for folder in (".agents", ".claude"):
            self.assertFalse((self.root / folder / "skills/trace").exists())
            self.assertTrue((self.root / folder / "skills/peer/SKILL.md").exists())
        self.assertEqual(json.loads((self.root / ".agf/manifest.json").read_text(encoding="utf-8"))["skills"], ["peer"])
        self.assertEqual(self.op("status")["status"], "CLEAN")
        self.assertEqual(self.op("update", apply=True)["status"], "UNCHANGED", "a later update does not bring it back")
        self.op("rollback", apply=True)
        self.assertTrue((self.root / ".agents/skills/trace/SKILL.md").exists(), "rollback restores the removed skill")

    def test_remove_keeps_a_file_the_user_changed(self):
        self.op("install", apply=True, skills=["trace", "peer"])
        changed = self.root / ".agents/skills/trace/SKILL.md"
        changed.write_text("my notes\n", encoding="utf-8")
        result = self.op("remove", apply=True, skills=["trace"])
        self.assertEqual(result["kept_changed"], [".agents/skills/trace/SKILL.md"])
        self.assertEqual(changed.read_text(encoding="utf-8"), "my notes\n")
        self.assertFalse((self.root / ".agents/skills/trace/references/more.md").exists())
        self.assertNotIn(".agents/skills/trace/SKILL.md", json.loads((self.root / ".agf/manifest.json").read_text(encoding="utf-8"))["files"])
        self.assertEqual(self.op("status")["status"], "CLEAN")

    def test_remove_names_only_installed_skills(self):
        self.op("install", apply=True, skills=["peer"])
        with self.assertRaises(AgfError) as caught:
            self.op("remove", skills=["trace"])
        self.assertIn("Installed skills: peer", str(caught.exception))
        with self.assertRaises(AgfError):
            self.op("remove", skills=[])
        with self.assertRaises(AgfError):
            manage.project(argparse.Namespace(operation="remove", target=str(self.base_empty()), source=str(self.source), host=None, skill=["peer"],
                                              tools=None, apply=False, ai_traces=None, module=None, accept_warn=None, data_mode=None))

    def base_empty(self):
        empty = Path(self.tmp.name) / "empty"
        empty.mkdir(exist_ok=True)
        return empty

    @unittest.skipUnless(shutil.which("git"), "Git")
    def test_uninstall_leaves_the_project_as_it_was_except_changed_files(self):
        subprocess.run(["git", "-C", str(self.root), "init", "-q"], check=True)
        (self.root / "main.py").write_text("print('mine')\n", encoding="utf-8")
        exclude = self.root / ".git/info/exclude"
        exclude_before = exclude.read_text(encoding="utf-8") if exclude.exists() else None
        before = self.files()
        self.op("install", apply=True, skills=["trace", "peer"], traces="exclude")
        self.assertTrue((self.root / ".git/hooks/commit-msg").exists())
        (self.root / ".agf/lessons").mkdir()
        (self.root / ".agf/lessons/L-1.json").write_text("{}\n", encoding="utf-8")
        (self.root / ".claude/skills/peer/SKILL.md").write_text("my change\n", encoding="utf-8")
        (self.root / "GEMINI.md").write_text("Read .agf/managed/project-rules.md first.\n", encoding="utf-8")  # the user's own entry file
        (self.root / ".agf/steps").mkdir()  # what the step hook keeps for itself: seen left behind in the user's own trial on 2026-12-26
        for name in ("first.json", "last.json", "session-0a1b.json", "session-0a1b.turn", "session-0a1b.waiting"):
            (self.root / ".agf/steps" / name).write_text("{}\n", encoding="utf-8")
        preview = self.op("uninstall")
        self.assertEqual(preview["status"], "PREVIEW")
        self.assertEqual(preview["kept_changed"], [".claude/skills/peer/SKILL.md"])
        self.assertEqual((preview["yours"], preview["yours_seen_by_git"]), ([".agf/lessons/"], [".agf/lessons/"]))
        shown = "\n".join(manage._uninstall_view(preview))
        for part in (".claude/skills/peer/SKILL.md", ".agf/lessons/", "Git 就看得到"):
            self.assertIn(part, shown)
        self.assertIn("GEMINI.md 裡還有一行指到 .agf/managed", " ".join(preview["notices"]))
        self.assertTrue((self.root / ".agf/manifest.json").exists(), "a preview changes nothing")
        result = self.op("uninstall", apply=True)
        self.assertEqual(result["status"], "UNINSTALLED")
        left = sorted(set(self.files()) - set(before))
        self.assertEqual(left, [".agf/lessons/L-1.json", ".claude/skills/peer/SKILL.md", "GEMINI.md"], "only the user's files stay")
        self.assertFalse((self.root / ".git/hooks/commit-msg").exists())
        self.assertEqual(exclude.read_text(encoding="utf-8") if exclude.exists() else None, exclude_before)
        saved = json.loads((Path(result["backup"]) / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["command"], "project-uninstall")
        self.assertIn(".agf/manifest.json", [item["path"] for item in saved["paths"]])
        self.assertTrue((Path(result["backup"]) / "files/.agents/skills/trace/SKILL.md").is_file())
        self.assertEqual([item["path"] for item in saved["git_files"]], ["info/exclude", "hooks/commit-msg"], "the hook and exclude block are kept too")
        self.assertIn("agf check traces hook --apply", result["meaning"])
        self.assertEqual(self.op("status")["status"], "NOT_INSTALLED")


class ThirdPartyProjectTests(unittest.TestCase):
    def setUp(self):
        isolate_user_settings(self)
        self.tmp = tempfile.TemporaryDirectory(prefix=".agf-manage-test-", dir=manage.SOURCE)
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.source = base / "source"
        self.root = base / "project"
        self.root.mkdir()
        skill = self.source / "skills" / "trace"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: trace\ndescription: Trace a repository\n---\nRead evidence.\n", encoding="utf-8")
        (self.source / "templates").mkdir()
        (self.source / "templates/project-rules.md").write_text("Keep task scope.\n", encoding="utf-8")
        (self.source / "scripts").mkdir()
        (self.source / "scripts/agf.py").write_text("print('fixture tools')\n", encoding="utf-8")
        (self.source / "docs").mkdir()
        for name in GUIDES:
            (self.source / "docs" / name).write_text(f"Fixture guide: {name}\n", encoding="utf-8")
        write_modules(self.source, ["trace"])
        self.registry = Registry(base / "config" / "registry.json")
        self.registry.__enter__()
        self.addCleanup(self.registry.__exit__)
        for name, replacement in (("run_scanner", scanners_ran), ("trial", trial_clean)):
            patcher = patch.object(gate, name, side_effect=replacement)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(thirdparty, "skillspector", side_effect=skillspector_skipped)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.checkout = make_checkout(base / "vendor" / "tp-demo-main")

    def project(self, operation="install", apply=True, modules=None, accept=None, skills=None, hosts=None):
        return manage.project(argparse.Namespace(operation=operation, target=str(self.root), source=str(self.source), host=hosts or ["claude"],
                                                 skill=skills, tools="shared", apply=apply, ai_traces="keep", module=modules, accept_warn=accept))

    def manifest(self):
        return json.loads((self.root / ".agf/manifest.json").read_text(encoding="utf-8"))

    def test_a_vetted_module_installs_its_skills_and_is_locked_to_its_commit(self):
        thirdparty.vet(str(self.checkout), apply=True)
        commit = thirdparty.load_registry()["modules"]["tp-demo"]["commit"]
        result = self.project(modules=["tp-demo"])
        self.assertTrue(result["applied"])
        for folder in (".agents", ".claude"):
            self.assertEqual((self.root / folder / "skills/tp-skill/SKILL.md").read_bytes(), (self.checkout / "skills/tp-skill/SKILL.md").read_bytes())
        value = self.manifest()
        self.assertEqual(value["modules"], ["basic", "tp-demo"])
        self.assertEqual(value["third_party"]["tp-demo"]["commit"], commit)
        lock = json.loads((self.root / manage.LOCK).read_text(encoding="utf-8"))
        self.assertEqual((lock["modules"]["tp-demo"]["commit"], lock["modules"]["tp-demo"]["source"]), (commit, "third-party"))
        self.assertNotIn(str(self.checkout), (self.root / manage.LOCK).read_text(encoding="utf-8"))
        self.assertEqual(self.project("status", apply=False)["status"], "CLEAN")
        self.assertTrue(self.project("update", modules=None)["unchanged"], "a later update keeps the module without naming it")

    def test_an_unvetted_or_unreviewed_module_is_blocked_with_exit_5(self):
        plan = self.project("plan", apply=False, modules=["tp-demo"])
        self.assertEqual((plan["_exit_code"], plan["status"]), (5, "POLICY_BLOCKED"))
        self.assertIn("module vet", plan["gate"]["blocked"][0]["problem"])
        other = make_checkout(Path(self.tmp.name) / "vendor" / "scripted", name="tp-script", skill="tp-run", script="print(1)\n")
        thirdparty.vet(str(other), apply=True)
        with self.assertRaises(manage.PolicyError):
            self.project(modules=["tp-script"])
        self.assertFalse((self.root / ".agf/manifest.json").exists())

    def test_warnings_must_be_accepted_once(self):
        (self.checkout / "skills/tp-skill/fetch.md").write_text("Run curl -s https://example.invalid first.\n", encoding="utf-8")
        git(self.checkout, "add", "-A")
        git(self.checkout, "commit", "-q", "-m", "doc")
        thirdparty.vet(str(self.checkout), apply=True)
        with self.assertRaises(manage.PolicyError):
            self.project(modules=["tp-demo"])
        self.assertTrue(self.project(modules=["tp-demo"], accept=["tp-demo"])["applied"])
        self.assertTrue(self.manifest()["third_party"]["tp-demo"]["accepted_warn"])
        self.assertTrue(self.project("update")["unchanged"])

    def test_the_policy_applies_to_third_party_permissions(self):
        risky = make_checkout(Path(self.tmp.name) / "vendor" / "risky", name="tp-net", skill="tp-net-skill", permissions=["network"])
        thirdparty.vet(str(risky), apply=True)
        (self.root / ".agf").mkdir()
        (self.root / manage.POLICY).write_text(json.dumps({"version": 1, "deny": ["network"]}), encoding="utf-8")
        write_module(self.source, "basic", summary="fixture core", default=True, rules="templates/project-rules.md",
                     guides=[f"docs/{name}" for name in GUIDES], runtime=["agf", "scripts", "templates", "adapters", "modules", "profiles"],
                     permissions=["project_files"], maturity="Stable")
        plan = self.project("plan", apply=False, modules=["tp-net"])
        self.assertEqual(plan["policy"]["violations"], [{"module": "tp-net", "permission": "network"}])
        self.assertEqual(plan["_exit_code"], 5)

    def test_a_module_changed_after_install_fails_status_and_is_removed_at_the_next_update(self):
        thirdparty.vet(str(self.checkout), apply=True)
        self.project(modules=["tp-demo"])
        installed = (self.root / ".agents/skills/tp-skill/SKILL.md").read_bytes()
        (self.checkout / "skills/tp-skill/SKILL.md").write_text("---\nname: tp-skill\ndescription: now different\n---\nNew.\n", encoding="utf-8")
        git(self.checkout, "commit", "-q", "-am", "upstream change")
        status = self.project("status", apply=False)
        self.assertEqual((status["status"], status["_exit_code"]), ("THIRD_PARTY_FAILED", 1))
        self.assertEqual(status["findings"][-1]["kind"], "third_party")
        plan = self.project("update", apply=False)
        self.assertTrue(any("tp-demo" in notice and "removes its files" in notice for notice in plan["notices"]), plan["notices"])
        self.assertEqual({item["action"] for item in plan["changes"] if "tp-skill" in item["path"]}, {"retire"})
        self.project("update")
        left = [path for folder in (".agents", ".claude") for path in (self.root / folder / "skills/tp-skill").rglob("*") if path.is_file()]
        self.assertEqual(left, [], "updates keep emptied folders, as they always have")
        self.assertNotIn("tp-demo", self.manifest()["modules"])
        with self.assertRaises(manage.PolicyError):
            self.project("rollback")  # restoring is a use too, and the registry no longer vouches for that commit
        self.assertFalse((self.root / ".agents/skills/tp-skill/SKILL.md").exists())
        thirdparty.vet(str(self.checkout), apply=True)
        self.assertEqual(self.project("rollback", apply=False)["gate"]["blocked"][0]["module"], "tp-demo", "a newer reviewed commit does not vouch for the old one")
        self.assertNotEqual(installed, b"")

    def test_rollback_checks_third_party_permissions_against_the_policy(self):
        risky = make_checkout(Path(self.tmp.name) / "vendor" / "risky", name="tp-net", skill="tp-net-skill", permissions=["network"])
        thirdparty.vet(str(risky), apply=True)
        self.project(modules=["tp-net"])
        (risky / "skills/tp-net-skill/reference.md").write_text("changed\n", encoding="utf-8")
        git(risky, "commit", "-q", "-am", "upstream change")
        self.project("update")  # disabled at use time, so its files are removed
        thirdparty.vet(str(risky), apply=True)  # the new commit is reviewed again
        write_module(self.source, "basic", summary="fixture core", default=True, rules="templates/project-rules.md",
                     guides=[f"docs/{name}" for name in GUIDES], runtime=["agf", "scripts", "templates", "adapters", "modules", "profiles"],
                     permissions=["project_files"], maturity="Stable")
        (self.root / manage.POLICY).write_text(json.dumps({"version": 1, "deny": ["network"]}), encoding="utf-8")
        preview = self.project("rollback", apply=False)
        self.assertEqual((preview["_exit_code"], preview["policy"]["violations"]), (5, [{"module": "tp-net", "permission": "network"}]))
        with self.assertRaises(manage.PolicyError):
            self.project("rollback")

    def test_status_fails_when_the_registry_moves_to_another_commit(self):
        thirdparty.vet(str(self.checkout), apply=True)
        self.project(modules=["tp-demo"])
        (self.checkout / "skills/tp-skill/reference.md").write_text("newer\n", encoding="utf-8")
        git(self.checkout, "commit", "-q", "-am", "newer")
        thirdparty.vet(str(self.checkout), apply=True)
        status = self.project("status", apply=False)
        self.assertEqual(status["status"], "THIRD_PARTY_FAILED")
        self.assertIn("run agf install update", status["findings"][-1]["message"])
        self.project("update")
        self.assertEqual(self.project("status", apply=False)["status"], "CLEAN")
        self.assertEqual((self.root / ".agents/skills/tp-skill/reference.md").read_text(encoding="utf-8"), "newer\n")

    def test_dot_files_in_a_third_party_skill_are_not_deployed(self):
        (self.checkout / "skills/tp-skill/.hidden.json").write_text("{}", encoding="utf-8")
        git(self.checkout, "add", "-A")
        git(self.checkout, "commit", "-q", "-m", "dot file")
        thirdparty.vet(str(self.checkout), apply=True)
        self.project(modules=["tp-demo"], accept=["tp-demo"])
        self.assertFalse((self.root / ".agents/skills/tp-skill/.hidden.json").exists())

    def test_skills_from_a_project_without_module_json_install_and_come_out_again(self):
        from tests.test_thirdparty_layouts import MIT, repository, skill
        vendor = repository(Path(self.tmp.name) / "vendor" / "nested", {"LICENSE": MIT, "skills/g/deep/SKILL.md": skill("deep"),
                                                                        "skills/g/deep/references/r.md": "R.\n", "skills/g/wide/SKILL.md": skill("wide"),
                                                                        "README.md": "Not a skill.\n"})
        thirdparty.vet(str(vendor), apply=True, name="nested")
        self.project(modules=["nested"])
        self.assertTrue((self.root / ".claude/skills/deep/references/r.md").is_file())
        self.assertFalse((self.root / ".claude/skills/README.md").exists())
        with self.assertRaises(AgfError) as caught:
            self.project("remove", skills=["deep"])
        self.assertIn("brings deep, wide", str(caught.exception))
        self.project("remove", skills=["deep", "wide"])
        self.assertFalse((self.root / ".agents/skills/deep").exists())
        self.assertEqual(self.manifest()["third_party"], {})
        self.assertEqual(self.project("status", apply=False)["status"], "CLEAN")
        self.assertEqual(self.project("update")["status"], "UNCHANGED", "the module stays out after an update")

    def test_a_built_in_skill_module_can_be_named_with_module(self):
        result = self.project(modules=["trace"])
        self.assertEqual(result["modules"], ["basic", "trace"])
        with self.assertRaises(AgfError) as caught:
            self.project("plan", apply=False, modules=["no-ai-traces"])
        self.assertIn("--exclude-ai-traces", str(caught.exception))


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.drive = Path(self.tmp.name) / "c"

    def executable(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n", encoding="utf-8")
        path.chmod(0o755)
        return path

    def doctor(self, wsl=False):
        with patch.object(manage.Path, "home", return_value=self.home), patch.object(manage.shutil, "which", return_value=None), \
             patch.object(manage, "_is_wsl", return_value=wsl), patch.object(manage, "WINDOWS_DRIVE", self.drive):
            return manage.doctor(argparse.Namespace(host="all", root=None))

    @unittest.skipIf(os.name == "nt", "POSIX user-level install layout")
    def test_finds_a_user_level_opencode_that_is_not_on_path(self):
        installed = self.executable(self.home / ".opencode/bin/opencode")
        host = self.doctor()["hosts"]["opencode"]
        self.assertEqual((host["executable"], host["available_on_path"]), (None, False), "old fields keep their meaning")
        self.assertTrue(host["found"])
        self.assertEqual(host["installs"], [{"path": str(installed), "found_by": "user_install"}])

    @unittest.skipIf(os.name == "nt", "WSL only")
    def test_finds_windows_codex_from_wsl_newest_first(self):
        old = self.executable(self.drive / "Users/someone/AppData/Local/OpenAI/Codex/bin/aaa/codex.exe")
        new = self.executable(self.drive / "Users/someone/AppData/Local/OpenAI/Codex/bin/bbb/codex.exe")
        os.utime(old, (1_000_000, 1_000_000))
        self.executable(self.drive / "Users/Public/AppData/Local/OpenAI/Codex/bin/ccc/codex.exe")
        self.assertFalse(self.doctor(wsl=False)["hosts"]["codex"]["found"])
        host = self.doctor(wsl=True)["hosts"]["codex"]
        self.assertEqual([item["path"] for item in host["installs"]], [str(new), str(old)])
        self.assertEqual({item["found_by"] for item in host["installs"]}, {"windows_from_wsl"})

    @unittest.skipUnless(os.name == "nt", "native Windows layout")
    def test_finds_codex_under_the_windows_profile(self):
        installed = self.executable(self.home / "AppData/Local/OpenAI/Codex/bin/abc/codex.exe")
        host = self.doctor()["hosts"]["codex"]
        self.assertEqual(host["installs"], [{"path": str(installed), "found_by": "user_install"}])

    def test_nothing_found_reports_not_found(self):
        result = self.doctor()
        self.assertFalse(any(host["found"] for host in result["hosts"].values()))
        self.assertIn("0 of 4", result["summary"])


if __name__ == "__main__":
    unittest.main()

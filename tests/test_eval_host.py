import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
HOST = ROOT / "evals" / "host"
sys.path.insert(0, str(HOST))
import preflight  # noqa: E402
import run_claude  # noqa: E402
import impact  # noqa: E402
import trigger_cases  # noqa: E402
import usage  # noqa: E402
from tests.support import isolate_user_settings, GUIDES, write_modules  # noqa: E402

def write_stream(path, events):
    path.write_text("\n".join(json.dumps(event) for event in events) + "\n", encoding="utf-8")


class RunClaudeTests(unittest.TestCase):
    def test_summary_separates_skill_calls_reads_and_paths_outside(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp) / "work"
            work.mkdir()
            stream = Path(temp) / "s.jsonl"
            write_stream(stream, [
                {"type": "system", "subtype": "init", "skills": ["trace-code"], "tools": ["Read", "Glob"], "model": "m", "cwd": str(work)},
                {"type": "assistant", "message": {"content": [
                    {"type": "tool_use", "id": "a", "name": "Skill", "input": {"skill": "trace-code"}},
                    {"type": "tool_use", "id": "b", "name": "Read", "input": {"file_path": str(work / ".agents/skills/debug-root-cause/SKILL.md")}},
                    {"type": "tool_use", "id": "c", "name": "Glob", "input": {"pattern": "../**/*.md"}},
                    {"type": "tool_use", "id": "d", "name": "Read", "input": {"file_path": str(work) + "2/notes.md"}}]}},
                {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "e", "name": "Bash", "input": {"command": "find . -type f"}}]}},
                {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "d", "is_error": True, "content": "denied"},
                                                       {"type": "tool_result", "tool_use_id": "e", "content": "./a"}]}},
                {"type": "result", "is_error": False, "num_turns": 2, "total_cost_usd": 0.5, "result": "text", "usage": {"input_tokens": 3}}])
            summary = run_claude.summarize(stream, work)
            self.assertEqual(summary["skill_calls"], ["trace-code"])
            self.assertEqual(summary["skill_reads"], [{"skill": "debug-root-cause", "copy": ".agents/skills"}])
            # The relative glob and the prefix sibling ("work2") are both outside; S8's string prefix test missed the second.
            self.assertEqual(summary["outside_paths"], ["Glob ..", f"Read {work}2/notes.md"])
            self.assertEqual(summary["tool_errors"], [{"tool": "Read", "error": "denied"}])
            self.assertEqual(summary["bash_ran"], ["find . -type f"])  # ran although Bash was never allowed
            self.assertEqual((summary["result"]["turns"], summary["result"]["cost_usd"]), (2, 0.5))

    def test_a_skill_call_the_host_refuses_is_an_attempt_not_a_misfire(self):
        # S14: the model found align-with-me's file and tried it; disable-model-invocation refused the call.
        with tempfile.TemporaryDirectory() as temp:
            stream = Path(temp) / "s.jsonl"
            write_stream(stream, [
                {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "a", "name": "Skill", "input": {"skill": "align-with-me"}}]}},
                {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "a", "is_error": True,
                                                          "content": "cannot be used with Skill tool due to disable-model-invocation"}]}},
                {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "b", "name": "Skill", "input": {"skill": "trace-code"}}]}},
                {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "b", "content": "loaded"}]}}])
            summary = run_claude.summarize(stream)
            self.assertEqual(summary["skill_calls_blocked"], ["align-with-me"])
            measured = impact.measure(summary, None)
            self.assertEqual(measured["skills_used"], ["trace-code"])
            self.assertEqual(measured["skill_calls_blocked"], ["align-with-me"])
            self.assertTrue(measured["misfire"], "trace-code really ran")
            only_blocked = impact.measure({**summary, "skill_calls": ["align-with-me"]}, None)
            self.assertFalse(only_blocked["misfire"], "a refused attempt alone is not a misfire")
            self.assertIn("disable-model-invocation", measured["skill_calls_blocked_errors"][0])
            # One refused and one accepted call of the same plugin skill: the accepted one counts.
            twice = {"skill_calls": ["p:trace-code", "p:trace-code"], "skill_calls_blocked": ["p:trace-code"], "skill_reads": []}
            self.assertEqual(impact.measure(twice, "trace-code")["skills_used"], ["trace-code"])
            self.assertFalse(impact.measure({**twice, "skill_calls_blocked": ["p:trace-code", "p:trace-code"]}, "trace-code")["hit"])

    def test_first_context_skips_synthetic_messages_and_zero_usage(self):
        with tempfile.TemporaryDirectory() as temp:
            stream = Path(temp) / "s.jsonl"
            write_stream(stream, [
                {"type": "assistant", "message": {"model": "<synthetic>", "content": [], "usage": {"input_tokens": 0}}},
                {"type": "assistant", "message": {"model": "m", "content": [], "usage": {"input_tokens": 2, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 5}}},
                {"type": "assistant", "message": {"model": "m", "content": [], "usage": {"input_tokens": 99}}}])
            self.assertEqual(run_claude.summarize(stream)["first_context_tokens"], 17)
            write_stream(stream, [{"type": "assistant", "message": {"model": "m", "content": [], "usage": {"input_tokens": 0}}}])
            self.assertIsNone(run_claude.summarize(stream)["first_context_tokens"], "zero usage means unknown, not 0")

    def test_a_bare_env_name_copies_the_value_without_putting_it_on_the_command_line(self):
        with patch.dict(os.environ, {"AGF_TEST_SECRET": "s3cret"}):
            self.assertEqual(run_claude._pairs(["AGF_TEST_SECRET", "A=1"]), {"AGF_TEST_SECRET": "s3cret", "A": "1"})
        with self.assertRaises(SystemExit):
            run_claude._pairs(["AGF_SURELY_UNSET_NAME"])

    def test_clean_environment_drops_host_channels(self):
        with patch.dict(os.environ, {"CLAUDECODE": "1", "CLAUDE_CODE_SSE_PORT": "4242", "HOME": "/h", "PATH": "/p"}):
            env = run_claude.clean_env({"ANTHROPIC_BASE_URL": "https://api.anthropic.com"})
            self.assertNotIn("CLAUDECODE", env)
            self.assertNotIn("CLAUDE_CODE_SSE_PORT", env)
            self.assertEqual((env["HOME"], env["ANTHROPIC_BASE_URL"]), ("/h", "https://api.anthropic.com"))
            report = preflight.environment({"ANTHROPIC_BASE_URL": "https://api.anthropic.com"}, {"ANTHROPIC_BASE_URL"})
            self.assertIn("CLAUDE_CODE_SSE_PORT", report["host_like_present"])
            self.assertEqual(report["host_like_passed"], [])

    def test_preflight_fails_when_a_host_channel_would_reach_the_subject(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp) / "base" / "run-1" / "work"
            work.mkdir(parents=True)
            self.assertFalse(preflight.check(work, extra={"CLAUDE_CODE_SSE_PORT": "9"})["ok"])
            self.assertTrue(preflight.check(work, extra={"CLAUDE_CODE_SSE_PORT": "9"}, allow_env={"CLAUDE_CODE_SSE_PORT"})["ok"])
            with patch.dict(os.environ, {"CLAUDE_CODE_SSE_PORT": "9"}), patch.object(run_claude, "KEEP", (*run_claude.KEEP, "CLAUDE_CODE_SSE_PORT")):
                self.assertFalse(preflight.check(work)["ok"])  # a variable kept by mistake is caught too


class PreflightTests(unittest.TestCase):
    def layout(self, temp):
        base = Path(temp) / "base"
        work = base / "run-1" / "work"
        work.mkdir(parents=True)
        return base, work

    def test_report_says_what_was_not_checked(self):
        with tempfile.TemporaryDirectory() as temp:
            _, work = self.layout(temp)
            (work / "blob.bin").write_bytes(b"\xff\xfe\x00")
            report = preflight.check(work)
            self.assertEqual(report["forbidden_paths_checked"], [])
            self.assertEqual(report["unreadable_files"], ["blob.bin"])

    def test_clean_private_parent_passes(self):
        with tempfile.TemporaryDirectory() as temp:
            _, work = self.layout(temp)
            (work / "queue.py").write_text("print(1)\n", encoding="utf-8")
            report = preflight.check(work, ["/original/project"])
            self.assertTrue(report["ok"], report)

    def test_the_two_s8_leaks_are_found(self):
        with tempfile.TemporaryDirectory() as temp:
            base, work = self.layout(temp)
            (work / "CLAUDE.md").write_text("Project at `/original/project`.\n", encoding="utf-8")
            (base / "run-0" / "work").mkdir(parents=True)  # another group's run left next to this one
            report = preflight.check(work, ["/original/project/"])
            self.assertFalse(report["ok"])
            self.assertEqual(report["forbidden_mentions"], [{"file": "CLAUDE.md", "line": 1, "path": "/original/project"}])
            self.assertEqual(report["neighbours"], [str((base / "run-0").resolve())])

    def test_ancestor_instructions_and_outside_links_are_found(self):
        with tempfile.TemporaryDirectory() as temp:
            base, work = self.layout(temp)
            (base / "CLAUDE.md").write_text("inherited\n", encoding="utf-8")
            (Path(temp) / "secret.txt").write_text("x\n", encoding="utf-8")
            try:
                (work / "link").symlink_to(Path(temp) / "secret.txt")
            except (OSError, NotImplementedError):
                self.skipTest("symbolic links are not available")
            report = preflight.check(work)
            self.assertIn(str((base / "CLAUDE.md").resolve()), report["ancestor_instructions"])
            self.assertEqual([item["link"] for item in report["links_outside"]], ["link"])
            self.assertFalse(report["ok"])


class TriggerCasesTests(unittest.TestCase):
    """evals/host/trigger_cases.py writes claude plugin eval cases from evals/scenarios.json (2026-12-18)."""

    def setUp(self):
        isolate_user_settings(self)
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temp, True)
        framework = self.temp / "framework"
        shutil.copytree(ROOT / "agf", framework / "agf", ignore=shutil.ignore_patterns("__pycache__"))
        (framework / "scripts").mkdir(parents=True)
        shutil.copy(ROOT / "scripts/agf.py", framework / "scripts/agf.py")
        shutil.copytree(ROOT / "skills/review-sql", framework / "skills/review-sql")
        (framework / "templates").mkdir()
        shutil.copy(ROOT / "templates/project-rules.md", framework / "templates/project-rules.md")
        (framework / "docs").mkdir()
        for name in GUIDES:  # every guide the installer requires
            shutil.copy(ROOT / "docs" / name, framework / "docs" / name)
        write_modules(framework, ["review-sql"])
        (framework / "evals/paired").mkdir(parents=True)
        (framework / "evals/paired/tasks.json").write_text(json.dumps({"startup": "Work here."}), encoding="utf-8")
        self.write_scenarios([
            {"id": "trace-it", "request": "Trace it.", "materials": {"a.py": "x = 1\n", "pkg/b/c.md": "c\n"},
             "expected_skill_if_available": "review-sql"},
            {"id": "near-miss", "request": "Fix the typo.", "materials": {"README.md": "teh\n"},
             "expected_skill_if_available": None, "negative_for": ["review-sql"]},
            {"id": "no-skill", "request": "Answer.", "materials": {"b.md": "b\n"}, "expected_skill_if_available": None},
            {"id": "no-materials", "request": "Answer.", "expected_skill_if_available": "review-sql"}])
        self.framework = framework

    def write_scenarios(self, scenarios):
        (self.temp / "framework/evals/scenarios.json").write_text(json.dumps({"scenarios": scenarios}), encoding="utf-8")

    def test_one_case_per_scenario_with_materials_and_graders_from_the_event_stream(self):
        written = trigger_cases.write(self.framework, Path("evals/host/cases"), None)
        self.assertEqual(written, ["trace-it", "near-miss", "no-skill"])  # a scenario without materials cannot run
        cases = self.framework / "evals/host/cases"
        prompt = (cases / "trace-it/prompt.md").read_text(encoding="utf-8")
        self.assertIn("allowed_tools: [Read, Glob, Grep, Skill]", prompt)
        self.assertTrue(prompt.rstrip().endswith("Work here.\n\nTrace it."), prompt)
        self.assertEqual((cases / "trace-it/materials/pkg/b/c.md").read_text(encoding="utf-8"), "c\n")
        used = (cases / "trace-it/graders/skill-used.md").read_text(encoding="utf-8")
        self.assertIn("type: tool_used", used)
        self.assertIn("review-sql", used)
        self.assertIn("min: 1", used)
        never = (cases / "near-miss/graders/not-review-sql.md").read_text(encoding="utf-8")
        self.assertIn("max: 0", never)
        self.assertEqual(sorted(path.name for path in (cases / "near-miss/graders").iterdir()), ["not-review-sql.md"])
        anything = (cases / "no-skill/graders/no-skill.md").read_text(encoding="utf-8")
        self.assertIn("max: 0", anything)
        self.assertNotIn("input_match", anything)  # any skill at all counts
        self.assertIn("scaffold_script: fixture.sh", (cases / "no-skill/case.yaml").read_text(encoding="utf-8"))

    def test_only_the_given_ids_and_unknown_ones_stop(self):
        self.assertEqual(trigger_cases.write(self.framework, Path("evals/host/cases"), ["no-skill"]), ["no-skill"])
        self.assertEqual(sorted(path.name for path in (self.framework / "evals/host/cases").iterdir()), ["no-skill"])
        with self.assertRaises(SystemExit):
            trigger_cases.write(self.framework, Path("evals/host/cases"), ["no-materials"])

    def test_materials_may_sit_in_folders_but_not_outside_the_run(self):
        trigger_cases.write(self.framework, Path("evals/host/cases"), ["no-skill"])
        for bad in ("../out.md", str(self.temp / "abs.md"), "C:\\abs.md"):
            self.write_scenarios([{"id": "escape", "request": "Answer.", "materials": {bad: "x\n"}, "expected_skill_if_available": None}])
            with self.subTest(bad=bad), self.assertRaises(SystemExit) as raised:
                trigger_cases.write(self.framework, Path("evals/host/cases"), None)
            self.assertIn("material", str(raised.exception))
            self.assertTrue((self.framework / "evals/host/cases/no-skill").is_dir(), "refused before anything was replaced")
        self.assertFalse((self.temp / "abs.md").exists())

    def test_a_scenario_id_is_one_folder_name(self):
        # Codex review, 2026-12-18: an absolute id such as /tmp/escape replaced the output folder in the path join.
        trigger_cases.write(self.framework, Path("evals/host/cases"), ["no-skill"])
        for bad in (str(self.temp / "escape"), "../escape", "a/b", ""):
            self.write_scenarios([{"id": bad, "request": "Answer.", "materials": {"x.txt": "x\n"}, "expected_skill_if_available": None}])
            with self.subTest(bad=bad), self.assertRaises(SystemExit) as raised:
                trigger_cases.write(self.framework, Path("evals/host/cases"), None)
            self.assertIn("id", str(raised.exception))
            self.assertTrue((self.framework / "evals/host/cases/no-skill").is_dir(), "refused before anything was replaced")
        self.assertFalse((self.temp / "escape").exists())

    def test_cases_must_stay_inside_the_checkout(self):
        for out in (self.temp / "elsewhere", self.framework, Path("..")):
            with self.subTest(out=out), self.assertRaises(SystemExit):
                trigger_cases.write(self.framework, out, None)

    @unittest.skipIf(sys.platform == "win32", "the scaffold is a Bash script")
    def test_the_scaffold_installs_the_rules_drops_the_skill_copies_and_copies_the_materials(self):
        trigger_cases.write(self.framework, Path("evals/host/cases"), ["trace-it"])
        work = self.temp / "work"
        work.mkdir()
        subprocess.run(["bash", str(self.framework / "evals/host/cases/trace-it/fixture.sh")], cwd=work, check=True,
                       capture_output=True, text=True, timeout=120)
        self.assertTrue((work / "AGENTS.md").is_file())
        self.assertIn("Skill", (work / ".agf/managed/project-rules.md").read_text(encoding="utf-8"))  # the line that asks to call skills
        self.assertFalse((work / ".claude/skills").exists())
        self.assertFalse((work / ".agents/skills").exists())
        self.assertEqual((work / "pkg/b/c.md").read_text(encoding="utf-8"), "c\n")


class ImpactHelperTests(unittest.TestCase):
    def test_pid_file_of_another_run_is_left_alone(self):
        with tempfile.TemporaryDirectory() as temp:
            pid_file = Path(temp) / "shared.pid"
            pid_file.write_text(json.dumps({"pid": os.getpid() + 1}))
            impact._release(pid_file)
            self.assertTrue(pid_file.exists())
            pid_file.write_text(json.dumps({"pid": os.getpid()}))
            impact._release(pid_file)
            self.assertFalse(pid_file.exists())

    def test_commit_is_unknown_without_git(self):
        with patch.object(impact.subprocess, "run", side_effect=FileNotFoundError):
            self.assertIsNone(impact._commit(ROOT))


class UsageTests(unittest.TestCase):
    def test_counts_only_name_framework_skills_and_commands(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "-home-someone-secret-project"
            project.mkdir()
            calls = [{"type": "tool_use", "id": "t1", "name": "Skill", "input": {"skill": "trace-code"}},
                     {"type": "tool_use", "id": "t2", "name": "Skill", "input": {"skill": "private-lesson-writer"}},
                     {"type": "tool_use", "id": "t3", "name": "Read", "input": {"file_path": "/home/someone/secret-project/.claude/skills/trace-code/SKILL.md"}},
                     {"type": "tool_use", "id": "t4", "name": "Read", "input": {"file_path": "/home/someone/secret-project/skills/trace-code/SKILL.md"}},
                     {"type": "tool_use", "id": "t5", "name": "Bash", "input": {"command": "python3 -B ../agf/scripts/agf.py install status --target ."}},
                     {"type": "tool_use", "id": "t6", "name": "Bash", "input": {"command": "grep -n foo agf.py clientname-secret; python3 agf.py check run --help"}},
                     {"type": "tool_use", "id": "t7", "name": "Bash", "input": {"command": "cat > notes.md <<'EOF'\nUse `python scripts/agf.py check run` to cap output.\nEOF\necho `agf.py check package` is static"}}]
            lines = [{"type": "assistant", "timestamp": "2026-11-15T10:00:00Z", "message": {"content": [call]}} for call in calls]
            lines.append({"type": "assistant", "timestamp": "2026-10-01T10:00:00Z", "message": {"content": [calls[0]]}})
            (project / "0f3c9e2a-private-session-id.jsonl").write_text("\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8")
            resumed = project / "resumed"
            resumed.mkdir()
            (resumed / "copy.jsonl").write_text(json.dumps(lines[0]) + "\n" + json.dumps({"type": "assistant", "message": {"content": [calls[0]]}}) + "\n", encoding="utf-8")
            result = usage.count(Path(temp), {"trace-code"}, usage.datetime.fromisoformat("2026-11-01T00:00:00+00:00"))
            self.assertEqual(result["skill_tool_calls"], {"other": 1, "trace-code": 1})
            self.assertEqual(result["skill_file_reads"], {"trace-code": 2})
            self.assertEqual(result["skill_file_copies"], {".claude/skills": 1, "other": 1})
            self.assertEqual(result["agf_commands"], {"install status": 1})
            self.assertEqual(usage.agf_commands("python3 agf.py project status --target ."), ["install status"], "old transcripts count under the new name")
            text = json.dumps(result)
            for private in ("secret", "someone", "private-lesson-writer", "0f3c9e2a", "clientname", "notes"):
                self.assertNotIn(private, text)

    def test_token_totals_count_each_api_message_once(self):
        with tempfile.TemporaryDirectory() as temp:
            usage_a = {"input_tokens": 3, "output_tokens": 7, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 20}
            lines = [{"type": "assistant", "timestamp": "2026-11-21T10:00:00Z", "message": {"id": "msg_1", "model": "m-big", "content": [], "usage": usage_a}},
                     {"type": "assistant", "timestamp": "2026-11-21T10:00:01Z", "message": {"id": "msg_1", "model": "m-big", "content": [], "usage": usage_a}},
                     {"type": "assistant", "timestamp": "2026-11-21T10:00:02Z", "message": {"id": "msg_1", "model": "m-big", "content": [], "usage": dict(usage_a, output_tokens=40)}},
                     {"type": "assistant", "timestamp": "2026-11-22T09:00:00Z", "message": {"id": "msg_2", "model": "m-small", "content": [], "usage": {"output_tokens": 5}}},
                     {"type": "assistant", "timestamp": "2026-11-22T09:00:00Z", "message": {"model": "m-small", "content": [], "usage": {"output_tokens": 2}}},
                     {"type": "assistant", "timestamp": "2026-11-22T09:00:01Z", "message": {"model": "m-small", "content": [], "usage": {"output_tokens": 3}}},
                     {"type": "user", "timestamp": "2026-11-22T09:00:00Z", "message": {"content": "my secret question"}}]
            (Path(temp) / "s.jsonl").write_text("\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8")
            result = usage.count(Path(temp), set(), tokens=True)
            self.assertEqual(result["tokens_by_model"]["m-big"], {"input": 3, "output": 40, "cache_read": 100, "cache_write": 20})
            self.assertEqual(result["tokens_by_day"]["2026-11-22"], {"output": 10})  # entries without an id each count
            self.assertNotIn("secret", json.dumps(result))
            self.assertNotIn("tokens_by_model", usage.count(Path(temp), set()))


if __name__ == "__main__":
    unittest.main()

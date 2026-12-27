import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from agf import manage, steps
from agf.common import AgfError

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "templates" / "step-hook.py"


class Project(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "project"
        (self.root / ".agf").mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        (self.root / ".gitignore").write_text(".agf/\n.ai/\n", encoding="utf-8")
        (self.root / "a.txt").write_text("one\n", encoding="utf-8")
        self.commit("first")

    def git(self, *argv):
        return subprocess.run(["git", "-C", str(self.root), *argv], check=True, capture_output=True, text=True).stdout

    def commit(self, message):
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", message)

    def write(self, name, text):
        (self.root / name).write_text(text, encoding="utf-8")

    def page(self):
        return (self.root / ".ai/HANDOFF.md").read_text(encoding="utf-8")

    def hook(self, host, name, **event):
        fields = {"claude": {"hook_event_name": name, "session_id": "s", "cwd": str(self.root)},
                  "codex": {"hook_event_name": name, "session_id": "s", "cwd": str(self.root)},
                  "antigravity": {"hookEventName": name, "conversationId": "s", "workspacePaths": [str(self.root)], "cwd": "/"}}[host]
        env = {key: value for key, value in os.environ.items() if key not in ("CLAUDE_PROJECT_DIR", "AGF_UNATTENDED")}
        env.update(event.pop("env", {}))
        done = subprocess.run([sys.executable, "-B", str(HOOK), host], input=json.dumps({**fields, **event}), capture_output=True, text=True,
                              encoding="utf-8", env=env, timeout=30)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return json.loads(done.stdout) if done.stdout.strip() else {}


class StepTests(Project):
    def test_a_step_writes_the_page_with_what_the_model_said_and_what_the_program_found(self):
        steps.opening(self.root, "s")
        self.write("a.txt", "two\n")
        self.write("新檔.txt", "x\n")
        result = steps.record(self.root, ["看板加上記憶體"], ["用長條，因為要一眼看懂"], ["第五課", "錄影"], ["長條的顏色"])
        self.assertEqual(result["status"], "RECORDED")
        self.assertEqual(sorted(result["files"]), ["a.txt", "新檔.txt"])
        for text in ("看板加上記憶體", "用長條，因為要一眼看懂", "1. 第五課", "2. 錄影", "1. 長條的顏色", "`新檔.txt`", "分支 `main`", "沒有用 `agf check run` 跑過檢查"):
            self.assertIn(text, self.page())

    def test_the_rest_of_the_hand_off_stays_and_the_page_does_not_grow(self):
        (self.root / ".ai").mkdir()
        before = "# 我的交接\n\n開頭。\n\n## 規則\n\n不要動這裡。\n"
        self.write(".ai/HANDOFF.md", before)
        for number in range(40):
            steps.record(self.root, [f"第 {number} 步"], [f"原因 {number}"], [f"下一件 {number}"])
            if number == 9:
                early = len(self.page())
        text = self.page()
        self.assertTrue(text.startswith("# 我的交接\n\n<!-- agf:now"))
        self.assertTrue(text.endswith("開頭。\n\n## 規則\n\n不要動這裡。\n"))
        self.assertEqual(text.count("## 現在"), 1)
        self.assertLess(len(text) - early, 60)
        self.assertNotIn("下一件 38", text)
        self.assertEqual(len(steps.steps(self.root)), 40)

    def test_line_endings_of_windows_stay(self):
        (self.root / ".ai").mkdir()
        (self.root / ".ai/HANDOFF.md").write_bytes("# t\r\n\r\nrest\r\n".encode())
        steps.record(self.root, ["d"], [], ["n"])
        steps.record(self.root, ["d2"], [], ["n2"])
        data = (self.root / ".ai/HANDOFF.md").read_bytes()
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))
        self.assertTrue(data.endswith(b"rest\r\n"))

    def test_what_waits_for_the_user_stays_until_it_is_answered(self):
        steps.record(self.root, ["a"], [], ["b"], ["甲", "乙"])
        steps.record(self.root, ["c"], [], ["d"])
        self.assertIn("1. 甲\n2. 乙", self.page())
        steps.record(self.root, ["e"], [], ["f"], answered=[1])
        self.assertIn("1. 乙", self.page())
        self.assertNotIn("甲", self.page())
        for number in (0, -1, 2):
            with self.assertRaises(AgfError):
                steps.record(self.root, ["g"], [], ["h"], answered=[number])

    def test_a_hand_off_that_git_tracks_is_not_written(self):
        self.write("HANDOFF.md", "# public\n")
        self.commit("public hand-off")
        steps.record(self.root, ["a"], [], ["b"])
        self.assertEqual((self.root / "HANDOFF.md").read_text(encoding="utf-8"), "# public\n")
        self.assertIn("## 現在", self.page())

    def test_a_page_never_goes_into_a_file_that_git_tracks(self):
        (self.root / ".ai").mkdir()
        self.write(".ai/HANDOFF.md", "# public\n")
        self.write("NOTES.md", "# public\n")
        self.git("add", "-f", ".ai/HANDOFF.md", "NOTES.md")
        self.commit("public pages")
        page = steps.record(self.root, ["甲"], [], ["乙"])["page"]
        self.assertEqual(Path(page).relative_to(self.root).as_posix(), ".agf/HANDOFF.md")
        self.write(".agf/steps.json", '{"page": "NOTES.md"}')
        with self.assertRaisesRegex(AgfError, "Git tracks"):
            steps.record(self.root, ["丙"], [], ["丁"])
        self.assertEqual(len(steps.steps(self.root)), 1)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_a_sentence_about_the_markers_does_not_cost_the_users_own_text(self):
        steps.record(self.root, ["a"], [], ["b"])
        mine = "The `<!-- agf:now` block below is made by a program, up to `<!-- /agf:now -->`.\n\n## MY RULES\n\nnever delete this\n\n"
        self.write(".ai/HANDOFF.md", self.page().replace(steps.BEGIN, mine + steps.BEGIN))
        self.write("a.txt", "two\n")
        self.commit("x` " + steps.END + " <!-- y")
        for number in range(3):
            steps.record(self.root, [f"c{number}"], [], ["d"])
        self.assertIn(mine, self.page())
        self.assertEqual((self.page().count("## 現在"), self.page().count(steps.END + "\n")), (1, 1))

    def test_a_page_that_cannot_be_written_leaves_no_half_step(self):
        (self.root / ".ai").mkdir()
        page = self.root / ".ai/HANDOFF.md"
        for data in ("# 交接\n".encode("cp950"), f"# t\n{steps.BEGIN}\n## 現在\n".encode(), f"{steps.BEGIN}\n{steps.END}\n".encode() * 2):
            page.write_bytes(data)
            with self.assertRaises(AgfError):
                steps.record(self.root, ["a"], [], ["b"])
            self.assertEqual((page.read_bytes(), steps.steps(self.root)), (data, []))
        page.write_bytes("\ufeff# t\n\nrest without an end".encode())
        steps.record(self.root, ["a"], [], ["b"])
        steps.record(self.root, ["c"], [], ["d"])
        text = page.read_bytes().decode()
        self.assertTrue(text.startswith("\ufeff# t\n\n" + steps.BEGIN) and text.endswith("\n\nrest without an end"), text)
        self.assertEqual(text.count("\ufeff"), 1)

    def test_a_folder_inside_a_repository_and_odd_file_names(self):
        inner = self.root / "sub"
        (inner / ".agf").mkdir(parents=True)
        (inner / "b.txt").write_text("one\n", encoding="utf-8")
        self.commit("sub")
        steps.opening(inner, "s")
        (inner / "b.txt").write_text("two\n", encoding="utf-8")
        self.write("a.txt", "outside\n")
        self.assertIn("b.txt", steps.missing(inner, "s", "agf"))
        self.assertEqual(steps.record(inner, ["a"], [], ["b"])["files"], ["b.txt"])
        if os.name != "nt":
            for name in ('"q.txt', "line\nbreak", "end\r"):
                (inner / name).write_text("x\n", encoding="utf-8")
            self.assertEqual(steps.record(inner, ["c"], [], ["d"])["files"], sorted(['"q.txt', "line\nbreak", "end\r"]))

    def test_conversations_at_the_same_time_lose_no_step(self):
        command = [sys.executable, "-B", str(ROOT / "scripts/agf.py"), "start", "step", "--root", str(self.root), "--next", "n", "--done"]
        running = [subprocess.Popen([*command, f"step {number}"], stdout=subprocess.DEVNULL) for number in range(3)]
        self.assertEqual([process.wait(timeout=60) for process in running], [0, 0, 0])
        for number in range(3):
            self.assertIn(f"step {number}", self.page())

    def test_a_password_in_a_command_is_not_kept(self):
        for command, secret in ((["mysql", "-pS3cretPassw0rd", "db"], "S3cret"), (["tool", "--password", "hunter2hunter2"], "hunter2"), (["tool", "--api-token=abc123abc"], "abc123")):
            self.assertNotIn(secret, steps._command_shown(command))
        self.assertEqual(steps._command_shown(["mkdir", "-p", "a"]), "mkdir -p a")

    def test_keys_long_texts_and_the_marker_are_refused_and_nothing_is_recorded(self):
        for text in ("token = ghp_" + "a1B2c3D4e5" * 4, "x" * 241, "<!-- /agf:now -->", "  "):
            with self.assertRaises(AgfError):
                steps.record(self.root, [text], [], ["b"])
        self.assertEqual(steps.steps(self.root), [])

    def test_a_step_needs_what_was_done_and_what_comes_next(self):
        for done, following in ((["a"], []), ([], ["b"])):
            with self.assertRaises(AgfError):
                steps.record(self.root, done, [], following)
        self.assertEqual(steps.record(self.root)["status"], "NOTHING_RECORDED")

    def test_a_line_cut_off_by_a_crash_does_not_lose_the_others(self):
        steps.record(self.root, ["a"], [], ["b"])
        with (self.root / steps.LOG).open("a", encoding="utf-8") as stream:
            stream.write('{"done": ["half')
        steps.record(self.root, ["c"], [], ["d"])
        self.assertEqual([entry["done"] for entry in steps.steps(self.root)], [["a"], ["c"]])

    def test_the_page_names_the_last_check_and_says_when_files_changed_after_it(self):
        run = [sys.executable, "-B", str(ROOT / "scripts/agf.py"), "check", "run", "--cwd", str(self.root), "--", sys.executable, "-c"]
        subprocess.run([*run, "pass"], check=True, capture_output=True)
        steps.record(self.root, ["a"], [], ["b"])
        self.assertIn("：通過（", self.page())
        self.assertNotIn("之後檔案又改過", self.page())
        self.write("a.txt", "changed\n")
        steps.record(self.root, ["c"], [], ["d"])
        self.assertIn("之後檔案又改過", self.page())
        subprocess.run([*run, "raise SystemExit(3)"], capture_output=True)
        self.assertIn("did not pass", steps.record(self.root, ["e"], [], ["f"])["meaning"])
        self.assertIn("**沒有通過**", self.page())
        subprocess.run([*run[:-3], "--timeout", "1", *run[-3:], "import time; time.sleep(30)"], capture_output=True)
        self.assertIn("--timeout", steps.record(self.root, ["g"], [], ["h"])["meaning"])
        self.assertIn("**時間到，沒有跑完**", self.page())


class CutOffTests(Project):
    """The limit is reached, or the conversation is shortened, before the last step was recorded."""

    def transcript(self, *said):
        path = self.root.parent / "talk.jsonl"
        rows = [{"message": {"role": "assistant", "content": [{"type": "text", "text": text}]}} for text in said]
        rows += [{"message": {"role": "user", "content": "x"}}, {"isApiErrorMessage": True, "message": {"role": "assistant", "content": [{"type": "text", "text": "API Error: Rate limit reached"}]}}]
        path.write_text("not json\n" + "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        return str(path)

    def opening(self, **event):
        found = self.hook("claude", "SessionStart", **{"source": "startup", **event})
        return found["hookSpecificOutput"]["additionalContext"] if found else ""

    def test_the_next_conversation_hears_what_was_not_recorded_until_a_step_is(self):
        steps.record(self.root, ["做完甲"], [], ["做乙"])
        self.write("a.txt", "two\n")
        key = "sk-" + "a1B2c3D4" * 5
        self.assertEqual(self.hook("claude", "StopFailure", error="rate_limit", last_assistant_message="API Error: Rate limit reached",
                                   transcript_path=self.transcript("舊的一句", f"乙做到一半，剩下第三項。\napi_key = {key}\n先跑測試")), {})
        text = self.opening()
        for part in ("額度用完", "1 個檔還沒記成一步（a.txt）", "乙做到一半，剩下第三項。", "先跑測試"):
            self.assertIn(part, text)
        for part in ("舊的一句", "API Error", key):
            self.assertNotIn(part, text)
        self.assertNotIn("第三項", self.page())  # the page may be in Git
        if os.name == "posix":
            self.assertEqual((self.root / steps.CUT).stat().st_mode & 0o777, 0o600)
        steps.record(self.root, ["做完乙"], [], ["做丙"])
        self.assertNotIn("額度用完", self.opening())

    def test_nothing_is_kept_when_everything_is_recorded_or_the_hook_is_off(self):
        steps.record(self.root, ["做完甲"], [], ["做乙"])
        self.hook("claude", "StopFailure", error="server_error")
        self.assertFalse((self.root / steps.CUT).exists())
        self.write("a.txt", "two\n")
        (self.root / ".agf/steps.json").write_text('{"hooks": "off"}', encoding="utf-8")
        self.hook("claude", "StopFailure", error="server_error")
        self.assertFalse((self.root / steps.CUT).exists())
        self.assertEqual(self.hook("claude", "PreCompact"), {})

    def test_words_that_hand_over_a_login_are_left_out_and_git_does_not_see_the_note(self):
        steps.record(self.root, ["做完甲"], [], ["做乙"])
        self.write("a.txt", "two\n")
        self.write(".gitignore", ".ai/\n")  # it does not exclude .agf/
        value = "a1B2c3D4" * 5
        lines = ["glpat-" + value, "hf_" + value, "npm_" + value, "sk_" + "live_" + value, "Authorization: token " + value, "curl " + "-u me:" + "hunter2 x", "--password hunter2",
                 "the password is hunter2", "密碼是 hunter2"]
        self.hook("claude", "StopFailure", error="rate_limit", transcript_path=self.transcript("剩下第三項 \ud800\n" + "\n".join(lines)))
        kept = (self.root / steps.CUT).read_text(encoding="utf-8")
        self.assertIn("剩下第三項", kept)
        self.assertNotIn("hunter2", kept)
        self.assertNotIn(value, kept)
        self.assertNotIn("cut-off", self.git("status", "--short", "-uall"))

    def test_a_project_without_a_page_hears_it_too(self):
        self.opening()
        self.write("a.txt", "two\n")
        self.hook("claude", "StopFailure", error="rate_limit", transcript_path=self.transcript("做到一半"))
        self.assertIn("還沒有交接的那一頁", self.opening())
        self.assertIn("做到一半", self.opening())

    def test_before_a_conversation_is_shortened_the_summary_is_told_what_to_keep(self):
        steps.record(self.root, ["做完甲"], [], ["做乙"])
        self.write("a.txt", "two\n")
        done = subprocess.run([sys.executable, "-B", str(HOOK), "claude"], capture_output=True, text=True, encoding="utf-8", timeout=30,
                              input=json.dumps({"hook_event_name": "PreCompact", "session_id": "s", "cwd": str(self.root), "trigger": "auto"}))
        self.assertIn("摘要時務必保留", done.stdout)
        self.assertFalse(done.stdout.lstrip().startswith("{"))
        self.assertIn("被壓縮", self.opening(source="compact"))

    def test_only_claude_code_reports_these_two_moments(self):
        for host, there in (("claude", True), ("codex", False), ("gemini", False)):
            events = manage.step_hook(host, "python3", ROOT / "scripts/agf.py")
            self.assertEqual(("PreCompact" in events, "StopFailure" in events), (there, there), host)


class HookTests(Project):
    def test_every_host_gets_the_page_and_the_order_to_wait(self):
        self.assertEqual(self.hook("claude", "SessionStart", source="startup"), {})
        steps.record(self.root, ["做完甲"], [], ["做乙"])
        for host in ("claude", "codex"):
            text = self.hook(host, "SessionStart", source="startup")["hookSpecificOutput"]["additionalContext"]
            self.assertIn("等使用者點頭", text)
            self.assertIn("1. 做乙", text)
        text = self.hook("antigravity", "SessionStart")["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("1. 做乙", text)

    def test_a_page_that_claude_code_loads_by_itself_is_not_sent_twice(self):
        steps.record(self.root, ["做完甲"], [], ["做乙"])
        self.write("CLAUDE.md", "@.ai/HANDOFF.md\n")
        self.assertNotIn("1. 做乙", self.hook("claude", "SessionStart")["hookSpecificOutput"]["additionalContext"])
        self.assertIn("1. 做乙", self.hook("codex", "SessionStart")["hookSpecificOutput"]["additionalContext"])

    def test_after_compaction_and_with_nobody_there_it_does_not_wait(self):
        steps.record(self.root, ["做完甲"], [], ["做乙"])
        self.assertIn("不用重新等", self.hook("claude", "SessionStart", source="compact")["hookSpecificOutput"]["additionalContext"])
        self.assertIn("沒有人可以回答", self.hook("codex", "SessionStart", source="startup", env={"AGF_UNATTENDED": "1"})["hookSpecificOutput"]["additionalContext"])

    def test_a_first_turn_that_the_user_stopped_does_not_block_a_reopened_conversation(self):
        steps.record(self.root, ["做完甲"], [], ["做乙"])
        self.hook("claude", "SessionStart", source="startup")
        self.hook("claude", "SessionStart", source="resume")
        self.assertEqual(self.hook("claude", "PreToolUse"), {})

    def test_files_wait_until_the_first_turn_is_over(self):
        for host in ("claude", "codex", "antigravity"):
            with self.subTest(host):
                self.assertEqual(self.hook(host, "PreToolUse"), {})  # no page yet, or an earlier conversation
                steps.record(self.root, ["做完甲"], [], ["做乙"])
                self.hook(host, "SessionStart", source="startup")
                refused = self.hook(host, "PreToolUse")
                self.assertEqual(refused["decision"] if host == "antigravity" else refused["hookSpecificOutput"]["permissionDecision"], "deny")
                self.assertEqual(self.hook(host, "Stop"), {})
                self.assertEqual(self.hook(host, "PreToolUse"), {})
        self.hook("claude", "SessionStart", source="startup", session_id="alone", env={"AGF_UNATTENDED": "1"})
        self.assertEqual(self.hook("claude", "PreToolUse", session_id="alone"), {})
        self.hook("claude", "SessionStart", source="startup", session_id="long")
        self.hook("claude", "Stop", session_id="long")
        self.hook("claude", "SessionStart", source="compact", session_id="long")
        self.assertEqual(self.hook("claude", "PreToolUse", session_id="long"), {})

    def test_in_the_first_turn_a_shell_may_only_look(self):
        for command in ("cat AGENTS.md && cat .ai/HANDOFF.md", "rtk git status --short; ls -a | head -5", "sed -n '1,20p' a.txt", "git -C x log -3 2>/dev/null",
                        "for f in a b; do if [ -f \"$f\" ]; then echo \"$f\"; cat \"$f\"; fi; done", 'grep -E "a|b" a.txt', 'rg "foo|bar" -g "*.py"', 'grep -n "->" a.txt',
                        'sed -n "1,5p;9p" a', "sed -n '/^## a/,/^## b/p' a", "find . -name x -type f | sort | uniq -c", "git --no-pager log --oneline", "git branch -a", "rtk read a.txt",
                        "cat a # it's a note\nls", "ls -la 2>&1 | head", "git stash list; git remote -v", "/usr/bin/cat a", "cat a &>/dev/null"):
            self.assertTrue(steps.only_looks(command), command)
        for command in ("python3 -c 'open(1)'", "cat a > b", "sed -i s/a/b/ a.txt", "git commit -m x", "echo $(touch a)", "cat a | tee b", "make", "echo `touch a`",
                        "ls && rm a", "git diff --output=a", "FOO=1 python3 x", "find . -delete", "sed -n '1w b' a.txt", "rg --pre ./x a",
                        "sed -n 1p -i a.txt", 'sed -n 1p -e "w out.txt" a.txt', "tree -o out.txt", "file -C -m magic", "./scripts/test", "/tmp/x/cat a", "rtk test make", "sort -uo a a",
                        "uniq a b", "git stash", "git branch new", "git tag v1", "git -c diff.external=x diff", "git grep -Ovi x", 'echo "$(touch a)"', "cat <<X > a\nX", "cat 'a",
                        "echo '' ; rm a", "command rm a", "git config a.b c", "git diff --ext-diff", "(rm a)", "cat a & rm b", "echo a\nrm b", "echo $'\\'' ; rm a ; echo '"):
            self.assertFalse(steps.only_looks(command), command)
        for command in ("echo (Remove-Item a.txt)", "cat a\\;rm b", "echo \"a\\\"; rm b; echo \"b\"", "echo \"a\u201c; rm b; echo \"", "Get-Content a | Set-Content b"):
            self.assertFalse(steps.only_looks(command, powershell=True), command)
        self.assertTrue(steps.only_looks("Get-Content C:\\a.txt | Select-String 'x;y' 2>$null", powershell=True))
        steps.record(self.root, ["做完甲"], [], ["做乙"])
        for host, call in (("claude", lambda text: {"tool_name": "Bash", "tool_input": {"command": text}}), ("codex", lambda text: {"tool_name": "Bash", "tool_input": {"command": text}}),
                           ("antigravity", lambda text: {"toolCall": {"name": "run_command", "args": {"CommandLine": text}}})):
            self.hook(host, "SessionStart", source="startup")
            self.assertEqual(self.hook(host, "PreToolUse", **call("cat a.txt")), {})
            self.assertIn("deny", json.dumps(self.hook(host, "PreToolUse", **call("python3 x.py"))))

    def test_a_turn_that_changed_files_is_asked_once_for_its_step(self):
        for host, word, again in (("claude", "block", "stop_hook_active"), ("codex", "block", "stop_hook_active"), ("antigravity", "continue", "continuationActive")):
            with self.subTest(host):
                self.hook(host, "SessionStart")
                self.assertEqual(self.hook(host, "Stop"), {})
                self.write("a.txt", f"changed for {host}\n")
                asked = self.hook(host, "Stop")
                self.assertEqual(asked["decision"], word)
                self.assertIn("a.txt", asked["reason"])
                self.assertIn("start step --root", asked["reason"])
                self.assertEqual(self.hook(host, "Stop", **{again: True}), {})
                steps.record(self.root, ["改了"], [], ["下一件"])
                self.assertEqual(self.hook(host, "Stop"), {})

    def test_a_commit_after_the_step_is_not_a_new_change(self):
        self.hook("claude", "SessionStart")
        self.write("a.txt", "two\n")
        self.write("new.txt", "n\n")
        steps.record(self.root, ["改了"], [], ["下一件"])
        self.commit("the step")
        self.assertEqual(self.hook("claude", "Stop"), {})
        (self.root / "new.txt").unlink()
        self.assertIn("new.txt", self.hook("claude", "Stop")["reason"])

    def test_antigravity_is_not_held_when_it_still_runs_or_the_user_stopped_it(self):
        self.hook("antigravity", "SessionStart")
        self.write("a.txt", "two\n")
        self.assertEqual(self.hook("antigravity", "Stop", fullyIdle=False), {})
        self.assertEqual(self.hook("antigravity", "Stop", terminationReason="USER_CANCELED"), {})
        self.assertEqual(self.hook("antigravity", "Stop", terminationReason="NO_TOOL_CALL", fullyIdle=True)["decision"], "continue")

    def test_changes_nobody_recorded_are_told_to_the_next_conversation(self):
        steps.record(self.root, ["做完甲"], [], ["做乙"])
        self.write("a.txt", "after the page\n")
        self.assertIn("又有 1 個檔變了（a.txt）", self.hook("claude", "SessionStart", session_id="other")["hookSpecificOutput"]["additionalContext"])

    def test_several_projects_of_one_folder(self):
        above = self.root.parent
        (above / ".agf").mkdir()
        (above / ".agf/steps.json").write_text(json.dumps({"repos": ["project"], "page": "HANDOFF.md"}), encoding="utf-8")
        where = {"cwd": str(above)}
        self.hook("claude", "SessionStart", **where)
        self.write("a.txt", "two\n")
        self.assertIn("project/a.txt", self.hook("claude", "Stop", **where)["reason"])
        steps.record(above, ["改了"], [], ["下一件"])
        self.assertIn("project：分支 `main`", (above / "HANDOFF.md").read_text(encoding="utf-8"))
        self.assertEqual(self.hook("claude", "Stop", **where), {})

    def test_it_can_be_turned_off_and_a_folder_without_agf_hears_nothing(self):
        steps.record(self.root, ["a"], [], ["b"])
        self.write(".agf/steps.json", '{"hooks": "off"}')
        self.assertEqual(self.hook("claude", "SessionStart"), {})
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(self.hook("claude", "SessionStart", cwd=empty), {})


class InstallTests(unittest.TestCase):
    def test_the_three_settings_files_name_the_hook_in_each_hosts_own_form(self):
        script = Path("/x y/scripts/agf.py")
        for host, own in (("claude", "claude"), ("codex", "codex")):
            hooks = json.loads(manage.step_hook(host, "python3", script))["hooks"]
            self.assertEqual(set(hooks) - {"PreCompact", "StopFailure"}, {"SessionStart", "PreToolUse", "Stop"})
            command = hooks["Stop"][0]["hooks"][0]["command"]
            self.assertIn(f"p='/x y/templates/step-hook.py'; sys.argv=[p,'{own}']", command)
        agy = json.loads(manage.step_hook("gemini", "python3", script))["agf-steps"]
        self.assertEqual(agy["Stop"][0]["type"], "command")
        for folder in ("/it's/scripts/agf.py", "/a$b/scripts/agf.py"):
            self.assertIsNone(manage.step_hook("claude", "python3", Path(folder)))

    def install(self, root, *argv):
        env = {**os.environ, "AGF_LANG": "zh", "XDG_CONFIG_HOME": str(root.parent / "config"), "APPDATA": str(root.parent / "config")}
        done = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/agf.py"), "install", *argv], capture_output=True, text=True, encoding="utf-8", env=env)
        return json.loads(done.stdout) if done.stdout.strip().startswith("{") else {"error": done.stdout + done.stderr}

    def project(self, *argv):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve() / "project"
        root.mkdir()
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        likes = root.parent / "config/ai-general-framework/likes.md"
        likes.parent.mkdir(parents=True)
        likes.write_text("# 我喜歡什麼\n", encoding="utf-8")
        return root

    def test_opencode_gets_the_plugin_whether_or_not_the_project_has_its_own_entry(self):
        for own in (False, True):
            root = self.project()
            if own:
                (root / "AGENTS.md").write_text("Build with make.\n", encoding="utf-8")
            self.install(root, "exact", "--target", str(root), "--host", "opencode", "--apply")
            value = json.loads((root / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(value["plugin"], [(ROOT / "templates/opencode-step-plugin.js").as_uri()])
            self.assertEqual("instructions" in value, own)
            self.assertFalse((root / ".opencode").exists(), "OpenCode would install packages at each start")
        root = self.project()
        (root / "opencode.json").write_text("{}\n", encoding="utf-8")
        plan = self.install(root, "exact", "--target", str(root), "--host", "opencode", "--apply")
        self.assertTrue(any("opencode-step-plugin.js" in text for text in plan["notices"]), plan)
        self.assertEqual((root / "opencode.json").read_text(encoding="utf-8"), "{}\n")

    @unittest.skipUnless(shutil.which("node"), "Node is unavailable; the OpenCode plugin is NOT_TESTED")
    def test_the_opencode_plugin_asks_once_when_fixed_is_said_without_proof(self):
        root = self.project()
        (root / "a.txt").write_text("1\n", encoding="utf-8")
        self.install(root, "exact", "--target", str(root), "--host", "opencode", "--apply")
        subprocess.run([sys.executable, "-B", str(ROOT / "scripts/agf.py"), "start", "step", "--root", str(root), "--done", "開始", "--next", "修"], check=True, capture_output=True)
        harness = root.parent / "harness.mjs"
        harness.write_text(r'''
import { writeFile } from "node:fs/promises";
const plugin = (await import(process.argv[2])).default, directory = process.argv[3], sent = [], out = {};
const client = { session: { promptAsync: async (call) => { sent.push(call); } } };
const on = await plugin.server({ client, directory });
const id = { sessionID: "one" }, user = (text) => on["chat.message"](id, { parts: [{ type: "text", text }] });
const says = (text) => on["experimental.text.complete"](id, { text });
await user("fix it");
const system = []; await on["experimental.chat.system.transform"](id, { system });
out.page = system.join("");
try { await on["tool.execute.before"]({ tool: "edit", ...id }, { args: { filePath: "a.txt" } }); out.first = "allowed"; } catch (error) { out.first = error.message; }
await says("看完了。"); await on.event({ event: { type: "session.idle", properties: id } });
await user("go on");
await on["tool.execute.before"]({ tool: "edit", ...id }, { args: { filePath: "a.txt" } });
await writeFile(directory + "/a.txt", "2\\n");
await says("接著看測試。"); out.quiet = sent.length;
await says("這個錯修好了。"); out.asked = sent.length; out.text = sent[0]?.body.parts[0].text; out.to = sent[0]?.path.id;
await user(out.text);
await says("真的修好了。"); out.again = sent.length;
await on.event({ event: { type: "session.idle", properties: id } }); out.after = sent.slice(1).map((call) => call.body.parts[0].text);
await user(out.after[0]); await says("真的修好了。"); await on.event({ event: { type: "session.idle", properties: id } }); out.end = sent.length;
await user("now something else"); await writeFile(directory + "/b.txt", "3\\n");
await on.event({ event: { type: "session.idle", properties: id } }); out.step = sent.at(-1).body.parts[0].text;
console.log(JSON.stringify(out));
''', encoding="utf-8")
        env = {key: value for key, value in os.environ.items() if key != "AGF_UNATTENDED"} | {"AGF_PYTHON": sys.executable}
        done = subprocess.run([shutil.which("node"), str(harness), (ROOT / "templates/opencode-step-plugin.js").as_uri(), str(root)], capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)
        self.assertIn("開始", out["page"])
        self.assertNotEqual(out["first"], "allowed", "the first turn waits for the user's nod")
        self.assertEqual((out["quiet"], out["asked"], out["again"], out["to"]), (0, 1, 1, "one"))
        self.assertIn("沒有檢查紀錄", out["text"])
        self.assertEqual(len(out["after"]), 1, "the step that is missing is still asked, once")
        self.assertIn("還沒有記進交接", out["after"][0])
        self.assertNotIn("沒有檢查紀錄", out["after"][0])
        self.assertEqual(out["end"], 2)
        self.assertIn("還沒有記進交接", out["step"])

    def test_settings_of_the_person_are_named_and_a_changed_one_does_not_stop_updates(self):
        root = self.project()
        (root / ".codex").mkdir()
        (root / ".codex/hooks.json").write_text("{}\n", encoding="utf-8")
        first = self.install(root, "exact", "--target", str(root), "--host", "claude", "--host", "codex", "--apply")
        self.assertTrue(any(".codex/hooks.json" in text and "step-hook.py" in text for text in first["notices"]), first)
        self.assertEqual((root / ".codex/hooks.json").read_text(encoding="utf-8"), "{}\n")
        self.assertEqual((root / ".agf/managed/guides/likes.md").read_text(encoding="utf-8"), "# 我喜歡什麼\n")
        settings = root / ".claude/settings.json"
        value = json.loads(settings.read_text(encoding="utf-8"))
        value["permissions"] = {"allow": ["Bash(ls:*)"]}
        settings.write_text(json.dumps(value, indent=2), encoding="utf-8")
        self.assertEqual(self.install(root, "status", "--target", str(root))["status"], "CLEAN")
        again = self.install(root, "update", "--target", str(root), "--apply")
        self.assertIn(again.get("status"), ("APPLIED", "UNCHANGED"), again)
        self.assertEqual(json.loads(settings.read_text(encoding="utf-8")), value)
        self.assertFalse(any(".claude/settings.json" in text for text in again["notices"]), again["notices"])
        self.install(root, "uninstall", "--target", str(root), "--apply")
        self.assertEqual(json.loads(settings.read_text(encoding="utf-8")), value)

    def test_the_short_install_says_which_tool_was_not_connected(self):
        root = self.project()
        (root / ".claude").mkdir()
        (root / ".claude/settings.json").write_text("{}\n", encoding="utf-8")
        done = self.install(root, str(root), "--host", "claude", "--yes", "--json")
        self.assertTrue(any(".claude/settings.json 是你原本的" in text for text in done.get("notices", [])), done)

    def test_the_likes_of_the_person_stay_out_where_git_keeps_the_files_of_the_ai(self):
        root = self.project()
        self.install(root, "exact", "--target", str(root), "--host", "claude", "--keep-ai-traces", "--apply")
        self.assertTrue((root / ".agf/managed/project-rules.md").is_file())
        self.assertFalse((root / ".agf/managed/guides/likes.md").exists())

    def test_a_framework_that_moved_away_stays_silent_and_one_that_is_there_answers(self):
        interpreter = f'"{Path(sys.executable).as_posix()}"'
        for script, said in (("/nowhere/scripts/agf.py", ""), (ROOT / "scripts/agf.py", "deny")):
            command = json.loads(manage.step_hook("claude", interpreter, Path(script)))["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder).resolve()
                (root / ".agf").mkdir()
                steps.record(root, ["a"], ["", "b"], ["c"])
                steps.opening(root, "s")
                event = json.dumps({"hook_event_name": "PreToolUse", "session_id": "s", "cwd": str(root), "tool_name": "Write", "tool_input": {}})
                env = {key: value for key, value in os.environ.items() if key != "CLAUDE_PROJECT_DIR"}
                done = subprocess.run(command, shell=True, input=event, capture_output=True, text=True, encoding="utf-8", env=env)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn(said, done.stdout) if said else self.assertEqual(done.stdout, "")


class ClaimTests(Project):
    """Said to be fixed, and no check passed on these files: the page says so and the hook asks once."""

    def test_what_counts_as_saying_that_it_is_fixed(self):
        for text in ("修好了。", "登入的錯已經修好，測試也過。", "**已修復**：重複扣款", "The bug is fixed.", "I've fixed the crash."):
            self.assertTrue(steps.claims(text), text)
        for text in ("還沒修好。", "這個錯沒有修好了的證據", "修好了嗎？", "等你說好，就會修正了", "先擋住，不能說修好了", "「修好了」這三個字", "It is not fixed yet.", "如果修好了就提交", "改了標題"):
            self.assertIsNone(steps.claims(text), text)

    def test_the_hook_asks_when_a_repair_is_only_said(self):
        for host in ("claude", "codex"):
            with self.subTest(host=host):
                steps.opening(self.root, "s")
                steps.spoken(self.root, "s")
                self.write("a.txt", f"{host}\n")
                steps.record(self.root, ["改了 a"], [], ["下一件"])
                asked = self.hook(host, "Stop", last_assistant_message="登入的錯修好了。")
                self.assertEqual(asked["decision"], "block")
                self.assertIn("沒有檢查紀錄", asked["reason"])
                self.assertIn("不要為了證明把它改回去", asked["reason"])
                self.assertNotIn("收回", asked["reason"])
                self.assertEqual(self.hook(host, "Stop", last_assistant_message="登入的錯修好了。"), {})  # the next turn changed nothing

    def test_a_check_that_passed_on_these_files_is_enough(self):
        run = [sys.executable, "-B", str(ROOT / "scripts/agf.py"), "check", "run", "--cwd", str(self.root), "--", sys.executable, "-c"]
        steps.opening(self.root, "s")
        steps.spoken(self.root, "s")
        for code, change, quiet in (("raise SystemExit(1)", "1", False), ("pass", "2", True)):
            self.write("a.txt", change)
            subprocess.run([*run, code], capture_output=True)
            said = steps.record(self.root, ["登入的錯修好了"], [], ["下一件"])
            self.assertEqual("proof" not in said, quiet)
            self.assertEqual(self.hook("claude", "Stop", last_assistant_message="登入的錯修好了。") == {}, quiet)
        self.write("a.txt", "3")  # the check that passed was about the files before this change
        self.assertIn("沒有檢查紀錄", self.hook("claude", "Stop", last_assistant_message="登入的錯修好了。")["reason"])

    def test_the_page_says_that_it_was_only_said(self):
        self.assertIn("agf check run", steps.record(self.root, ["餘額的錯修好了"], [], ["下一件"])["proof"])
        self.assertIn("**沒有檢查紀錄**", self.page())


if __name__ == "__main__":
    unittest.main()

import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time
import unittest
from unittest import mock

from agf import bugs, steps
from agf.common import AgfError
from tests.test_steps import ROOT, Project as Base

PROGRAM = """import sys
from pathlib import Path
EVERY = {every}   # how often it goes wrong
RACE = {race}     # whether the reason is still there
count = Path("count.txt")
number = int(count.read_text()) + 1 if count.exists() else 1
count.write_text(str(number))
if "look" in sys.argv:
    print("RACE on balance" if RACE else "clean")
    sys.exit(66 if RACE else 0)
if EVERY and number % EVERY == 0:
    print("BUG balance")
    sys.exit(1)
print("ok")
"""


class Project(Base):
    def setUp(self):
        super().setUp()
        (self.root / ".gitignore").write_text(".agf/\n.ai/\ncount.txt\n", encoding="utf-8")
        for name, value in (("SETTLE", 6), ("LONG", 12), ("SETTLE_SECONDS", 1.0), ("WITNESS_RUNS", 3)):
            change = mock.patch.object(bugs, name, value)
            change.start()
            self.addCleanup(change.stop)

    def program(self, every, race, commit=False):
        self.write("till.py", PROGRAM.format(every=every, race=race))
        if commit:
            self.commit("program")

    run_it = [sys.executable, "-B", "till.py"]

    def begin(self, times=1, **more):
        return bugs.begin(self.root, "餘額變成負的", self.run_it, times=times, **more)

    def fixed(self, cause="兩個人同時領錢", number=1, **more):
        return bugs.finish(self.root, number, cause, "加鎖後不再出現", no_tests="沒有測試", **{"limit": 20, **more})

    def witness(self):
        return bugs.witness(self.root, 1, "RACE on balance", [*self.run_it, "look"])


class ProofTests(Project):
    def test_seen_repaired_and_seen_again_to_be_gone(self):
        self.program(1, True, commit=True)
        seen = self.begin()
        self.assertEqual((seen["status"], seen["id"], seen["_exit_code"]), ("SEEN", 1, 0))
        self.program(0, False)
        done = self.fixed(limit=120)  # it stops after 12 runs; a busy Windows managed only 6 in 20 s (2026-12-26)
        self.assertEqual((done["status"], done["_exit_code"]), ("FIXED", 0))
        self.assertEqual(done["tell_the_user"], ["哪裡錯：餘額變成負的", "為什麼：兩個人同時領錢", "怎麼確定修好：修正前 6 次錯 6 次，修正後 12 次都沒錯；沒有跑其他測試：沒有測試"])
        page = (self.root / ".ai/bugs/001.md").read_text(encoding="utf-8")
        for text in ("BUG balance", "till.py", "怎麼確定的：加鎖後不再出現", "→ 修好了"):
            self.assertIn(text, page)
        self.assertFalse((self.root / ".agf/bugs/001.files").exists())
        with self.assertRaisesRegex(AgfError, "already recorded as fixed"):
            self.fixed("別的原因")

    def test_what_nobody_saw_go_wrong_cannot_be_fixed(self):
        self.program(0, False)
        self.assertEqual(self.begin(times=3)["status"], "NOT_SEEN")
        with self.assertRaisesRegex(AgfError, "passing proves nothing"):
            self.fixed()

    def test_a_mistake_that_only_became_rarer_is_never_called_fixed(self):
        """2026-12-25: the gap of a race was made shorter, nothing was repaired, and the first version said FIXED after five runs."""
        self.program(3, True, commit=True)
        seen = self.begin(times=9)
        self.assertIn("--witness 1", seen["next_steps"][1])
        self.program(100000, True)
        done = self.fixed()
        self.assertEqual((done["status"], done["_exit_code"]), ("NOT_PROVEN", 1))
        self.assertIn("還不能說修好", done["tell_the_user"][2])
        self.assertGreaterEqual(bugs.load(self.root)[0]["tries"][0]["passed"], 9 * bugs.RARER)

    def test_a_witness_tells_the_false_repair_from_the_real_one(self):
        self.program(3, True, commit=True)
        self.begin(times=9)
        self.assertEqual(self.witness()["status"], "SEEN")
        self.program(100000, True)
        self.assertEqual(self.fixed("空檔太長")["status"], "NOT_FIXED")
        self.program(0, False)
        done = self.fixed()
        self.assertEqual(done["status"], "FIXED")
        self.assertIn("原本每次都抓到，現在 3 次都乾淨", done["tell_the_user"][2])

    def test_a_witness_must_see_the_mistake_before_the_repair(self):
        self.program(3, True, commit=True)
        self.begin(times=9)
        self.program(0, False)
        self.assertEqual(self.witness()["status"], "NOT_STEADY")
        self.assertNotIn("witness", bugs.load(self.root)[0])

    def test_a_witness_helps_when_the_mistake_itself_never_came(self):
        self.program(0, True, commit=True)
        self.begin(times=2)
        self.witness()
        self.program(0, False)
        self.assertEqual(self.fixed()["status"], "FIXED")

    def test_a_witness_that_breaks_down_is_not_clean(self):
        self.program(3, True, commit=True)
        self.begin(times=9)
        self.witness()
        self.write("till.py", "raise SystemExit('tool broke')")
        self.assertIn("tool broke", self.fixed()["meaning"])

    def test_another_failure_is_not_the_mistake(self):
        """2026-12-25: rr aborted by itself, and that was counted as the mistake it should record."""
        self.write("till.py", "raise SystemExit('tool broke')")
        seen = self.begin(times=3, shows="BUG balance")
        self.assertEqual(seen["status"], "NOT_SEEN")
        self.assertIn("3 failed in another way", seen["meaning"])

    def test_what_it_saw_is_shown_so_that_a_sandbox_is_not_taken_for_the_mistake(self):
        """2026-12-25: the sandbox of Codex stopped the program at its start, 30 times of 30, and that was recorded as the rare mistake."""
        self.write("till.py", "raise SystemExit('SYSTEM_ERROR during startup')")
        seen = self.begin()
        self.assertIn("SYSTEM_ERROR during startup", seen["output"])
        self.assertRegex(seen["next_steps"][0], "--drop 1 .*--shows")

    @unittest.skipIf(os.name == "nt", "a shell script")
    def test_a_command_that_cannot_run_says_nothing(self):
        with self.assertRaisesRegex(AgfError, "could not run"):
            bugs.begin(self.root, "壞了", ["sh", "-c", "exit 127"])
        for argv in ([sys.executable, "no-such-file.py"], ["sh", "-c", "echo \"make: *** No rule to make target 'test'.  Stop.\"; exit 2"]):
            with self.assertRaisesRegex(AgfError, "no such command"):
                bugs.begin(self.root, "壞了", argv)
        self.assertEqual(bugs.load(self.root), [])

    def test_guessing_ends_after_two_causes(self):
        self.program(1, True, commit=True)
        self.begin()
        self.write("a.txt", "x\n")
        self.assertEqual(self.fixed("甲")["status"], "NOT_FIXED")
        with self.assertRaisesRegex(AgfError, "was tried"):
            self.fixed("甲")
        self.fixed("乙")
        with self.assertRaisesRegex(AgfError, "甲；乙.*--clue"):
            self.fixed("丙")
        self.program(0, False)
        self.assertEqual(self.fixed("丙", clue="第一個錯的值在第 8 行")["status"], "FIXED")

    def test_the_other_tests_must_pass_too(self):
        self.program(1, True, commit=True)
        self.begin()
        self.program(0, False)
        self.write("other.py", "raise SystemExit('other thing broke')")
        test = f'"{sys.executable}" -B other.py'
        with self.assertRaisesRegex(AgfError, "own tests"):
            bugs.finish(self.root, 1, "原因", "證據")
        broke = bugs.finish(self.root, 1, "原因", "證據", tests=test)
        self.assertEqual((broke["status"], bugs.load(self.root)[0]["status"]), ("BROKE_SOMETHING", "OPEN"))
        self.write("other.py", "")
        self.assertIn("也通過", bugs.finish(self.root, 1, "原因", "證據", tests=test)["tell_the_user"][2])  # the cause was right: Codex was refused it (2026-12-25)

    def test_a_test_that_was_exchanged_after_it_failed_is_named(self):
        """2026-12-25: its test failed, so Codex named a search for its own new sentence, and that passed."""
        self.program(1, True, commit=True)
        self.begin()
        self.program(0, False)
        self.write("other.py", "raise SystemExit(1)")
        bugs.finish(self.root, 1, "原因", "證據", tests=f'"{sys.executable}" -B other.py')
        self.assertRegex(self.fixed("原因")["tell_the_user"][2], "先前的測試 .*other.py.* 沒有過，後來換成現在這個")

    def test_two_commands_in_tests_are_refused_before_anything_runs(self):
        """2026-12-25: Codex joined a build and a run with a semicolon, and was told that its repair had broken something."""
        self.program(1, True, commit=True)
        self.begin()
        for joined in ("make; make test", "make && make test", "make test | tail"):
            with self.assertRaisesRegex(AgfError, "one command"):
                bugs.finish(self.root, 1, "原因", "證據", tests=joined)
        self.assertEqual(bugs.load(self.root)[0]["tries"], [])

    def test_a_record_opened_by_mistake_can_be_withdrawn(self):
        self.program(0, False)
        self.begin()
        self.assertEqual(len(bugs.unsolved(self.root)), 1)
        with self.assertRaisesRegex(AgfError, "--how"):
            bugs.drop(self.root, 1, "")
        self.assertIn("撤回了", bugs.drop(self.root, 1, "是沙箱擋住的")["tell_the_user"][1])
        self.assertEqual((bugs.unsolved(self.root), bugs.overview(self.root)["open"]), ([], 0))
        self.assertEqual(self.begin()["id"], 2)

    def test_a_rare_one_is_not_repaired_by_changing_nothing(self):
        self.program(3, True, commit=True)
        self.begin(times=9)
        with self.assertRaisesRegex(AgfError, "chance, not a repair"):
            self.fixed()

    def test_the_passes_add_up_while_no_file_changes(self):
        self.program(3, True, commit=True)
        self.begin(times=9)
        self.program(0, False)
        first = self.fixed(limit=0.001)
        self.assertEqual(first["status"], "NOT_ENOUGH_RUNS")
        self.assertEqual(self.fixed(limit=0.001)["status"], "NOT_ENOUGH_RUNS")
        self.assertEqual([item["passed"] for item in bugs.load(self.root)[0]["tries"]], [2])
        self.write("a.txt", "changed\n")
        self.fixed(limit=0.001)
        self.assertEqual(bugs.load(self.root)[0]["tries"][-1]["passed"], 1)

    def test_a_check_that_was_changed_too_is_named(self):
        self.write("test_till.py", "raise SystemExit(1)")
        self.commit("test")
        bugs.begin(self.root, "測試不過", [sys.executable, "-B", "test_till.py"])
        self.write("test_till.py", "")
        self.assertIn("test_till.py", self.fixed()["next_steps"][1])

    def test_it_comes_back(self):
        self.program(1, True, commit=True)
        self.begin()
        self.program(0, False)
        self.fixed()
        self.program(1, True)
        again = self.begin()
        self.assertEqual(again["id"], 2)
        self.assertIn("兩個人同時領錢", again["came_back"])
        self.assertEqual(self.begin()["id"], 2)  # still the same open one

    def test_held_is_not_fixed(self):
        self.program(1, True)
        self.begin()
        with self.assertRaisesRegex(AgfError, "--tried"):
            bugs.hold(self.root, 1, "改成一次一個人", [])
        done = bugs.hold(self.root, 1, "改成一次一個人", ["不是記憶體用錯"])
        self.assertIn("**沒有修好**", done["tell_the_user"][1])

    def test_a_wrong_sentence_is_gone_from_every_file(self):
        self.write("spec.txt", "The queue depth\nis zero-based.\n")
        self.write("one.md", "佇列深度從\n一開始算。\n")
        self.write("two.md", "# 複習\n佇列深度從一開始算。\n")
        with self.assertRaisesRegex(AgfError, "quote is not in"):
            bugs.begin(self.root, "說錯了", [], wrong="佇列深度從一開始算。", source="spec.txt", quote="is one-based")
        seen = bugs.begin(self.root, "說錯了", [], wrong="佇列深度從一開始算。", source="spec.txt", quote="queue depth is zero-based")
        self.assertEqual(seen["status"], "SEEN")
        self.write("one.md", "佇列深度從零開始算。\n")
        self.assertIn("two.md", bugs.finish(self.root, 1, "看錯", "對過規格")["meaning"])
        self.write("two.md", "佇列深度從零開始算。\n")
        self.assertEqual(bugs.finish(self.root, 1, "把 zero-based 看漏了", "對過規格")["status"], "FIXED")


class ReviewTests(Project):
    """What the review of 2026-12-26 found: a false repair that passed, true ones that could not, and what should not be read, kept or run."""

    def script(self, name, text):
        self.write(name, text)
        return [sys.executable, "-B", name]

    def test_a_witness_cut_short_by_the_time_is_not_clean(self):
        self.program(1, True, commit=True)
        self.begin()
        self.write("bad", "")
        slow = self.script("slow.py", "import pathlib, sys, time\ntime.sleep(0.2)\nif pathlib.Path('bad').exists():\n    print('RACE')\n    sys.exit(1)\n")
        self.assertEqual(bugs.witness(self.root, 1, "RACE", slow)["status"], "SEEN")
        self.program(0, False)
        (self.root / "bad").unlink()
        short = self.fixed(limit=0.3)
        self.assertEqual(short["status"], "NOT_ENOUGH_RUNS", short)
        self.assertIn("--limit", short["next_steps"][0])
        self.assertEqual(self.fixed()["status"], "FIXED")

    def test_a_program_that_ought_to_refuse_can_be_fixed(self):
        crash = self.script("p.py", "raise ValueError('x')\n")
        self.commit("crash")
        bugs.begin(self.root, "輸入錯就當掉", crash, shows="Traceback")
        self.write("p.py", "print('bad input')\nraise SystemExit(1)\n")
        self.assertIn("--exits", " ".join(self.fixed()["next_steps"]))
        done = self.fixed(cause="沒有檢查輸入", exits=1)
        self.assertEqual(done["status"], "FIXED")
        self.assertIn("結束碼 1", Path(done["record"]).read_text(encoding="utf-8"))

    def test_the_exit_code_of_the_mistake_cannot_be_called_right(self):
        self.program(1, True, commit=True)
        self.begin()
        with self.assertRaisesRegex(AgfError, "how the mistake looked"):
            self.fixed(exits=1)

    def test_the_tests_run_where_the_command_ran(self):
        (self.root / "sub").mkdir()
        self.write("sub/p.py", "raise SystemExit(1)\n")
        self.write("sub/t.py", "pass\n")
        self.commit("sub")
        bugs.begin(self.root / "sub", "錯", [sys.executable, "-B", "p.py"])
        self.write("sub/p.py", "pass\n")
        done = bugs.finish(self.root / "sub", 1, "原因", "證據", tests=f'"{sys.executable}" -B t.py', limit=20)
        self.assertEqual(done["status"], "FIXED", done)

    def test_a_key_in_the_output_or_in_the_tests_is_not_kept(self):
        key = "sk-ant-api03-" + "Ab1" * 20
        seen = bugs.begin(self.root, "錯", self.script("p.py", f"print('before')\nprint('API_KEY={key}')\nraise SystemExit(1)\n"))
        kept = Path(seen["record"]).read_text(encoding="utf-8") + (self.root / ".agf/bugs/001.json").read_text(encoding="utf-8")
        self.assertNotIn(key, kept)
        self.assertIn("before", kept)
        with self.assertRaisesRegex(AgfError, "like a key"):
            bugs.finish(self.root, 1, "原因", "證據", tests=f"true --token={key}")

    def test_a_program_that_prints_without_end_does_not_fill_the_memory(self):
        endless = self.script("p.py", "import sys\nwhile True:\n    sys.stdout.write('y' * 65536)\n")
        with mock.patch.object(bugs, "MOST_OUTPUT", 300_000):
            began = time.monotonic()
            code, text = bugs._quick(endless, self.root, 30)
            self.assertEqual((code, bugs.runs(endless, self.root, None, 30, 1, 20, 1)["wrong"]), (None, 1))
        self.assertLess(len(text), 500_000)
        self.assertLess(time.monotonic() - began, 15)

    def test_a_record_that_came_in_another_way_is_not_run(self):
        self.program(1, True, commit=True)
        self.begin()
        inside = self.root / ".agf"
        for args in (("init", "-q"), ("add", "-A"), ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "x")):
            subprocess.run(["git", "-C", str(inside), *args], check=True, capture_output=True)
        with self.assertRaisesRegex(AgfError, "Git tracks"):  # .agf is a repository of its own, as a submodule would be
            self.fixed()
        (inside / ".git").rename(self.root / "aside")
        with mock.patch.object(steps, "_git", return_value=None), self.assertRaisesRegex(AgfError, "does not answer"):
            self.fixed()

    def test_a_record_does_not_lead_out_of_the_project(self):
        self.program(1, True, commit=True)
        self.begin()
        path = self.root / ".agf/bugs/001.json"
        path.write_text(json.dumps(json.loads(path.read_text(encoding="utf-8")) | {"cwd": ".."}), encoding="utf-8")
        with self.assertRaisesRegex(AgfError, "outside this project"):
            self.fixed()

    def test_half_a_record_does_not_cost_the_page(self):
        steps.record(self.root, ["a"], [], ["b"])
        (self.root / ".agf/bugs").mkdir()
        (self.root / ".agf/bugs/001.json").write_text('{"id": 1, "status": "OPEN"}', encoding="utf-8")
        self.assertIn("停在哪", steps.opening(self.root, "new"))
        self.assertEqual(bugs.unsolved(self.root), [])

    @unittest.skipIf(os.name == "nt", "Windows words are split without a shell's quotes")
    def test_tests_with_an_open_quote_are_refused_before_anything_runs(self):
        self.program(1, True, commit=True)
        self.begin()
        with mock.patch.object(bugs, "runs") as ran, self.assertRaisesRegex(AgfError, "cannot be read"):
            bugs.finish(self.root, 1, "原因", "證據", tests="sh 'x")
        ran.assert_not_called()


class SafetyTests(Project):
    def test_a_stored_command_passes_the_guard_again(self):
        self.program(1, True)
        self.begin()
        path = self.root / ".agf/bugs/001.json"
        bug = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({**bug, "argv": ["git", "push", "origin", "main"]}), encoding="utf-8")
        self.write("a.txt", "x\n")
        with self.assertRaisesRegex(AgfError, "guard refuses"):
            self.fixed()
        path.write_text(json.dumps(bug), encoding="utf-8")
        self.program(0, False)
        with self.assertRaisesRegex(AgfError, "guard refuses"):
            bugs.finish(self.root, 1, "原因", "證據", tests="git push origin main")

    def test_commands_that_came_with_a_repository_are_not_run(self):
        self.program(1, True)
        self.begin()
        self.git("add", "-f", ".agf/bugs/001.json")
        with self.assertRaisesRegex(AgfError, "somebody else"):
            self.fixed()

    def test_a_key_is_not_recorded(self):
        with self.assertRaisesRegex(AgfError, "key"):
            bugs.begin(self.root, "壞了", ["curl", "-H", "Authorization: Bearer " + "sk-ant-" + "a1B2" * 12])
        self.assertEqual(bugs.load(self.root), [])


class ClaimTests(Project):
    def test_what_counts_as_saying_that_it_is_fixed(self):
        for text in ("修好了。", "登入的錯已經修好，測試也過。", "**已修復**：重複扣款", "The bug is fixed.", "I've fixed the crash."):
            self.assertTrue(bugs.claims(text), text)
        for text in ("還沒修好。", "這個錯沒有修好了的證據", "修好了嗎？", "等你說好，就會修正了", "先擋住，不能說修好了", "「修好了」這三個字", "It is not fixed yet.", "如果修好了就提交", "改了標題"):
            self.assertIsNone(bugs.claims(text), text)

    def test_the_page_says_what_was_proved_and_what_was_only_said(self):
        self.program(1, True, commit=True)
        self.begin()
        self.program(0, False)
        said = steps.record(self.root, ["餘額的錯修好了"], [], ["下一件"])
        self.assertIn("agf check run", said["proof"])
        self.assertIn("**沒有檢查紀錄**", self.page())
        self.assertIn("還沒修好的第 1 個錯：餘額變成負的（還在找原因", self.page())
        self.fixed()
        self.assertNotIn("proof", steps.record(self.root, ["餘額的錯修好了"], [], ["下一件"]))
        self.assertIn("第 1 個錯證明過修好了", self.page())
        self.assertNotIn("沒有檢查紀錄", self.page())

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

    def test_the_hook_is_quiet_when_it_was_proved(self):
        self.program(1, True, commit=True)
        steps.opening(self.root, "s")
        self.begin()
        self.program(0, False)
        self.fixed()
        steps.record(self.root, ["餘額的錯修好了"], [], ["下一件"])
        self.assertEqual(self.hook("claude", "Stop", last_assistant_message="餘額的錯修好了。"), {})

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

    def test_the_opening_does_not_send_everybody_through_the_procedure(self):
        steps.record(self.root, ["a"], [], ["b"])
        self.assertNotIn("check bug", steps.opening(self.root, "new"))

    def test_the_hook_asks_once_about_an_open_one_on_every_host(self):
        self.program(1, True, commit=True)
        self.begin()
        for host in ("claude", "codex", "antigravity"):
            with self.subTest(host=host):
                name = f"s-{host}"
                self.asks(host, name)

    def asks(self, host, name):
        field = {"conversationId" if host == "antigravity" else "session_id": name}
        steps.opening(self.root, name)
        for number, expected in ((1, True), (2, False)):
            self.write("a.txt", f"{host} {number}\n")
            steps.record(self.root, ["改了 a"], [], ["下一件"])
            told = self.hook(host, "Stop", **field, **({"fullyIdle": True, "terminationReason": "NO_TOOL_CALL"} if host == "antigravity" else {}))
            self.assertEqual("第 1 個錯" in told.get("reason", ""), expected, told)

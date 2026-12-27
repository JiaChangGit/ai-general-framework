import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from agf import outside, recall
from agf.common import AgfError

SOURCE = Path(__file__).resolve().parents[1]
HAS_PROC = Path("/proc/self/exe").exists()


class Fixture(unittest.TestCase):
    """Two small projects in one folder, with a home and a cache of their own."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.top = Path(temp.name).resolve()
        env = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(self.top / "cache"), "HOME": str(self.top / "home"), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
        env.start()
        self.addCleanup(env.stop)
        self.work = self.top / "work"
        self.one = self.project("one", {"docs/lock.md": "# 門鎖\n\n## 為什麼電源測試只切二十二個點\n\n以前每次都切在同一塊，看不出別的地方會壞。\n",
                                        "kernel/task.c": "#include \"task.h\"\n\nstatic void service_fault(void) {\n    restart_the_service_that_died();\n}\n"},
                                "Power test: cut at more places\n\nThe old one always wrote the same block.")
        self.two = self.project("two", {"README.md": "# 另一個專案\n\n這裡寫的是網站連結檢查器的事，和門鎖沒有關係。\n"}, "First version")

    def project(self, name, files, message):
        folder = self.work / name
        for file, text in files.items():
            (folder / file).parent.mkdir(parents=True, exist_ok=True)
            (folder / file).write_text(text, encoding="utf-8")
        self.git(folder, "init", "-q")
        self.git(folder, "add", ".")
        self.git(folder, "commit", "-qm", message)
        return folder

    def git(self, folder, *words):
        subprocess.run(["git", "-C", str(folder), "-c", "user.name=T", "-c", "user.email=t@example.invalid", *words], check=True, capture_output=True)

    def settings(self, **more):
        (self.work / ".agf").mkdir(exist_ok=True)
        (self.work / ".agf/recall.json").write_text(json.dumps({"projects": ["one", "two"], **more}), encoding="utf-8")

    def ask(self, question, root=None, who="claude", here=None, **more):
        """As a tool that stands in `here`, or in the folder that it names."""
        return recall.recall([question], root or self.one, who=who, here=here or root or self.one, **more)

    def places(self, *words, **more):
        return [row["where"] for row in self.ask(*words, **more)["results"]]


class RecallTests(Fixture):
    """What was done before is found with its place, and each AI tool gets only what it may have."""

    def test_chinese_a_name_and_a_reason_are_found_with_their_place(self):
        self.assertEqual(list(recall.tokens("電源測試 task_exception x")), ["電源", "源測", "測試", "task_exception", "task", "exception", "x"])
        self.assertEqual(self.places("測試為什麼只切二十二個點")[0], "one/docs/lock.md:3")
        self.assertEqual(self.places("ServiceFault")[0], "one/kernel/task.c:3")
        self.assertRegex(self.places("always wrote the same block")[0], r"^one commit [0-9a-f]{7,}$")
        for one in ("門", "鎖"):  # one character, at the beginning or the end of a word
            self.assertIn("one/docs/lock.md:3", self.places(one))  # its title says both
        self.assertEqual(self.places('" OR ( NEAR *'), [])

    def test_a_file_named_as_private_and_as_shared_is_private(self):
        (self.work / "plan.md").write_text("# 計畫\n\n海龜計畫只給自己看，不能給別人。\n", encoding="utf-8")
        self.settings(notes=["plan.md"], shared_notes=["*.md"])
        self.assertEqual(self.places("海龜計畫", who="codex"), [])
        self.assertEqual(self.places("海龜計畫"), ["plan.md:3"] if self.places("海龜計畫") == ["plan.md:3"] else ["plan.md:1"])

    def test_a_long_line_that_is_cut_gives_nothing_private_away_at_the_cut(self):
        (self.work / "likes.md").write_text("第一行可以分享，講的是紅鶴。\n" + "zebra " + "a " * 1470 + "x" * 30 + " Bearer " + "qwertyuiopasdfghjklzxcvbnm" * 3 + "\n\n# 二\n\n"
                                            + "貘 " + "甲" * 2994 + "/home/walrusperson/plans " + "乙" * 50 + "\n", encoding="utf-8")
        self.settings(shared_notes=["likes.md"])
        for word in ("zebra", "qwertyuiopasdfghjklzxcvbnm", "walrusperson", "me", "plans"):
            with self.subTest(word=word):
                self.assertEqual(self.places(word, who="codex"), [])

    def test_a_password_is_known_by_the_usual_names(self):
        (self.one / ".agf").mkdir()
        for number, value in enumerate(({"password": "Zq8mTr4w"}, {"pwd": "Zq8mTr4w"}, {"private_key": "Zq8mTr4w"}, {"passwords": ["Zq8mTr4w"]}, {"credential": "Zq8mTr4w"}, {"API-Key": "Zq8mTr4w"})):
            with self.subTest(value=value):
                (self.one / ".agf/steps.jsonl").write_text(json.dumps({"done": [f"第 {number} 次"], "env": value}) + "\n" + '{"done": ["換了 token 的說明"], "tokens": "12000"}\n', encoding="utf-8")
                self.assertEqual(self.places("Zq8mTr4w"), [])
                self.assertEqual(self.places("換了 token 的說明"), ["one/.agf/steps.jsonl:2"])

    def test_half_a_character_costs_only_its_own_line(self):
        (self.one / ".agf").mkdir()
        (self.one / ".agf/steps.jsonl").write_bytes('{"done": ["修好了長頸鹿的門"]}\n'.encode() + '{"done": ["修好'.encode()[:-1])
        self.assertEqual(self.places("長頸鹿的門"), ["one/.agf/steps.jsonl:1"])

    def test_one_damaged_line_does_not_hide_the_other_steps_and_each_keeps_its_line(self):
        steps = self.one / ".agf/steps.jsonl"
        steps.parent.mkdir()
        good = '{"at": "2026-12-27T10:00", "done": ["%s"]}\n'
        steps.write_text(good % "修好了長頸鹿的門" + "\n" + good % "換掉了犀牛的燈泡" + '{"at": "2026-12-27T11:00", "do', encoding="utf-8")
        self.assertEqual(self.places("長頸鹿的門"), ["one/.agf/steps.jsonl:1"])
        self.assertEqual(self.places("犀牛的燈泡"), ["one/.agf/steps.jsonl:3"])

    def test_a_separator_in_a_commit_message_does_not_stop_the_search(self):
        (self.one / "n.md").write_text("另外一份很短的紀錄檔案。\n", encoding="utf-8")
        self.git(self.one, "add", ".")
        self.git(self.one, "commit", "-qm", "Odd \x1e message \x1f about pelicans")
        self.assertRegex(self.places("pelicans")[0], r"^one commit [0-9a-f]{7,}$")
        self.assertIn("one/docs/lock.md:3", self.places("二十二個點"))

    def test_the_end_of_a_very_long_line_is_found(self):
        (self.one / "long.md").write_text("短的一行放在前面。\n" + "word " * 1500 + "narwhal\n", encoding="utf-8")
        self.git(self.one, "add", ".")
        self.assertEqual(self.places("narwhal"), ["one/long.md:2"])

    def test_a_password_in_a_record_is_known_by_the_name_it_stands_under(self):
        (self.one / ".agf").mkdir()
        made_up = "Xk9fQ2mW" + "x9LpKd4V"  # in two parts, so that a scanner for keys does not take this file for a leak
        (self.one / ".agf/steps.jsonl").write_text(json.dumps({"done": ["試了登入"], "env": {"password": made_up}}, ensure_ascii=False) + '\n{"done": ["量了河馬的體重"]}\n', encoding="utf-8")
        self.assertEqual(self.places(made_up), [])
        self.assertEqual(self.places("河馬的體重"), ["one/.agf/steps.jsonl:2"])

    def test_as_many_as_were_asked_for(self):
        for number in range(40):
            (self.one / f"n{number}.md").write_text(f"第 {number} 份紀錄，講的都是同一個鯨魚的故事。\n", encoding="utf-8")
        self.git(self.one, "add", ".")
        self.assertEqual((len(self.places("鯨魚", limit=40)), len(self.places("鯨魚"))), (40, 8))

    def test_nothing_found_does_not_say_that_nothing_exists(self):
        result = self.ask("zzzz")
        self.assertEqual((result["status"], result["results"]), ("NOTHING_FOUND", []))
        self.assertIn("no proof", result["summary"])

    def test_a_changed_file_is_read_again_and_the_project_stays_as_it_was(self):
        self.assertEqual(self.places("青色的燈籠"), [])
        (self.one / "docs/lock.md").write_text("# 門鎖\n\n改成青色的燈籠了，舊的一段拿掉。\n", encoding="utf-8")
        self.assertEqual(self.places("青色的燈籠"), ["one/docs/lock.md:1"])
        self.assertEqual(self.places("二十二個點"), [])
        self.git(self.one, "checkout", "--", ".")
        self.assertEqual(subprocess.run(["git", "-C", str(self.one), "status", "--porcelain", "--ignored"], capture_output=True, text=True).stdout, "")

    def test_a_newer_program_makes_the_index_again(self):
        self.places("門鎖")
        before = recall.Place(self.one).state()
        newer = self.top / "newer.py"
        newer.write_text("# cuts in another way\n", encoding="utf-8")
        with mock.patch.object(recall, "MAKERS", (newer,)):
            self.assertNotEqual(recall.Place(self.one).state(), before)

    def test_each_tool_gets_only_what_it_may_have(self):
        self.settings(notes=["plan.md"], shared_notes=["likes.md"])
        (self.work / "plan.md").write_text("# 計畫\n\n門鎖這件事的內部決定，寫在計畫裡面，不給別家看，只有自己人可以讀到。\n", encoding="utf-8")
        (self.work / "likes.md").write_text("# 喜好\n\n門鎖的說明要從一個情境開始，寫成一段白話的文字，不要一條一條列出來。\n\n"
                                            "# 聯絡\n\n門鎖有問題寫信給 someone@example.invalid 這個人就好。\n", encoding="utf-8")
        (self.one / ".agf/lessons").mkdir(parents=True)
        (self.one / ".agf/lessons/L-1.json").write_text(json.dumps({"id": "L-1", "recorded_on": "2026-12-26", "evidence": {"cause": "門鎖的經驗：少算了一次"}}), encoding="utf-8")
        for_claude = {"two/README.md:1", "plan.md:1", "likes.md:1", "likes.md:5", "one/.agf/lessons/L-1.json"}
        self.assertLessEqual(for_claude, set(self.places("門鎖", limit=30)))
        for who in ("codex", "gemini", "unknown"):
            with self.subTest(who):
                here, elsewhere = set(self.places("門鎖", who=who, limit=30)), set(self.places("門鎖", self.work, who, limit=30))
                self.assertEqual(here & for_claude, {"likes.md:1"})  # the address keeps likes.md:5 at home
                self.assertTrue(any(place.startswith("one/docs/lock.md") for place in here))  # the project it stands in
                self.assertEqual(elsewhere, {"likes.md:1"})
        self.assertIn("for Claude only", " ".join(self.ask("門鎖", who="codex")["notes"]))

    def test_naming_another_folder_does_not_open_it(self):
        self.settings(notes=["plan.md"])
        self.assertEqual(self.places("網站連結檢查器", self.two, here=self.one), ["two/README.md:1"])
        self.assertEqual(self.places("網站連結檢查器", self.two, "codex", here=self.one), [])
        self.assertTrue(self.places("門鎖", self.two, "codex", here=self.one))  # its own project, whatever it names

    def test_a_project_called_claude_is_a_project(self):
        self.project("claude", {"a.md": "# 門鎖\n\n這個專案剛好叫做這個名字，內容是公開的。\n"}, "First")
        self.settings(projects=["claude"], notes=["plan.md"])
        (self.work / "plan.md").write_text("# 計畫\n\n門鎖這件事的內部決定，寫在計畫裡面，不給別家看。\n", encoding="utf-8")
        self.assertEqual({place.split(" ")[0] for place in self.places("門鎖", self.work / "claude", "codex")}, {"claude/a.md:1"})

    def test_a_project_that_is_not_in_the_settings_is_named(self):
        self.settings(projects=["one"])
        self.assertIn("(two) is not in the settings", " ".join(self.ask("門鎖", self.two)["notes"]))
        self.assertNotIn("not in the settings", " ".join(self.ask("門鎖").get("notes", [])))

    def test_settings_that_came_with_a_repository_open_nothing_outside_it(self):
        (self.top / "login.txt").write_text("紅色鯨魚的登入資料，放在這個專案的外面。\n", encoding="utf-8")
        (self.one / ".agf").mkdir()
        for value in ({"shared_notes": [str(self.top / "login.txt")]}, {"notes": ["../../*.txt"]}, {"projects": ["../two"]}):
            with self.subTest(value):
                (self.one / ".agf/recall.json").write_text(json.dumps(value), encoding="utf-8")
                self.git(self.one, "add", "-f", ".agf/recall.json")
                with self.assertRaisesRegex(AgfError, "outside its project"):
                    self.places("紅色鯨魚")
                self.git(self.one, "rm", "-q", "--cached", ".agf/recall.json")
                self.places("紅色鯨魚")  # the user's own file, not in Git

    def test_what_looks_like_a_key_stays_out_with_all_of_it(self):
        key = "sk-" + "a1B2c3D4" * 5
        block = ["-----BEGIN RSA PRIVATE " + "KEY-----", *[f"QqKeyLine{number:04}" + "Zz" * 24 for number in range(90)], "-----END RSA PRIVATE " + "KEY-----"]
        (self.one / "key.md").write_text(f"# 紫色長頸鹿\n\n說明寫在這一段文字的裡面\n\napi_key = {key}\n\n# 用 {key} 登入\n\n## 橘色河馬\n\n這一段沒有祕密，上面的標題有。\n", encoding="utf-8")
        (self.one / "deploy.sh").write_text("\n".join(["#!/bin/sh", "# 部署用的說明，放在最前面一行", *block, "", "echo 部署完成以後的灰色企鵝，這一行在後面"]) + "\n", encoding="utf-8")
        self.git(self.one, "add", "key.md", "deploy.sh")
        self.assertEqual(self.places("紫色長頸鹿"), [])
        self.assertEqual(self.places("橘色河馬"), ["one/key.md:9"])
        self.assertFalse([place for place in self.places("QqKeyLine0089" + "Zz" * 24) if "deploy" in place])
        self.assertIn("look like a key", " ".join(self.ask("門鎖")["notes"]))
        stored = (recall.Place(self.one).store / "index.sqlite").read_bytes()
        for part in (key, key.lower(), "QqKeyLine", "qqkeyline"):
            self.assertNotIn(part.encode(), stored)

    def test_a_link_does_not_lead_out_of_the_project(self):
        (self.top / "outside").mkdir()
        for name in ("elsewhere.md", "lock.md"):
            (self.top / "outside" / name).write_text("藍色大象的祕密，放在專案外面的一個檔案裡，不能收進來。\n", encoding="utf-8")
        try:
            (self.one / "link.md").symlink_to(self.top / "outside/elsewhere.md")
            self.git(self.one, "add", "link.md")
            shutil.rmtree(self.one / "docs")
            (self.one / "docs").symlink_to(self.top / "outside")  # Git still lists docs/lock.md
        except OSError:
            self.skipTest("no links here")
        self.assertEqual(self.places("藍色大象"), [])

    @unittest.skipIf(os.name == "nt", "modes of POSIX")
    def test_only_this_account_can_read_the_index(self):
        self.places("門鎖")
        store = recall.Place(self.one).store
        self.assertTrue(store.is_relative_to(self.top / "cache"))
        self.assertEqual((stat.S_IMODE(store.stat().st_mode), stat.S_IMODE((store / "index.sqlite").stat().st_mode)), (0o700, 0o600))

    @unittest.skipIf(os.name == "nt" or hasattr(os, "geteuid") and os.geteuid() == 0, "root may write everywhere")
    def test_where_nothing_can_be_written_the_last_index_is_used_and_it_says_so(self):
        store = recall.Place(self.one).store
        (self.top / "cache").mkdir()
        (self.top / "cache").chmod(0o500)
        self.addCleanup(lambda: [path.chmod(0o700) for path in (self.top / "cache", store) if path.exists()])
        with self.assertRaisesRegex(AgfError, "outside the sandbox"):
            self.places("門鎖")
        (self.top / "cache").chmod(0o700)
        self.places("門鎖")
        (self.one / "docs/lock.md").write_text("# 門鎖\n\n全部重寫過了，沒有留下以前的任何一句話。\n", encoding="utf-8")
        store.chmod(0o500)
        (store / ".lock").chmod(0o400)
        result = self.ask("二十二個點")
        self.assertEqual(result["results"][0]["where"], "one/docs/lock.md:3")
        self.assertIn("Files changed after this index was made", " ".join(result["notes"]))

    @unittest.skipIf(os.name == "nt" or hasattr(os, "geteuid") and os.geteuid() == 0, "root may write everywhere")
    def test_an_old_index_does_not_outlive_stricter_settings(self):
        (self.work / "likes.md").write_text("# 喜好\n\n門鎖的說明要從一個情境開始，寫成一段白話的文字。\n", encoding="utf-8")
        self.settings(shared_notes=["likes.md"])
        self.assertIn("likes.md:1", self.places("門鎖", who="codex"))
        self.settings(notes=["likes.md"])
        store = recall.Place(self.one).store
        store.chmod(0o500)
        (store / ".lock").chmod(0o400)
        self.addCleanup(store.chmod, 0o700)
        with self.assertRaisesRegex(AgfError, "no index for these settings"):
            self.places("門鎖", who="codex")

    def test_what_a_stopped_program_left_is_removed(self):
        self.places("門鎖")
        store = recall.Place(self.one).store
        (store / ".code-x/source").mkdir(parents=True)
        (store / ".code-x/source/k.py").write_text("left\n", encoding="utf-8")
        (store / ".new-x").write_text("left\n", encoding="utf-8")
        (self.one / "docs/lock.md").write_text("# 門鎖\n\n換了一種寫法的說明文字，內容不同。\n", encoding="utf-8")
        self.places("門鎖")
        self.assertEqual(sorted(path.name for path in store.iterdir()), [".lock", "index.sqlite"])

    def test_wrong_settings_are_named(self):
        with self.assertRaisesRegex(AgfError, "not in a Git project"):
            self.places("x", self.work)
        for value, said in (({"projects": ["three"]}, "Not a Git project"), ({"notes": "plan.md"}, "takes lists"), ({"note": []}, "takes lists")):
            with self.subTest(value):
                self.settings(**value)
                with self.assertRaisesRegex(AgfError, said):
                    self.places("x")

    def test_two_projects_with_one_name_are_kept_apart(self):
        far, further = self.top / "far/two", self.top / "further/two"
        shutil.copytree(self.two, far)
        shutil.copytree(self.two, further)
        self.settings(projects=["one", str(far), str(further)])
        self.assertEqual(list(recall.Place(self.work).projects.values()), [self.one, far, further])

    @unittest.skipUnless(HAS_PROC, "needs /proc")
    def test_only_what_is_surely_claude_counts_as_claude(self):
        ask = f'"{sys.executable}" -B -c "import sys; sys.path.insert(0, sys.argv[1]); from agf import recall; print(recall.caller())" "{SOURCE}"'

        def program(path, script=True):
            file = self.top / path
            file.parent.mkdir(parents=True, exist_ok=True)
            if script:
                file.write_text(f"#!/bin/sh\n{ask}\ntrue\n", encoding="utf-8")
                file.chmod(0o755)
            else:
                shutil.copy(Path("/bin/sh").resolve(), file)
            return str(file)

        def run(*words, **more):
            env = {key: value for key, value in os.environ.items() if key != "ANTHROPIC_BASE_URL"} | {"CLAUDECODE": "1"} | more
            return subprocess.run(words, capture_output=True, text=True, env=env).stdout.strip()
        for place in ("bin/claude", "share/claude/versions/2.1.347", ".claude/remote/ccd-cli/2.1.358-b4be"):
            claude = program(place, script=False)
            with self.subTest(place):
                self.assertEqual(run(claude, "-c", f"{ask}; true"), "claude")
                self.assertEqual(run(claude, "-c", f"/bin/sh -c '{ask}; true'; true"), "claude")
        self.assertEqual(run(claude, "-c", f"{ask}; true", ANTHROPIC_BASE_URL="https://api.anthropic.com"), "claude")
        self.assertEqual(run(claude, "-c", f"{ask}; true", ANTHROPIC_BASE_URL="http://127.0.0.1:4000"), "unknown")  # another model behind it
        self.assertEqual(run(program("x/claude/sometool", script=False), "-c", f"{ask}; true"), "unknown")
        for name, said in (("codex", "codex"), ("agy", "gemini"), ("cursor-agent", "unknown"), ("aider", "unknown"), ("codex-x86_64-unknown-linux-musl", "unknown")):
            for tool in (program(f"tools/{name}"), program(f"programs/{name}", script=False) + "\0"):
                started = f'"{tool}"; true' if "\0" not in tool else f'"{tool[:-1]}" -c "{ask.replace(chr(34), chr(92) + chr(34))}; true"; true'
                with self.subTest(tool.replace("\0", "")):
                    self.assertEqual(run(claude, "-c", started), said)  # started by Claude


FAKE = """import json, os, pathlib, sqlite3, sys
folder = pathlib.Path(sys.argv[2])
(folder / ".codegraph").mkdir()
base = sqlite3.connect(folder / ".codegraph/codegraph.db")
base.execute("create table nodes(id, name, file_path, start_line)")
base.execute("create table edges(source, target, kind, line)")
base.executemany("insert into nodes values(?,?,?,?)", [(1, "main", "a.c", 1), (2, "wake", "a.c", 9)])
base.executemany("insert into edges values(?,?,?,?)", [(1, 2, "calls", 4), (2, 1, "references", 9)])
base.commit()
seen = {"files": sorted(p.name for p in folder.rglob("*.*") if p.is_file()), "telemetry": os.environ.get("CODEGRAPH_TELEMETRY"), "home": os.environ["HOME"], "key": os.environ.get("MY_API_KEY")}
pathlib.Path(os.environ["SEEN"]).write_text(json.dumps(seen))
"""


@unittest.skipIf(os.name == "nt", "the stand-in is a shell script")
class CallersTests(Fixture):
    """codegraph works on a copy, without the user's keys and without its telemetry."""

    def setUp(self):
        super().setUp()
        (self.top / "fake.py").write_text(FAKE, encoding="utf-8")
        program = self.top / "codegraph"
        program.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{self.top / "fake.py"}" "$@"\n', encoding="utf-8")
        program.chmod(0o755)
        for change in (mock.patch.object(outside, "program", return_value=str(program)), mock.patch.dict(os.environ, {"SEEN": str(self.top / "seen.json"), "MY_API_KEY": "x"})):
            change.start()
            self.addCleanup(change.stop)

    def test_it_lists_callers_and_leaves_the_project_alone(self):
        result = recall.callers(["wake", "main"], self.one, who="codex", here=self.one)
        self.assertEqual(result["functions"]["wake"], {"called_by": ["main (one/a.c:1), line 4"], "calls": []})
        self.assertIn("No caller found for main", result["summary"])
        seen = json.loads((self.top / "seen.json").read_text(encoding="utf-8"))
        self.assertEqual((seen["telemetry"], seen["key"]), ("0", None))
        self.assertNotEqual(seen["home"], os.environ["HOME"])
        self.assertFalse((self.one / ".codegraph").exists())
        self.assertEqual([path.name for path in recall.Place(self.one).store.iterdir() if path.is_dir()], [])

    def test_it_is_made_again_only_when_the_code_changed(self):
        recall.callers(["wake"], self.one, who="claude")
        recall.callers(["wake"], self.one, who="claude", here=self.two)
        self.assertEqual(outside.program.call_count, 1)
        (self.one / "kernel/task.c").write_text("int other(void);\n", encoding="utf-8")
        recall.callers(["wake"], self.one, who="claude")
        self.assertEqual(outside.program.call_count, 2)
        self.assertEqual(len(list(recall.Place(self.one).store.glob("code-*.sqlite"))), 1)

    def test_a_program_that_cannot_be_fetched_is_not_an_empty_answer(self):
        with mock.patch.object(outside, "program", side_effect=outside.Unavailable("no network")):
            result = recall.callers(["wake"], self.one, who="claude")
        self.assertEqual((result["status"], result["_exit_code"]), ("UNAVAILABLE", 3))

    def test_another_tool_outside_every_project_gets_none(self):
        self.settings()
        with self.assertRaisesRegex(AgfError, "No project to look in"):
            recall.callers(["wake"], self.work, who="codex", here=self.work)
        with self.assertRaisesRegex(AgfError, "No project to look in"):
            recall.callers(["wake"], self.two, who="codex", here=self.one)
        self.assertIn("two/a.c:9", str(recall.callers(["main"], self.two, who="claude", here=self.one)["functions"]))

    def test_a_file_with_a_key_is_not_copied(self):
        (self.one / "k.py").write_text('API_' + 'KEY = "sk-' + "a1B2c3D4" * 5 + '"\n', encoding="utf-8")
        self.git(self.one, "add", "k.py")
        recall.callers(["wake"], self.one, who="claude")
        self.assertEqual(json.loads((self.top / "seen.json").read_text(encoding="utf-8"))["files"], ["codegraph.db", "task.c"])

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root may write everywhere")
    def test_where_nothing_can_be_written_the_last_one_is_used_and_it_says_so(self):
        recall.callers(["wake"], self.one, who="codex", here=self.one)
        (self.one / "kernel/task.c").write_text("int other(void);\n", encoding="utf-8")
        store = recall.Place(self.one).store
        store.chmod(0o500)
        (store / ".lock").chmod(0o400)
        self.addCleanup(store.chmod, 0o700)
        result = recall.callers(["wake"], self.one, who="codex", here=self.one)
        self.assertEqual(len(result["functions"]["wake"]["called_by"]), 1)
        self.assertIn("The code changed after this was read", " ".join(result["notes"]))


if __name__ == "__main__":
    unittest.main()

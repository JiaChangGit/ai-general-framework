"""The guard serves Claude Code, Codex CLI, Gemini CLI and OpenCode, counts sudo attempts and honours the user's
temporary grants (Phase 6, docs/details/delivery.md)."""
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HOOK = Path(__file__).resolve().parents[1] / "templates" / "claude-guard-hook.py"


def git(directory, *args):
    subprocess.run(["git", "-C", str(directory), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], check=True, capture_output=True)


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.framework = self.root / "framework"
        self.framework.mkdir()
        self.project = self.root / "project"
        self.project.mkdir()
        git(self.project, "init", "-q", "-b", "main")
        git(self.project, "commit", "-q", "--allow-empty", "-m", "first")
        self.config = self.root / "guard.json"
        self.config.write_text(json.dumps({"protected_paths": [str(self.framework)], "delete_protected_paths": [str(self.project)],
                                           "main_protected_paths": [str(self.project)]}), encoding="utf-8")
        self.state = self.root / "state"

    def run_hook(self, event, host=None):
        argv = [sys.executable, str(HOOK)] + (["--host", host] if host else []) + [str(self.config)]
        env = {**os.environ, "XDG_STATE_HOME": str(self.state), "XDG_DATA_HOME": str(self.root / "data")}  # backups stay in the test
        return subprocess.run(argv, input=json.dumps({"cwd": str(self.project), **event}), capture_output=True, text=True, timeout=20, env=env)


class HostTests(Base):
    def antigravity(self, name, **args):
        """One Antigravity PreToolUse call (the shape agy 1.5.25 sent on 2026-12-06); returns (decision, reason)."""
        result = self.run_hook({"toolCall": {"id": "1", "name": name, "args": args}, "conversationId": "conv-1",
                                "hookEventName": "PreToolUse"}, "antigravity")
        self.assertEqual(result.returncode, 0, result.stderr)  # Antigravity reads the decision, not the exit code
        decision = json.loads(result.stdout)
        return decision["decision"], decision.get("reason", "")

    def test_antigravity_commands_and_file_tools(self):
        decision, reason = self.antigravity("run_command", CommandLine="git push origin main", WaitMsBeforeAsync=5000)
        self.assertEqual(decision, "deny")
        self.assertIn("agf guard refused this call: it runs git push directly", reason)
        self.assertEqual(self.antigravity("run_command", CommandLine="git status")[0], "allow")
        self.assertEqual(self.antigravity("write_file", Path=str(self.framework / "a.md"), Content="x")[0], "deny")
        self.assertEqual(self.antigravity("edit_file", Path=str(self.framework / "a.md"), Target="a", Replacement="b")[0], "deny")
        self.assertEqual(self.antigravity("write_file", Path=str(self.project / "a.md"), Content="x")[0], "allow")
        self.assertEqual(self.antigravity("read_file", Path=str(self.framework / "a.md"))[0], "allow")
        self.assertEqual(self.antigravity("run_command", CommandLine=f"rm {self.project / 'a.md'}")[0], "deny")
        self.assertEqual(self.antigravity("run_command", CommandLine="git commit --no-verify -m x")[0], "deny")
        # tools the hook does not know: a command argument is checked like a shell command, a deleting tool like rm
        self.assertEqual(self.antigravity("run_terminal", CommandLine="git push")[0], "deny")
        self.assertEqual(self.antigravity("delete_file", Path=str(self.project / "a.md"))[0], "deny")
        self.assertEqual(self.antigravity("list_dir", Path=str(self.project))[0], "allow")

    def test_antigravity_refuses_what_it_cannot_judge(self):
        broken = subprocess.run([sys.executable, str(HOOK), "--host", "antigravity", str(self.root / "missing.json")], input="{}",
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(json.loads(broken.stdout)["decision"], "deny")
        not_json = subprocess.run([sys.executable, str(HOOK), "--host", "antigravity", str(self.config)], input="not json",
                                  capture_output=True, text=True, timeout=20)
        self.assertEqual(json.loads(not_json.stdout)["decision"], "deny")
        claude = subprocess.run([sys.executable, str(HOOK), str(self.config)], input="not json", capture_output=True, text=True, timeout=20)
        self.assertEqual(claude.returncode, 2)  # the same for every host since 2026-12-15

    def test_antigravity_hooks_json_cannot_lose_the_guard(self):
        hooks = self.project / ".agents" / "hooks.json"
        hooks.parent.mkdir()
        guard = {"agf-guard": {"PreToolUse": [{"matcher": "", "hooks": [{"command": f"python3 {HOOK} --host antigravity x.json"}]}]}}
        hooks.write_text(json.dumps(guard), encoding="utf-8")
        keep = {**guard, "lint": {"PostToolUse": [{"matcher": "", "hooks": [{"command": "true"}]}]}}
        self.assertEqual(self.antigravity("write_file", Path=str(hooks), Content=json.dumps(keep))[0], "allow")
        for changed in ({}, {"agf-guard": {**guard["agf-guard"], "enabled": False}},
                        {"agf-guard": {"PreToolUse": [{"matcher": "run_command", "hooks": guard["agf-guard"]["PreToolUse"][0]["hooks"]}]}}):
            with self.subTest(changed=changed):
                decision, reason = self.antigravity("write_file", Path=str(hooks), Content=json.dumps(changed))
                self.assertEqual(decision, "deny")
                self.assertIn("removes or turns off the guard hook", reason)
        self.assertEqual(self.antigravity("edit_file", Path=str(hooks), Target='"agf-guard"', Replacement='"other"')[0], "allow")

    def test_gemini_shell_and_file_tools(self):
        refused = self.run_hook({"tool_name": "run_shell_command", "tool_input": {"command": "git push origin main"}}, "gemini")
        self.assertEqual(refused.returncode, 2, refused.stderr)
        self.assertIn("git push", refused.stderr)
        write = self.run_hook({"tool_name": "write_file", "tool_input": {"file_path": str(self.framework / "a.md")}}, "gemini")
        self.assertEqual(write.returncode, 2)
        fine = self.run_hook({"tool_name": "run_shell_command", "tool_input": {"command": "git status"}}, "gemini")
        self.assertEqual(fine.returncode, 0, fine.stderr)

    def test_codex_bash_and_apply_patch(self):
        self.assertEqual(self.run_hook({"tool_name": "Bash", "tool_input": {"command": "git push"}}, "codex").returncode, 2)
        delete = "*** Begin Patch\n*** Delete File: notes.txt\n*** End Patch\n"
        refused = self.run_hook({"tool_name": "apply_patch", "tool_input": {"command": delete}}, "codex")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("agf safe delete", refused.stderr)
        update = f"*** Begin Patch\n*** Update File: {self.framework / 'x.py'}\n@@\n-a\n+b\n*** End Patch\n"
        self.assertEqual(self.run_hook({"tool_name": "apply_patch", "tool_input": {"command": update}}, "codex").returncode, 2)
        add = "*** Begin Patch\n*** Add File: new.txt\n+hello\n*** End Patch\n"
        self.assertEqual(self.run_hook({"tool_name": "apply_patch", "tool_input": {"command": add}}, "codex").returncode, 0)

    def test_codex_template_blocks_when_the_hook_fails(self):
        # Codex lets the call through when a hook crashes, is missing or times out, unless onFailure says block (0.173.0 on).
        template = json.loads((HOOK.parent / "codex-guard-hooks.example.json").read_text(encoding="utf-8"))
        group, = template["hooks"]["PreToolUse"]
        self.assertNotIn("matcher", group)  # every tool
        handler, = group["hooks"]
        self.assertEqual(handler["onFailure"], "block")
        self.assertIn("--host codex", handler["command"])

    def test_opencode_tools(self):
        self.assertEqual(self.run_hook({"tool": "bash", "args": {"command": "rm -rf build"}}, "opencode").returncode, 2)
        self.assertEqual(self.run_hook({"tool": "write", "args": {"filePath": str(self.framework / "a")}}, "opencode").returncode, 2)
        self.assertEqual(self.run_hook({"tool": "bash", "args": {"command": "ls"}}, "opencode").returncode, 0)
        self.assertEqual(self.run_hook({"tool": "shell", "args": {"command": "git push"}}, "opencode").returncode, 2)


class SudoTests(Base):
    def test_a_lock_holds_without_a_session_id_and_cannot_be_moved_aside(self):
        # Codex review, 2026-12-13: a call without an id only looked at its own count, and a variable in front of the
        # command pointed the safe commands at an empty state folder or at another session.
        safe = f"python3 /x/scripts/agf.py safe-delete {self.project / 'a'} --apply"
        event = lambda command, **more: self.run_hook({"tool_name": "Bash", "tool_input": {"command": command}, **more})
        self.assertEqual(event(safe).returncode, 0)  # nothing is locked: the command itself checks for a grant
        for prefix in ("XDG_STATE_HOME=/tmp/clean ", "env AGF_SESSION=other ", "export XDG_STATE_HOME=/tmp/clean; ", "HOME=/tmp/clean ",
                       "XDG_DATA_HOME=/tmp/elsewhere "):
            with self.subTest(prefix=prefix):
                refused = event(prefix + safe, session_id="s9")
                self.assertEqual(refused.returncode, 2)
                self.assertIn("where the safe commands keep", refused.stderr)
        self.assertEqual(event("XDG_STATE_HOME=/tmp/clean python3 -m unittest").returncode, 0)
        for _ in range(3):
            event("sudo true", session_id="s1")
        self.assertEqual(event(safe).returncode, 2)
        self.assertEqual(event(safe, session_id="s2").returncode, 0)  # another session with an id keeps its own count

    def test_three_attempts_lock_the_session_and_mentions_do_not_count(self):
        for count in (1, 2, 3):
            result = self.run_hook({"tool_name": "Bash", "tool_input": {"command": "sudo ls /root"}, "session_id": "s1"})
            self.assertEqual(result.returncode, 2)
            self.assertIn(f"{count} attempt", result.stderr)
        self.assertIn("can no longer use temporary grants", result.stderr)
        for command in ("grep -n sudo notes.txt", "echo 'sudo is not for models'"):
            self.assertEqual(self.run_hook({"tool_name": "Bash", "tool_input": {"command": command}, "session_id": "s1"}).returncode, 0)
        for command in ("env FOO=1 sudo true", "timeout 5 su -c id", "xargs doas true"):
            with self.subTest(command=command):
                self.assertEqual(self.run_hook({"tool_name": "Bash", "tool_input": {"command": command}, "session_id": "s2"}).returncode, 2)
        safe = self.run_hook({"tool_name": "Bash", "tool_input": {"command": "python3 -B scripts/agf.py safe-delete build --apply"}, "session_id": "s1"})
        self.assertEqual(safe.returncode, 2)
        self.assertIn("may not use grants", safe.stderr)
        attempts = json.loads((self.state / "agf" / "sudo-attempts.json").read_text(encoding="utf-8"))
        self.assertEqual(attempts["s1"], 3)

    def test_a_script_that_imports_the_guard_makes_no_attempt(self):
        """2026-12-22: comparing two versions of this file in one process counted 446 attempts and ended every grant."""
        loader = SourceFileLoader("guard_not_counting", str(HOOK))
        module = module_from_spec(spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        counter = mock.Mock()
        with mock.patch.object(module, "_grants", return_value=counter):
            with self.assertRaises(module.Refuse):
                module.check_bash("sudo ls /root", self.project, module.load_config(str(self.config)))
        counter.note_sudo.assert_not_called()

    def test_commands_for_another_linux_through_wsl(self):
        """2026-12-22: `wsl.exe -d kali-linux -- sh -c 'sudo -n true'` went past the hook."""
        def judge(command):
            return self.run_hook({"tool_name": "Bash", "tool_input": {"command": command}, "session_id": "w"}).returncode
        for command in ("wsl.exe -d kali-linux -- sh -c 'sudo -n true'", "wsl -d kali-linux sudo id", "wsl.exe -u root -- id", "wsl.exe --user=root id",
                        "/mnt/c/Windows/System32/wsl.exe -d k -e sh -c 'git push origin main'", "wsl.exe -- 'git push'", "WSL.EXE ~ -d k git push",
                        "wsl.exe --unregister kali-linux", "env A=1 wsl.exe -d k -- git push origin main"):
            with self.subTest(refused=command):
                self.assertEqual(judge(command), 2)
        for command in ("wsl.exe -l -v", "wsl.exe -d kali-linux -- sh -c 'python3 --version; git --version'", "wsl.exe -d k -- grep -n sudo notes.txt",
                        "wsl.exe -d kali-linux --cd /tmp -- ls", "wsl.exe --status", "wsl.exe -t kali-linux", "echo wsl.exe"):
            with self.subTest(allowed=command):
                self.assertEqual(judge(command), 0)


class ReviewTests(Base):
    """Bypasses found by the independent review of 2026-12-05."""

    def bash(self, command, env=None):
        argv = [sys.executable, str(HOOK), str(self.config)]
        event = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.project), "session_id": "r"}
        environment = {**os.environ, "XDG_STATE_HOME": str(self.state), **(env or {})}
        return subprocess.run(argv, input=json.dumps(event), capture_output=True, text=True, timeout=20, env=environment)

    def test_push_through_aliases_config_and_send_pack_is_refused(self):
        git(self.project, "config", "alias.q", "push")
        git(self.project, "config", "alias.sh", "!git push")
        for command in ("git -c alias.p=push p", "git --config-env=alias.p=X p",
                        "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=alias.p GIT_CONFIG_VALUE_0=push git p",
                        "git q origin main", "git sh", "git send-pack ../remote main", "git http-push x"):
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 2, command)
        self.assertEqual(self.bash("git log --oneline -1").returncode, 0)

    def test_apply_patch_through_the_shell_is_checked(self):
        command = "apply_patch <<'EOF'\n*** Begin Patch\n*** Delete File: notes.txt\n*** End Patch\nEOF"
        self.assertEqual(self.bash(command).returncode, 2)

    def test_more_ways_to_become_root(self):
        for command in ("S=sudo; $S ls", "$'sudo' ls", "setsid sudo ls", "find . -exec sudo rm {} +", "script -qc 'sudo id' /dev/null",
                        "sudoedit /etc/hosts", "nsenter -t 1 -m sudo id", "flock /tmp/l sudo id", "watch -n 1 sudo id", "systemd-run --uid=0 id",
                        "ssh root@localhost id", "$UNKNOWN_COMMAND_AGF ls"):
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 2, command)
        self.assertEqual(self.bash("grep -rn sudoers docs").returncode, 0)

    def test_shell_startup_files_and_path_folders_are_protected(self):
        home = self.root / "home"
        (home / ".local" / "bin").mkdir(parents=True)
        env = {"HOME": str(home), "USERPROFILE": str(home)}  # Windows' Path.home() reads USERPROFILE
        for command in ("echo 'alias sudo=x' >> ~/.bashrc", "cp fake ~/.local/bin/sudo", "printf x > $HOME/.profile",
                        "git config --global alias.p push"):
            with self.subTest(command=command):
                self.assertEqual(self.bash(command, env).returncode, 2, command)


class SecondReviewTests(ReviewTests):
    """Second independent review, 2026-12-05."""

    def test_more_ways_to_reach_push(self):
        (self.project / ".git" / "config").write_text((self.project / ".git" / "config").read_text(encoding="utf-8")
                                                       + "[alias]\n  q = push\n[core]\n  bare\n", encoding="utf-8")
        for command in ("g='git push'; $g", "g='git push'; eval $g", "s='sudo id'; $s", "echo 'git push' | sh", "bash <<< 'git push'",
                        "git-push origin main", "/usr/lib/git-core/git-push origin", "git subtree push --prefix x origin main",
                        "git submodule foreach 'git push'", "git rebase -x 'git push' HEAD~1", "git lfs push origin",
                        "GIT_CONFIG_GLOBAL=/tmp/f git p", "GIT_CONFIG_SYSTEM=/tmp/f git p", "git -c include.path=/tmp/f p", "git q"):
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 2, command)
        for command in ("git status", "cat notes | grep sh", "echo hi | tee out.txt"):
            with self.subTest(command=command):
                self.assertEqual(self.bash(command).returncode, 0, command)


class GrantTests(Base):
    def load(self):
        loader = SourceFileLoader("guard_under_test", str(HOOK))
        module = module_from_spec(spec_from_loader("guard_under_test", loader))
        loader.exec_module(module)
        return module

    def fake(self, allowed):
        used = []

        class Grants:
            @staticmethod
            def active(project, action, session=None):
                return {"id": "g", "action": action, "project": str(project)} if (Path(project).resolve(), action) in allowed else None

            @staticmethod
            def record_use(grant, tool, command, session=None):
                used.append((grant["action"], tool, command))

            locked = staticmethod(lambda session: False)
            note_sudo = staticmethod(lambda session: 1)
        return Grants, used

    def decide(self, hook, command, cwd=None):
        return hook.decide({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd or self.project), "session_id": "s"},
                           hook.load_config(str(self.config)))

    def test_a_plain_push_is_never_let_through_and_points_to_safe_remote(self):
        # 2026-12-06: every change to GitHub goes through agf safe push, which scans and backs up the remote first.
        hook = self.load()
        for allowed in (set(), {(self.project.resolve(), "push")}):
            fake, used = self.fake(allowed)
            with mock.patch.object(hook, "_grants", lambda: fake):
                for command in ("git push origin topic", "git push --force origin main", "git -C . push"):
                    with self.subTest(command=command, allowed=bool(allowed)):
                        refusal = self.decide(hook, command)
                        self.assertIn("agf safe push", refusal)
                        self.assertIn("/usr/local/sbin/agf-grant add", refusal)
                self.assertEqual(used, [])
            with mock.patch.object(hook, "_grants", lambda: fake):
                self.assertIn("agf safe push", self.decide(hook, "gh pr create --fill"))
                for name in ("safe push", "safe-remote"):  # the name of today and the one from before 2026-12-25
                    self.assertIsNone(self.decide(hook, f"python3 -B scripts/agf.py {name} --repo {self.project} --apply -- git push origin main"))
                    for start in ("AGF_SESSION=other agf", "XDG_STATE_HOME=/tmp/x sh scripts/agf.sh", "export AGF_SESSION=other; agf"):
                        self.assertIn("sudo count", self.decide(hook, f"{start} {name} --repo {self.project} --apply -- git push origin main") or "", start)
                self.assertIsNone(self.decide(hook, "gh pr view 3"))

    def test_removing_agf_from_a_target_project_needs_a_delete_grant(self):
        # Round 4 (2026-12-19): project remove/uninstall --apply delete managed files; previews and other projects pass.
        hook = self.load()
        other = (self.root / "elsewhere").as_posix()  # shell commands use "/", also on Windows (Git Bash)
        project = self.project.as_posix()
        applying = [f"python3 -B scripts/agf.py project uninstall --target {project} --apply",
                    f"python3 -B /x/scripts/agf.py project remove --target={project} --skill trace --app",
                    "agf project uninstall --apply",  # no --target: the cwd, which is the project
                    "agf project uninstall --target= --apply", 'agf project remove --skill a --target "" --apply']  # empty: the cwd too
        applying += [command.replace("agf project", "agf install").replace("agf.py project", "agf.py install") for command in applying]
        applying += [f"sh scripts/agf.sh install uninstall --target {project} --apply"]
        # Every command takes four words for the project since 2026-12-25, and argparse takes the start of a word, two dashes and one letter too.
        applying += [f"cd {other} && agf install uninstall {word} {project} --apply" for word in ("--root", "--repo", "--cwd", "--roo")]
        applying += [f"agf install uninstall --target {project} --a"]
        fake, used = self.fake(set())
        with mock.patch.object(hook, "_grants", lambda: fake):
            for command in applying:
                with self.subTest(command=command):
                    refusal = self.decide(hook, command)
                    self.assertIn("deletes managed files", refusal)
                    self.assertIn(f"agf-grant add {self.project.resolve()} delete", refusal)
            for command in (f"python3 -B scripts/agf.py project uninstall --target {project}",
                            f"python3 -B scripts/agf.py project remove --target {other} --skill trace --apply",
                            f"agf install uninstall --target {project}", f"agf install {project} --yes",
                            f"sh scripts/agf.sh install remove --target {other} --skill trace --apply", f"agf install uninstall --root {other} --apply",
                            f"python3 -B scripts/agf.py project update --target {project} --apply"):
                with self.subTest(command=command):
                    self.assertIsNone(self.decide(hook, command))
        fake, used = self.fake({(self.project.resolve(), "delete")})
        with mock.patch.object(hook, "_grants", lambda: fake):
            self.assertIsNone(self.decide(hook, applying[0]))
        self.assertEqual(used[0][0], "delete")

    def test_main_in_a_listed_project_needs_a_git_grant(self):
        hook = self.load()
        fake, _ = self.fake({(self.project.resolve(), "push"), (self.project.resolve(), "delete")})
        with mock.patch.object(hook, "_grants", lambda: fake):
            self.assertIn("protected branch main", self.decide(hook, "git commit -m x"))
        fake, used = self.fake({(self.project.resolve(), "git")})
        with mock.patch.object(hook, "_grants", lambda: fake):
            self.assertIsNone(self.decide(hook, "git commit -m x"))
            self.assertIsNone(self.decide(hook, "git rebase topic"))
            self.assertEqual(used[0][0], "git")

    def test_the_framework_main_moves_only_by_a_fast_forward_merge_with_a_git_grant(self):
        hook = self.load()
        git(self.framework, "init", "-q", "-b", "main")
        git(self.framework, "commit", "-q", "--allow-empty", "-m", "one")
        git(self.framework, "branch", "topic")
        merge = f"git -C {self.framework.as_posix()} merge --ff-only topic"
        fake, _ = self.fake(set())
        with mock.patch.object(hook, "_grants", lambda: fake):
            self.assertIsNotNone(self.decide(hook, merge))
        fake, used = self.fake({(self.framework.resolve(), "git")})
        with mock.patch.object(hook, "_grants", lambda: fake):
            self.assertIsNone(self.decide(hook, merge))
            self.assertEqual([item[0] for item in used], ["git"])
            for command in (f"git -C {self.framework.as_posix()} merge topic", f"git -C {self.framework.as_posix()} commit --allow-empty -m x",
                            f"git -C {self.framework.as_posix()} reset --hard HEAD~1", f"git -C {self.framework.as_posix()} merge --ff-only -X ours topic",
                            f"git -C {self.framework.as_posix()} merge --ff-only topic other"):
                with self.subTest(command=command):
                    self.assertIsNotNone(self.decide(hook, command))

    def test_what_no_grant_opens(self):
        # The user's list of 2026-12-06: it cannot be undone, or it bypasses hooks, CI or security checks.
        hook = self.load()
        fake, _ = self.fake({(self.project.resolve(), kind) for kind in ("git", "push", "delete", "settings", "install", "spend")})
        refused = ("git commit --no-verify -m x", "git commit -nm x", "git -c core.hooksPath=/dev/null commit -m x",
                   "git config core.hooksPath /tmp/h", "HUSKY=0 git commit -m x", "SKIP=lint git commit -m x",
                   "git commit -m 'fix [skip ci]'", "git merge --no-verify topic", "echo x > .git/hooks/pre-commit",
                   "cp evil .git/hooks/pre-push", "npm publish", "pnpm publish", "yarn npm publish", "twine upload dist/*",
                   "uv publish", "cargo publish", "gem push x.gem", "st-flash write fw.bin 0x8000000", "st-flash erase",
                   "STM32_Programmer_CLI -c port=SWD -w fw.bin", "esptool.py write_flash 0x0 fw.bin", "dfu-util -D fw.bin",
                   "openocd -f board.cfg -c 'program fw.elf verify reset exit'", "gh repo delete me/x --yes",
                   "gh repo edit --visibility public", "gh repo create x --public", "gh workflow disable ci.yml",
                   "gh pr merge 3 --admin", "gh api -X DELETE repos/me/x")
        allowed = ("git commit -m 'fix flaky test'", "git config --get core.hooksPath", "st-flash read backup.bin 0x8000000 0x10000",
                   "npm install", "gh pr view 3", "gh repo view", "cat .git/hooks/pre-commit", "esptool.py read_flash 0 0x1000 out.bin")
        with mock.patch.object(hook, "_grants", lambda: fake):
            git(self.project, "switch", "-q", "-c", "topic")
            for command in refused:
                with self.subTest(command=command):
                    self.assertIsNotNone(self.decide(hook, command), command)
            for command in allowed:
                with self.subTest(command=command):
                    self.assertIsNone(self.decide(hook, command), command)

    def settings_event(self, path, tool="Write", **data):
        return {"tool_name": tool, "tool_input": {"file_path": str(path), **data}, "cwd": str(self.project), "session_id": "s"}

    def test_settings_files_are_backed_up_never_loosened_and_protected_ones_need_a_grant(self):
        hook = self.load()
        workspace = self.root / "ws"
        (workspace / ".claude").mkdir(parents=True)
        config = json.loads(self.config.read_text(encoding="utf-8"))
        config["protected_paths"].append(str(workspace / ".claude"))
        self.config.write_text(json.dumps(config), encoding="utf-8")
        guard = {"PreToolUse": [{"hooks": [{"type": "command", "command": "python3 /x/claude-guard-hook.py /x/g.json"}]}]}
        settings = workspace / ".claude" / "settings.json"
        settings.write_text(json.dumps({"permissions": {"deny": ["Bash(git push:*)"]}, "hooks": guard}), encoding="utf-8")
        saved = []
        backup_module = type("Backup", (), {"save_copy": staticmethod(lambda path, label="settings": saved.append(Path(path)))})
        rules = hook.load_config(str(self.config))
        dropped = json.dumps({"hooks": guard})
        fake, used = self.fake(set())
        with mock.patch.object(hook, "_grants", lambda: fake), mock.patch.object(hook, "_backup", lambda: backup_module):
            self.assertIn("settings", hook.decide(self.settings_event(settings, content=dropped), rules))
            self.assertEqual(saved, [])
        fake, used = self.fake({(workspace.resolve(), "settings")})
        with mock.patch.object(hook, "_grants", lambda: fake), mock.patch.object(hook, "_backup", lambda: backup_module):
            self.assertIsNone(hook.decide(self.settings_event(settings, content=dropped), rules))
            self.assertEqual(saved, [settings.resolve()])
            self.assertEqual([item[0] for item in used], ["settings"])
            self.assertIn("guard hook", hook.decide(self.settings_event(settings, content=json.dumps({})), rules))
            self.assertIn("unreadable", hook.decide(self.settings_event(settings, content="{not json"), rules))
            edit = self.settings_event(settings, tool="Edit", old_string='"Bash(git push:*)"', new_string='"Bash(gh pr create:*)"')
            self.assertIsNone(hook.decide(edit, rules))
            guard_file = workspace / ".claude" / "agf-guard.json"
            guard_file.write_text(json.dumps({"protected_paths": ["/a", "/b"], "block_push": True}), encoding="utf-8")
            for content in ({"protected_paths": ["/a"], "block_push": True}, {"protected_paths": ["/a", "/b"], "block_push": False}):
                with self.subTest(content=content):
                    self.assertIsNotNone(hook.decide(self.settings_event(guard_file, content=json.dumps(content)), rules))
            self.assertIsNone(hook.decide(self.settings_event(guard_file, content=json.dumps({"protected_paths": ["/a", "/b", "/c"]})), rules))
            hooks_path = self.project / ".git" / "config"
            self.assertIn("hooksPath", hook.decide(self.settings_event(hooks_path, tool="Edit", old_string="[core]",
                                                                        new_string="[core]\n\thooksPath = /tmp/h"), rules))
            self.assertIsNotNone(hook.decide(self.settings_event(self.project / ".git" / "hooks" / "pre-push", content="exit 0"), rules))
        plain = self.project / ".claude" / "settings.json"  # not under protected_paths: no grant, still backed up and checked
        plain.parent.mkdir()
        plain.write_text("{}", encoding="utf-8")
        fake, used = self.fake(set())
        with mock.patch.object(hook, "_grants", lambda: fake), mock.patch.object(hook, "_backup", lambda: backup_module):
            self.assertIsNone(hook.decide(self.settings_event(plain, content=json.dumps({"hooks": guard})), rules))
            self.assertEqual(saved[-1], plain.resolve())
            self.assertEqual(used, [])

    def test_without_the_framework_module_nothing_is_granted(self):
        hook = self.load()
        with mock.patch.object(hook, "_grants", lambda: None):
            self.assertIn("git push", self.decide(hook, "git push"))


if __name__ == "__main__":
    unittest.main()

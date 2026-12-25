"""The guard sees the command that agf starts for the caller, and says when a command can use up the memory (2026-12-24)."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import unittest
from unittest import mock

from agf import cli, commands
from tests.test_guard_bypasses import Base, HOOK

spec = importlib.util.spec_from_file_location("guard_heavy", HOOK)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


class StartedByAgf(Base):
    def test_a_push_started_by_agf_is_a_push(self):
        self.refused(["python3 -B scripts/agf.py run -- git push origin main", "agf run --timeout 5 -- git push", "agf run git push",
                      "python3 -m agf limits run --need 1m -- git push", "python3 -X utf8 /x/agf.py limits run --need 1m --log a.log -- bash -c 'git push origin main'",
                      "agf limits run --need=1m git -C . push", "agf limits run --ne 1m git push", "agf run -- agf limits run --need 1m -- git push",
                      "nice agf run -- env A=1 git push", "agf.py run -- sudo ls"])

    def test_every_command_that_starts_what_it_is_given_is_looked_into(self):
        """A new one that the guard does not know would let a push through (2026-12-24: agf run did, since the beginning)."""
        def starters(parser, words):
            for action in parser._actions:
                if isinstance(action, argparse._SubParsersAction):
                    for name, child in action.choices.items():
                        yield from starters(child, [*words, name])
                elif action.nargs == argparse.REMAINDER:
                    yield words
        found = list(starters(cli.parser(), []))
        self.assertIn(["limits", "run"], found)
        own = {"safe-git", "safe-remote"}  # these take the words of git and judge a push themselves
        names = [name for words in found if words[0] not in own for name in (" ".join(words), commands.BY_OLD[tuple(words)][0])]
        self.assertIn("check run", names)
        self.assertIn("check bug", names)
        self.refused([f"{start} {name} {'--need 1m ' if 'limits' in name else ''}-- git push origin main" for name in dict.fromkeys(names)
                      for start in ("agf", "python3 -B /x/agf.py", "sh /x/scripts/agf.sh", "/x/scripts/agf.sh")])

    def test_the_shell_launchers_are_agf_too(self):
        """agf.sh and agf.ps1 came on 2026-12-25; until the same day a push went through them."""
        self.refused(["sh scripts/agf.sh run -- git push origin main", "bash -e /x/agf.sh limits run --need 1m -- git push", "./scripts/agf.sh --json check run -- git push",
                      "pwsh -File scripts/agf.ps1 check run -- git push", "powershell.exe -ExecutionPolicy Bypass -File agf.ps1 check run -- git push",
                      "sh scripts/agf.sh check run --cwd x --timeout 5 git push", "agf check run -- agf.sh limits run --need 1m -- git push"])
        self.passes(["sh scripts/agf.sh check run -- git status", "sh scripts/agf.sh check --root .", "agf check traces --target .", "sh other.sh agf run git push"])

    def test_a_text_to_run_is_not_agf_because_it_ends_like_it(self):
        """Review 2026-12-25: the text after -c counted as the path of agf, and nothing in it was checked."""
        self.refused(["bash -c 'git push origin feature/agf'", "sh -ec 'git push origin x/agf'", "bash -ce 'sudo cat /x/agf'", "bash -lc 'git push origin agf.sh'",
                      "bash -C scripts/agf.sh check run -- git push", "bash -e scripts/agf.sh check run -- git push"])
        self.passes(["bash -c 'ls /x/agf'", "bash -c 'git status /x/agf'"])

    def test_the_guard_knows_every_option_that_takes_a_value(self):
        """Review 2026-12-25: `--root .` was new for `agf check run`, and the guard took the dot for the command."""
        root = cli.parser()
        for name, kind in (("check run", "check"), ("check bug", "bug"), ("limits run", "limits")):
            leaf = commands.leaf(root, commands.BY_NEW[tuple(name.split())], "en")
            taking = {word for word, action in leaf._option_string_actions.items() if word.startswith("--") and action.nargs != 0}
            self.assertEqual(taking, set(guard.AGF_RUNNERS[kind]), name)
            for word in taking:
                self.refused([f"agf {name} {word} 1 -- git push", f"agf {name} {word}=1 git push"])
        self.refused(["agf run --ro . -- git push", "agf check run --targ . git push", "agf check run --root . -- sudo ls"])

    def test_what_a_proof_runs_later_is_judged_with_the_settings_of_this_hook(self):
        """Review 2026-12-26: --tests and the recorded commands were only checked by AGF, which does not know protected_paths."""
        there = (self.framework / "x").as_posix()
        self.refused([f"rm {there}", f"agf check bug --fixed 1 --cause c --how h --tests 'rm {there}'", f"agf check bug --tests='cp a {there}' --fixed 1",
                      f"python3 -B /x/agf.py check bug --fixed 1 --tes \"touch {there}\"", f"rtk agf check bug --fixed 1 --tests 'sh -c \"rm {there}\"'",
                      "agf check bug --fixed 1 --tests 'git push'"])
        self.passes(["agf check bug --fixed 1 --cause c --how h --tests 'make test'", "agf check bug --fixed 1 --no-tests 'git push'", "agf check bug --fixed 7"])
        (self.work / ".agf/bugs").mkdir(parents=True)
        (self.work / "sub").mkdir()
        record = {"argv": ["true"], "cwd": ".", "witness": {"argv": ["true"], "cwd": "."}}
        changes = ({"argv": ["rm", there]}, {"witness": {"argv": ["touch", there], "cwd": "."}}, {"argv": ["git", "push"]}, {"argv": ["rm", "x"], "cwd": str(self.framework)}, {})
        for number, change in enumerate(changes, 1):
            (self.work / f".agf/bugs/{number:03d}.json").write_text(json.dumps(record | change), encoding="utf-8")
        self.refused(["agf check bug --fixed 1", "agf check bug --fixed=2 --cause c", "cd sub && agf check bug --fix 3", "agf check bug --root sub --fixed 1",
                      "N=1; agf check bug --fixed $N", "agf check bug --fixed 4", "agf check bug --fixed \"$NOBODY_KNOWS\""])
        self.passes(["agf check bug --fixed 5 --cause c --how h", "N=5; agf check bug --fixed $N"])

    def test_a_backslash_at_the_end_of_a_line_joins_the_next(self):
        """Review 2026-12-26: `git`, a backslash and `push` on the next line was no push for the hook."""
        self.refused(["git \\\npush", "git \\\n  push origin main", "git pu\\\nsh", "git \\\n -C . \\\n push", "\"git\" \\\n push", "bash -c 'git \\\n push'",
                      "echo a # x \\\ngit push", "bash -c 'echo a # x \\\ngit push'", "echo $'a\\'b' && git \\\npush", "echo a\\\\\ngit push"])
        self.passes(["docker run --memory 2g \\\n --rm image", "git \\\n status", "echo 'git \\\n push'", "echo git \\\n push", "git commit -m 'a \\\n push'"])

    def test_everything_after_command_is_what_powershell_runs(self):
        """Review 2026-12-25: the words after -c were nobody's; before that day only `agf` among them was seen."""
        self.refused(["pwsh -c agf run -- git push", "powershell.exe -Command agf.ps1 run -- git push origin main",
                      "pwsh -c 'git push'", "pwsh -NoProfile -Command \"cd x; git push origin main\"", "powershell -NoProfile git push", "pwsh -c \"& git push\"",
                      "pwsh -c 'if ($x) { git push }'", "powershell.exe -EncodedCommand ZwBpAHQA", "pwsh -enc ZwBpAHQA", "cmd.exe /c git push", "cmd /c \"dir & git push\"",
                      "pwsh -c \"bash -c 'git push'\""])
        self.passes(["pwsh -c 'git status'", "powershell.exe -Command \"Get-Process | Where-Object { $_.Name -like 'x*' }\"", "powershell.exe -NoProfile -Command \"Write-Host 'git push'\"",
                     "pwsh -File build.ps1 -Name x", "powershell.exe -ExecutionPolicy Bypass -File x.ps1", "cmd.exe /c dir", "powershell.exe -Command \"\\$o=Get-CimInstance Win32_OperatingSystem; \\$o.LastBootUpTime\"", "cmd.exe /c \"echo it's fine\"",
                     "powershell.exe -Command \"[Environment]::OSVersion.Version; (Get-Item C:\\Users).FullName\"", "pwsh -c \"git log --format='%h; %s'\""])

    def test_the_place_of_the_records_is_not_moved_for_any_spelling_of_a_safe_command(self):
        """Review 2026-12-25: a narrower search let these through. Words such as 'safe push' in another command are refused with them."""
        self.refused(["HOME=/tmp/x agf \\\nsafe delete a", "XDG_STATE_HOME=/tmp/x agf --root '/a;b' safe delete a", "HOME=/tmp/x python3 scripts/agf.py --root 'R&D' safe push",
                      "export HOME=/tmp/x; A=agf; $A safe delete a", "HOME=/tmp/x ./wrapper.sh safe delete a", "HOME=/tmp/x bash -c 'agf safe delete a'"])
        self.passes(["HOME=/tmp python3 -m unittest -k push", "python3 -m unittest -k 'safe push'"])
        self.refused(["HOME=/tmp python3 -B /x/agf.py safe push --repo . -- git status", "HOME=/tmp \"$AGF\" safe git --repo . -- status",
                      "XDG_STATE_HOME=/tmp/x agf safe-delete --repo . a"])

    def test_other_agf_commands_and_harmless_ones_pass(self):
        self.passes(["agf run -- git status", "python3 scripts/agf.py limits run --need 2g -- cmake --build build", "agf limits", "agf limits run --help",
                     "python3 scripts/agf.py audit", "agf limits give-back", "grep -n run agf/limits.py", "python3 other.py agf run git push", "agf run"])


class Reminder(Base):
    def context(self, command, **options):
        result = self.event("Bash", {"command": command}, **options)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"] if result.stdout else ""

    def test_a_container_without_a_limit_is_named_but_goes_on(self):
        self.assertIn("no memory limit", self.context("cd x && docker run --rm image make"))
        self.assertIn("image build", self.context("docker build -q -t a ."))
        for command in ("docker run --memory 2g --rm image", "docker ps", "docker logs run", "agf limits run --need 3g -- docker build .",
                        "python3 -B scripts/agf.py limits run --need 3g -- docker run -m 3g image"):
            self.assertEqual(self.context(command), "", command)
        self.assertEqual(self.context("docker build .", host="codex"), "")

    def test_a_refusal_has_no_reminder(self):
        result = self.event("Bash", {"command": "docker build . && git push"})
        self.assertEqual((result.returncode, result.stdout), (2, ""))

    def test_more_compile_jobs_than_the_memory_takes(self):
        def said(line, room_mb=7000):
            words = line.split()
            with mock.patch.object(guard.os, "cpu_count", return_value=16), mock.patch.object(guard.Path, "read_text", return_value=f"MemTotal: 9 kB\nMemAvailable:    {room_mb * 1024} kB\n"):
                return guard.heavy(words[0], words) or ""
        for line, jobs in (("make -j6", 6), ("make -j 8 all", 8), ("make -j", 16), ("make -j $(nproc)", 16), ("ninja -C build", 16), ("cmake --build build --parallel 12", 12),
                           ("cmake --build build --parallel=12", 12), ("cargo build --release", 16), ("make --jobs=5", 5)):
            self.assertTrue(re.match(rf"{jobs} compile jobs can need {jobs * 1500} MB", said(line)), (line, said(line)))
        for line in ("make", "make -j2", "make -j4 all", "ninja -j2", "cmake -S . -B build", "cargo fmt", "makepkg -j9", "cmake --build build"):
            self.assertEqual(said(line), "", line)
        self.assertEqual(said("ninja", room_mb=40000), "")
        with mock.patch.object(guard.Path, "read_text", side_effect=OSError):  # Windows, macOS
            self.assertIsNone(guard.heavy("ninja", ["ninja"]))


if __name__ == "__main__":
    unittest.main()

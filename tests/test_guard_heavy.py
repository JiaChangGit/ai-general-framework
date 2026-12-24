"""The guard sees the command that agf starts for the caller, and says when a command can use up the memory (2026-12-24)."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import unittest
from unittest import mock

from agf import cli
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
        self.refused([f"agf {' '.join(words)} {'--need 1m ' if words[0] == 'limits' else ''}-- git push origin main" for words in found if words[0] not in own])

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

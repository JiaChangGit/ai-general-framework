"""A Windows computer: the PowerShell tool of Claude Code goes through the guard, and one line installs without a Python."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from tests.test_guard_bypasses import Base

ROOT = Path(__file__).resolve().parents[1]


class PowerShellTool(Base):
    """Claude Code on Windows runs commands with a tool called PowerShell. Until 2026-12-26 the guard looked at Bash only."""

    def judged(self, commands, code):
        for command in commands:
            with self.subTest(command=command):
                result = self.event("PowerShell", {"command": command})
                self.assertEqual(result.returncode, code, result.stderr or "it was let through")

    def test_what_is_refused_in_bash_is_refused_here(self):
        self.judged(["git push", "git push origin main", "cd x; git push", "& git push", "git.exe push", "& \"C:\\Program Files\\Git\\cmd\\git.exe\" push",
                     "$r = git push 2>&1", "$null = git push", "if ($LASTEXITCODE -eq 0) { git push }", "git `\n push", "gh pr create --fill", "sudo ls",
                     "cmd /c \"git push\"", "bash -c 'git push'", "$env:HUSKY = '0'; git commit -m x", "git commit --no-verify -m x"], 2)

    def test_text_is_not_a_command_and_does_not_hide_one(self):
        """An apostrophe in a comment or a message once swallowed the next line, or made a sentence look like a command (review 2026-12-26)."""
        claude = f"{self.home}/.claude/settings.json"
        self.judged(["# don't run yet\ngit push origin main\n# that's it", "Write-Host \"it's fine\"\ngit push", "<# it's a note #> git push", "Write-Host 'it''s'; git push",
                     "Set-Content a.txt @'\nit's\n'@\ngit push", "Write-Host \"say `\"hi`\"\"; git push", "iex 'git push'", "Start-Process git -ArgumentList 'push', 'origin' -Wait",
                     "Start-Process powershell -Verb RunAs -ArgumentList '-Command', 'whoami'", "gsudo whoami", f"'x' > \"{claude}\""], 2)
        self.judged(["git commit -m @'\nfix: don't retry\n\ngit push is left to you\n'@", "Set-Content README.md @'\n## Publish\nIt's simple:\ngit push\n'@",
                     "Set-Content README.md @\"\nIt's simple: git push\n\"@", "git status # then git push", "git commit -m \"it's `\"done`\"; git push later\"",
                     f"git commit -m \"doc: settings live in ~ > {claude}\"", f"Write-Host \"wrote settings => {claude}\"", "Start-Process notepad a.txt",
                     "Write-Output \"a`nb\" > notes.txt"], 0)

    def test_ordinary_work_goes_on(self):
        self.judged(["git status", "Get-ChildItem -Recurse | Select-Object -First 5", "Write-Host 'git push'", "git commit -m 'push it'", "$x = Get-Content a.txt; $x.Count",
                     "Remove-Item build -Recurse -Force", "Set-Content -Path a.txt -Value 'hello' -Encoding utf8", "git log --format='%h; %s'", "python -m pytest 2>&1",
                     "Get-Process | Where-Object { $_.CPU -gt 10 } | Sort-Object CPU -Descending", "npm test > out.txt", "Copy-Item a.txt b.txt", "1..3 | ForEach-Object { $_ * 2 }"], 0)

    def test_a_cmdlet_that_changes_a_protected_place_is_refused(self):
        inside, settings = str(self.framework / "a.txt"), str(self.home / ".claude" / "settings.json")
        self.judged([f"Set-Content -Path '{inside}' -Value x", f"Set-Content '{inside}' x", f"'x' | Out-File '{inside}'", f"'x' > '{inside}'", f"'x' >> \"{inside}\"",
                     f"Remove-Item '{inside}' -Force", f"rm -Recurse -Force '{self.framework}'", f"Copy-Item a.txt '{inside}'", f"Copy-Item -Destination '{inside}' -Path a.txt",
                     f"Move-Item '{inside}' b.txt", f"New-Item -ItemType File -Path '{inside}'", f"$x | Set-Content -LiteralPath:'{inside}'",
                     f"Set-Content '{settings}' '{{}}'", "Set-Content $HOME/.claude/settings.json '{}'", "'{}' > $HOME/.claude/settings.json"], 2)
        self.judged([f"Get-Content '{inside}'", f"Copy-Item '{inside}' b.txt", f"Set-Content b.txt '{inside}'"], 0)

    def test_a_folder_a_variable_or_a_pipeline_does_not_hide_the_place(self):
        """How an AI really writes it (review 2026-12-26)."""
        inside, claude = self.framework, self.home / ".claude"
        self.judged([f"Set-Location '{inside}'; Remove-Item -Recurse -Force ./x", f"cd {inside}\nSet-Content a.txt x", f"Push-Location {inside}; 'x' > a.txt",
                     "$p = \"$HOME/.claude/settings.json\"; Set-Content $p '{}'", "$p = Join-Path $HOME '.claude/settings.json'\n'{}' | Set-Content -Path $p",
                     "[string]$d = \"$HOME/.claude\"; '{}' | Out-File \"$d/settings.json\"", "Set-Content (Join-Path (Join-Path $HOME '.claude') 'settings.json') '{}'",
                     f"New-Item -Path {claude} -Name settings.json -ItemType File -Force -Value '{{}}'", f"Get-ChildItem {inside} -Recurse | Remove-Item -Force",
                     f"Get-ChildItem {inside} -Recurse |\n  Where-Object {{ $_.Name -like '*.log' }} |\n  Remove-Item", f"gci {inside} | ForEach-Object {{ Remove-Item $_.FullName }}",
                     f"$old = Get-ChildItem {inside}; $old | Remove-Item", f"foreach ($f in Get-ChildItem {inside}) {{\n  Remove-Item $f.FullName\n}}",
                     f"gci {inside} | Move-Item -Destination /tmp/x"], 2)
        self.judged([f"Set-Location '{inside}'; Get-ChildItem; Set-Location /tmp; Remove-Item x", f"Get-ChildItem {inside}; Remove-Item a.txt", f"Get-ChildItem {inside} | Copy-Item -Destination /tmp/x",
                     f"$n = (Get-ChildItem {inside}).Count\nRemove-Item out.txt", "$p = Join-Path $env:TEMP 'x.txt'; Set-Content $p 'a'; Remove-Item $p",
                     "Get-ChildItem build | Remove-Item -Recurse -Force", "New-Item -ItemType Directory -Path src -Name lib"], 0)

    def test_deleting_in_a_target_project_is_left_to_the_user(self):
        self.config.write_text(json.dumps({"delete_protected_paths": [str(self.work)]}), encoding="utf-8")
        self.judged(["Remove-Item a.txt", "del a.txt, b.txt", "Move-Item a.txt /tmp/x", "Clear-Content a.txt", "Get-ChildItem *.log | Remove-Item; ri x"], 2)
        self.judged(["Set-Content a.txt x", "Remove-Item /tmp/x"], 0)


class InstallerTests(unittest.TestCase):
    def test_both_installers_fetch_the_same_release(self):
        sh, ps = (ROOT / "install.sh").read_text(encoding="utf-8"), (ROOT / "install.ps1").read_text(encoding="utf-8-sig")
        self.assertEqual(re.search(r"^uv_version=(\S+)", sh, re.M)[1], re.search(r"^\$version = '(\S+)'", ps, re.M)[1])
        self.assertRegex(ps, r"\$sum = '[0-9a-f]{64}'")
        for option in ("--no-config", "--no-bin", "--no-registry"):  # nothing outside .tools changes
            self.assertIn(option, ps)

    def test_windows_powershell_reads_the_chinese(self):
        """Version 5.1 takes a file without this mark for the code page of the computer."""
        self.assertTrue((ROOT / "install.ps1").read_bytes().startswith(b"\xef\xbb\xbf"))
        self.assertTrue((ROOT / "scripts/agf.ps1").read_text(encoding="utf-8").isascii())

    @unittest.skipIf(os.name == "nt", "sh")
    def test_a_folder_that_is_not_there_is_said_before_anything_is_fetched(self):
        done = subprocess.run(["sh", str(ROOT / "install.sh"), "/no/such/folder"], capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stdout), (2, ""))
        self.assertIn("找不到資料夾：/no/such/folder", done.stderr)

    @unittest.skipIf(os.name == "nt", "sh")
    def test_without_the_network_it_says_what_to_do(self):
        with tempfile.TemporaryDirectory() as folder:
            copy, tools = Path(folder) / "agf", Path(folder) / "bin"
            (copy / "scripts").mkdir(parents=True)
            tools.mkdir()
            shutil.copy(ROOT / "install.sh", copy)
            shutil.copy(ROOT / "scripts/agf.sh", copy / "scripts")
            for name in ("sh", "dirname", "uname", "mkdir", "rm"):
                (tools / name).symlink_to(shutil.which(name))
            (tools / "curl").write_text("#!/bin/sh\nexit 7\n", encoding="utf-8")
            (tools / "curl").chmod(0o755)
            done = subprocess.run([shutil.which("sh"), str(copy / "install.sh"), folder], capture_output=True, text=True, timeout=30, env={"PATH": str(tools), "HOME": folder})
        self.assertEqual(done.returncode, 3)
        self.assertIn("連不上 github.com", done.stderr)
        self.assertIn("專案還沒有改", done.stderr)

    @unittest.skipUnless(os.name == "nt", "Windows PowerShell")
    def test_the_shortcut_to_the_store_is_no_python(self):
        """On a new Windows `python` is there and runs nothing."""
        with tempfile.TemporaryDirectory() as folder:
            for name in ("python.cmd", "python3.cmd"):
                (Path(folder) / name).write_text("@echo off\r\nexit /b 9009\r\n", encoding="ascii")
            system = Path(os.environ["SystemRoot"]) / "System32"
            environment = {**os.environ, "PATH": f"{folder};{system};{system / 'WindowsPowerShell/v1.0'}"}
            copy = Path(folder) / "agf/scripts"
            copy.mkdir(parents=True)
            shutil.copy(ROOT / "scripts/agf.ps1", copy)  # away from a .tools folder that this checkout may have
            done = subprocess.run([str(system / "WindowsPowerShell/v1.0/powershell.exe"), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(copy / "agf.ps1"), "--find-python"],
                                  capture_output=True, timeout=60, env=environment)
        self.assertEqual(done.returncode, 3)


if __name__ == "__main__":
    unittest.main()

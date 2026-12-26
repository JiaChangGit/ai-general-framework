"""The Claude Code plugin marketplace in this repository (2026-12-15): agf-skills from the repository root, agf-guard on its own."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PluginTests(unittest.TestCase):
    def setUp(self):
        self.market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))

    def test_every_plugin_has_a_source_inside_the_repository(self):
        names = {item["name"]: item for item in self.market["plugins"]}
        self.assertEqual(set(names), {"agf-skills", "agf-guard"})
        for item in self.market["plugins"]:
            source = (ROOT / item["source"]).resolve()
            self.assertTrue(source == ROOT or ROOT in source.parents, item["name"])
            self.assertTrue(source.is_dir(), item["name"])
        self.assertTrue(list((ROOT / "skills").glob("*/SKILL.md")), "agf-skills loads skills/ from the repository root")

    def test_the_guard_plugin_carries_the_same_guard_as_the_templates(self):
        # A plugin can only use files inside its own folder, so it carries a copy; the copy must not drift.
        copy = ROOT / "plugins/agf-guard/scripts/claude-guard-hook.py"
        self.assertEqual(copy.read_bytes(), (ROOT / "templates/claude-guard-hook.py").read_bytes())
        hooks = json.loads((ROOT / "plugins/agf-guard/hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
        command = hooks[0]["hooks"][0]["command"]
        self.assertEqual(command, 'sh "${CLAUDE_PLUGIN_ROOT}/scripts/guard.sh"')
        settings = json.loads((ROOT / "templates/claude-guard-settings.example.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
        for entry in (hooks[0], settings[0]):
            self.assertIn("mcp__.*", entry["matcher"])
            self.assertIn("PowerShell", entry["matcher"].split("|"))  # the first shell of Claude Code on Windows
            self.assertEqual(entry["hooks"][0]["onFailure"], "block")  # else a guard that cannot start lets everything through

    @unittest.skipIf(os.name == "nt", "sh")
    def test_the_plugin_refuses_when_it_finds_no_python(self):
        """Until 2026-12-26 it named `python3`: on a computer without it the guard never ran, and nobody was told."""
        run = ROOT / "plugins/agf-guard/scripts/guard.sh"
        with tempfile.TemporaryDirectory() as folder:
            tools = Path(folder) / "bin"
            tools.mkdir()
            for name in ("sh", "dirname"):
                (tools / name).symlink_to(shutil.which(name))
            environment = {"HOME": folder, "PATH": str(tools), "XDG_STATE_HOME": folder}
            event = {"tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": folder}

            def start():
                return subprocess.run([shutil.which("sh"), str(run)], input=json.dumps(event), capture_output=True, text=True, timeout=30, env=environment)
            none = start()
            self.assertEqual(none.returncode, 2)
            self.assertIn("needs Python 3.11", none.stderr)
            prepared = Path(folder) / "ai-general-framework/.tools"  # what install.sh leaves on a computer without Python
            prepared.mkdir(parents=True)
            (prepared / "python3").symlink_to(sys.executable)
            found = start()
            self.assertEqual(found.returncode, 2)
            self.assertIn("agf guard refused this call: it", found.stderr)
            self.assertNotIn("needs Python", found.stderr)
            event["tool_input"]["command"] = "git status"
            self.assertEqual(start().returncode, 0)
            (prepared / "python3").unlink()  # and what install.ps1 leaves on Windows
            (prepared / "python/cpython-3.13-windows").mkdir(parents=True)
            (prepared / "python/cpython-3.13-windows/python.exe").symlink_to(sys.executable)
            self.assertEqual(start().returncode, 0)

    def test_the_skills_plugin_starts_no_hook(self):
        self.assertFalse((ROOT / "hooks").exists(), "a hooks/ folder at the root would make agf-skills run hooks too")


if __name__ == "__main__":
    unittest.main()

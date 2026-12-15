"""The Claude Code plugin marketplace in this repository (2026-12-15): agf-skills from the repository root, agf-guard on its own."""
import json
from pathlib import Path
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
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/scripts/claude-guard-hook.py", command)
        self.assertIn("mcp__.*", hooks[0]["matcher"])

    def test_the_skills_plugin_starts_no_hook(self):
        self.assertFalse((ROOT / "hooks").exists(), "a hooks/ folder at the root would make agf-skills run hooks too")


if __name__ == "__main__":
    unittest.main()

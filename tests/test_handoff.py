"""HANDOFF.md holds commands that check the state, never one-time commands that change it (S22).

Merge and deletion commands went stale there three times, and the last copy could have been pasted
again. Such commands are given to the user in the reply of the round that needs them.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
CHANGES = re.compile(r"\brm\b|\bpush\b|\bpull\b|--apply\b|\bprune\b|\bgc\b|\breflog expire\b|\bimage rm\b")


class HandoffTests(unittest.TestCase):
    def test_command_blocks_only_check_the_state(self):
        text = (ROOT / "HANDOFF.md").read_text(encoding="utf-8")
        blocks = re.findall(r"```bash\n(.*?)```", text, re.S)
        self.assertTrue(blocks, "the hand-off must keep commands that check the state")
        changing = [line for block in blocks for line in block.splitlines() if CHANGES.search(line)]
        self.assertEqual(changing, [])

    def test_every_host_entry_leads_to_the_takeover_rules(self):
        # Phase 6 (2026-12-05): Claude Code, Codex CLI and Gemini CLI may take over; all read the same rules.
        self.assertIn("## Taking over and handing off", (ROOT / "AGENTS.md").read_text(encoding="utf-8"))
        for entry in ("CLAUDE.md", "GEMINI.md"):
            self.assertIn("@AGENTS.md", (ROOT / entry).read_text(encoding="utf-8"), entry)


if __name__ == "__main__":
    unittest.main()

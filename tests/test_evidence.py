from pathlib import Path
import tempfile
import unittest
from unittest import mock

from agf import evidence, health
from agf.common import AgfError


class EvidenceTests(unittest.TestCase):
    def test_old_checkpoints_move_to_an_archive_and_nothing_is_lost(self):
        note = "## 檢查點 2026-12-{:02} 10:00 +0800\n\n- 已完成：step {}\n\n"
        for ending in ("\n", "\r\n"):
            with self.subTest(ending=repr(ending)), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "HANDOFF.md"
                head = "# Hand-off\n\n```text\n## 檢查點 2026-01-01 10:00 +0800\n```\n\n"
                middle = "## Traps\n\nkept\n\n"
                text = head + "".join(note.format(day, day) for day in range(1, 8)) + middle + "".join(note.format(day, day) for day in range(8, 13)) + "## 檢查點 by hand\n\nkept too\n"
                path.write_text(text.replace("\n", ending), encoding="utf-8", newline="")
                before = path.read_bytes()
                preview = evidence.tidy(path, keep=4)
                self.assertEqual((preview["status"], preview["notes"], preview["moved"], path.read_bytes()), ("PREVIEW", 12, 8, before))
                self.assertEqual(evidence.tidy(path, keep=4, apply=True)["status"], "MOVED")
                left, archive = path.read_bytes().decode(), (Path(folder) / "HANDOFF-archive.md").read_bytes().decode()
                self.assertEqual(left, (head + middle + "".join(note.format(day, day) for day in range(9, 13)) + "## 檢查點 by hand\n\nkept too\n").replace("\n", ending))
                self.assertTrue(archive.endswith("".join(note.format(day, day) for day in range(1, 9)).replace("\n", ending)))
                self.assertEqual(evidence.tidy(path, keep=4, apply=True)["status"], "NOTHING_TO_MOVE")
                evidence.tidy(path, keep=1, apply=True)
                self.assertIn("step 11", (Path(folder) / "HANDOFF-archive.md").read_text(encoding="utf-8"), "the archive grows")
                self.assertEqual(sorted(item.name for item in Path(folder).iterdir()), ["HANDOFF-archive.md", "HANDOFF.md"])

    def test_tidying_again_after_an_interruption_doubles_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "HANDOFF.md"
            path.write_text("# Hand-off\n\n" + "".join(f"## 檢查點 2026-12-0{day} 10:00 +0800\n\n- 已完成：step {day}\n\n" for day in range(1, 8)), encoding="utf-8")
            before = path.read_bytes()
            with mock.patch.object(evidence.os, "replace", side_effect=OSError("disk full")), self.assertRaisesRegex(AgfError, "disk full"):
                evidence.tidy(path, keep=2, apply=True)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(evidence.tidy(path, keep=2, apply=True)["moved"], 5)
            archive = (Path(folder) / "HANDOFF-archive.md").read_text(encoding="utf-8")
            self.assertEqual([archive.count(f"step {day}") for day in range(1, 8)], [1, 1, 1, 1, 1, 0, 0])
            self.assertEqual(len(list(Path(folder).iterdir())), 2, "no temporary file stays")

    def test_a_long_hand_off_is_pointed_out(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "HANDOFF.md"
            note = "## 檢查點 2026-12-01 10:00 +0800\n\n- 已完成：x\n\n"
            path.write_text("# Hand-off\n\n" + note * evidence.MANY, encoding="utf-8")
            self.assertNotIn("long-handoff", [item["rule"] for item in health.check_memory(Path(folder))])
            path.write_text("# Hand-off\n\n" + note * (evidence.MANY + 1), encoding="utf-8")
            self.assertIn("long-handoff", [item["rule"] for item in health.check_memory(Path(folder))])
            evidence.tidy(path, apply=True)
            self.assertNotIn("long-handoff", [item["rule"] for item in health.check_memory(Path(folder))])
        with self.assertRaises(AgfError):
            evidence.tidy(path, keep=0)


if __name__ == "__main__":
    unittest.main()

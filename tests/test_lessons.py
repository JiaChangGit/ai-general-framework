"""Lesson records that let the framework grow with each project (Phase 6, plan section E)."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from agf import lessons
from agf.common import AgfError

GOOD = {
    "topics": ["debug", "tooling"],
    "context": {"project": "shm-ipc", "phase": "Phase 5", "task": "C++ TSan test", "models": ["claude-opus-5-5"],
                "tools": ["claude-code 2.1.325"], "environment": "WSL2", "reproduce": ["make tsan && ./build/tsan_ring_test"]},
    "evidence": {"observed": "TSan passed although two mappings of one memfd raced.",
                 "cause": "TSan tracks virtual addresses; two mappings look like two objects.",
                 "evidence": [{"where": "tests/tsan_ring_test.c:47", "excerpt": "mmap(... fd ...) twice"}],
                 "confidence": "high", "unverified": "Not tried with a single mapping on ARM64."},
    "suggestion": {"target": "skills/debug-root-cause", "form": "rule", "change": "Say what a clean sanitizer run covers.",
                   "expected_effect": "Sessions stop treating a clean TSan run as proof.", "verify": "evals/impact/lessons-tasks.json debug-tsan-two-maps"},
}


class LessonTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.project = self.base / "proj"
        self.project.mkdir()
        self.store = self.base / "store"
        patcher = mock.patch.object(lessons, "STORE", self.store)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, data, name="in.json"):
        path = self.base / name
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def test_a_complete_record_is_stored_in_the_project(self):
        result = lessons.add(self.write(GOOD), root=self.project)
        self.assertEqual(result["status"], "RECORDED")
        saved = json.loads((self.project / ".agf/lessons" / f"{result['id']}.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["status"], saved["recurrence"], saved["schema"]), ("open", 1, 1))

    def test_each_required_part_must_be_filled(self):
        for part, key in (("context", "reproduce"), ("evidence", "cause"), ("suggestion", "verify"), ("suggestion", "target")):
            broken = json.loads(json.dumps(GOOD))
            broken[part][key] = [] if key == "reproduce" else ""
            with self.subTest(missing=f"{part}.{key}"), self.assertRaises(AgfError):
                lessons.add(self.write(broken), root=self.project)

    def test_private_content_is_refused_everywhere(self):
        for text in ("see /home/someone/src/x", "mail fixture@example.invalid", "token ghp_abcdefghijklmnop1234",
                     "User: please fix it\nAssistant: sure", "API_KEY=abc123secretvalue"):
            data = json.loads(json.dumps(GOOD))
            data["evidence"]["observed"] = text
            with self.subTest(text=text), self.assertRaises(AgfError):
                lessons.add(self.write(data), root=self.project)

    def test_long_excerpts_are_refused(self):
        data = json.loads(json.dumps(GOOD))
        data["evidence"]["evidence"][0]["excerpt"] = "\n".join(f"line {n}" for n in range(21))
        with self.assertRaises(AgfError):
            lessons.add(self.write(data), root=self.project)

    def test_the_same_lesson_coming_back_raises_recurrence_instead_of_a_duplicate(self):
        first = lessons.add(self.write(GOOD), root=self.project)
        second = lessons.add(self.write(GOOD), root=self.project)
        self.assertEqual(second["status"], "SIMILAR_EXISTS")
        self.assertEqual(second["similar"], [first["id"]])
        again = lessons.add(self.write(GOOD), root=self.project, same_as=first["id"])
        self.assertEqual((again["status"], again["recurrence"]), ("RECURRED", 2))
        other = json.loads(json.dumps(GOOD))
        other["evidence"]["observed"] = "Valgrind reported no leak while the arena allocator hid every block from it."
        self.assertEqual(lessons.add(self.write(other), root=self.project)["status"], "RECORDED", "same target, different lesson")
        self.assertEqual(lessons.add(self.write(GOOD), root=self.project, distinct=True)["status"], "RECORDED")

    def test_collect_builds_a_local_index_by_topic_and_status(self):
        recorded = lessons.add(self.write(GOOD), root=self.project)
        self.assertEqual(lessons.collect([self.project])["status"], "PREVIEW")
        result = lessons.collect([self.project], apply=True)
        self.assertEqual(result["collected"], 1)
        index = (self.store / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("## debug", index)
        self.assertIn(recorded["id"], index)
        lessons.set_status(recorded["id"], "adopted", "Rule added to debug-root-cause step 3.")
        self.assertIn("adopted", (self.store / "INDEX.md").read_text(encoding="utf-8"))

    def test_collecting_again_keeps_the_decision_and_stays_in_the_store(self):
        recorded = lessons.add(self.write(GOOD), root=self.project)
        lessons.collect([self.project], apply=True)
        lessons.set_status(recorded["id"], "adopted", "Rule added.")
        lessons.collect([self.project], apply=True)
        self.assertIn("adopted", (self.store / "INDEX.md").read_text(encoding="utf-8"))
        sneaky = json.loads(json.dumps(GOOD))
        sneaky["context"]["project"] = ".."
        sneaky["suggestion"]["target"] = "elsewhere"
        lessons.add(self.write(sneaky), root=self.project)
        lessons.collect([self.project], apply=True)
        self.assertFalse(any(self.store.parent.glob("L-*.json")), "a project named .. never writes outside the store")

    def test_the_list_shows_what_has_no_decision_yet(self):
        first = lessons.add(self.write(GOOD), root=self.project)["id"]
        lessons.collect([self.project], apply=True)
        other = json.loads(json.dumps(GOOD))
        other["suggestion"]["target"] = "elsewhere"
        second = lessons.add(self.write(other), root=self.project)["id"]
        lessons.add(self.write(other), root=self.project, same_as=second)
        rows = lessons.listing([self.project])["lessons"]
        self.assertEqual([(row["id"], row["collected"], row["seen"]) for row in rows], [(second, False, 2), (first, True, 1)], "what came back is first")
        lessons.set_status(first, "adopted", "Rule added.")
        result = lessons.listing([self.project])
        self.assertEqual([row["id"] for row in result["lessons"]], [second], "the project's own copy still says open")
        self.assertIn("collect", result["next_steps"][0])
        self.assertEqual([(row["id"], row["reason"]) for row in lessons.listing([], "adopted")["lessons"]], [(first, "Rule added.")])
        self.assertEqual(lessons.listing([self.project], "all")["shown"], 2)
        (self.store / "broken").mkdir()
        for name, text in (("L-1", "[]"), ("L-2", "{"), ("L-3", '{"id": "L-3", "suggestion": "damaged", "evidence": {}, "context": {}}'), ("L-4", '{"id": "L-4", "suggestion": {}, "evidence": {}, "context": {}}')):
            (self.store / "broken" / f"{name}.json").write_text(text, encoding="utf-8")
        (self.project / ".agf/lessons/L-5.json").write_text('{"id": "L-5", "suggestion": "damaged"}', encoding="utf-8")
        result = lessons.listing([self.project])
        self.assertEqual((result["shown"], [Path(path).stem for path in result["damaged"]]), (1, ["L-1", "L-2", "L-3", "L-4", "L-5"]))
        collected = lessons.collect([self.project], apply=True)
        self.assertEqual((collected["status"], [Path(path).stem for path in collected["damaged"]]), ("COLLECTED", ["L-5"]), "the other commands go on too")
        for action in (lambda: lessons.set_status("L-2", "adopted", "x"), lambda: lessons.publish("L-3")):
            with self.assertRaisesRegex(AgfError, "damaged"):
                action()
        lessons.set_status(second, "rejected", "Not needed.")
        self.assertEqual(lessons.add(self.write(other), root=self.project)["status"], "SIMILAR_EXISTS")

    def test_publish_gives_a_summary_without_local_details(self):
        recorded = lessons.add(self.write(GOOD), root=self.project)
        lessons.collect([self.project], apply=True)
        summary = lessons.publish(recorded["id"])["markdown"]
        self.assertIn("Say what a clean sanitizer run covers", summary)
        self.assertNotIn("make tsan", summary, "reproduction commands stay local")
        self.assertNotIn("tests/tsan_ring_test.c:47", summary, "evidence locations stay local")


if __name__ == "__main__":
    unittest.main()

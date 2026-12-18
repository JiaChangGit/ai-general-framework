"""Write tasks-forced.json: the debug and test-first tasks with one sentence that has the subject load an installed skill.

The pilot (studies/records/skills-pilot-2026-12-15.md) found that neither side's skill was invoked on natural requests, so
it measured nothing about their content. The same sentence goes to every group; the control group has no skill to load."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOAD = "這個目錄如果有可用的 skill，先載入跟這件工作最相關的那一個，照它做。"

data = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))
data["tasks"] = [{**task, "id": task["id"] + "-load", "parts": [{**task["parts"][0], "prompt": LOAD + task["parts"][0]["prompt"]}]}
                 for task in data["tasks"] if task["kind"] in ("debug", "test-first")]
data["notes"] += " tasks-forced.json: the same tasks with a first sentence that has the subject load an installed skill (2026-12-18)."
(HERE / "tasks-forced.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(len(data["tasks"]), "tasks")

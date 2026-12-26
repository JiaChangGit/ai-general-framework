"""真的跑一次，把每一步存成 steps.json。--check 重跑一次，和存著的比對；程式改過卻忘了重錄就會不一樣。"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
RUNS = {"直接改原來的檔": "direct", "先寫另一個檔再換": "copy"}


def record(way: str) -> list[dict]:
    with tempfile.TemporaryDirectory() as folder:
        shop = Path(folder, "hours.txt")
        shop.write_text("09:00")
        steps = [{"line": "", "did": "還沒開始改", "files": {"hours.txt": "09:00", "hours.new": None}}]
        done = subprocess.run([sys.executable, HERE / "save.py", way, "2"], cwd=folder, capture_output=True, text=True, encoding="utf-8")
        if done.returncode != 9:
            raise SystemExit(f"應該在一半突然結束，結果不是：{done.returncode} {done.stderr}")
        steps += [json.loads(line) for line in done.stdout.splitlines()]
        read = shop.read_text()  # 出事以後，另一個程式讀到什麼
        draft = Path(folder, "hours.new")
        steps.append({"line": "", "did": f"電腦沒電了，客人看到 {read}", "why": "螢幕照著正式的檔顯示，裡面是什麼就顯示什麼。",
                      "files": {"hours.txt": read, "hours.new": draft.read_text() if draft.exists() else None}, "end": "good" if read in ("09:00", "10:30") else "bad"})
        return steps


text = json.dumps([{"name": name, "steps": record(way)} for name, way in RUNS.items()], ensure_ascii=False, indent=1) + "\n"
saved = HERE / "steps.json"
if "--check" in sys.argv:
    same = saved.read_text(encoding="utf-8") == text
    print("網頁上的和真的跑出來的一樣" if same else "不一樣，執行 python record.py 重錄")
    raise SystemExit(not same)
saved.write_text(text, encoding="utf-8")
print("、".join(f"{run['name']} {len(run['steps'])} 步" for run in json.loads(text)))

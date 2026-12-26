"""要給人看的那個程式：把營業時間從 09:00 改成 10:30。每做一步就說一次現在檔案裡是什麼。
python save.py direct 2：直接改原來的檔，寫完 2 個字就突然結束，像被拔掉電源。copy 是先寫另一個檔。"""
import json
import os
from pathlib import Path
import sys

way, stop = sys.argv[1], int(sys.argv[2])
hours, draft, text = Path("hours.txt"), Path("hours.new"), "10:30"


def tell(line: str, did: str) -> None:  # 讀真的檔案，不是說程式以為的樣子
    files = {path.name: path.read_text() if path.exists() else None for path in (hours, draft)}
    print(json.dumps({"line": line, "did": did, "files": files}, ensure_ascii=False), flush=True)


target = hours if way == "direct" else draft
with target.open("r+b" if way == "direct" else "wb", buffering=0) as file:
    for count, letter in enumerate(text, 1):
        file.write(letter.encode())
        tell("file.write(letter)", f"寫進第 {count} 個字「{letter}」")
        if count == stop:
            os._exit(9)
if way == "copy":
    os.replace(draft, hours)  # 換名字只有「還沒換」和「換好了」兩種結果
    tell("os.replace(draft, hours)", "寫完了，把新檔換成正式的檔")

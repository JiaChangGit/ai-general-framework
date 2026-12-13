"""S24: ask a headless Claude Code session about a long specification and check every citation against the PDF.

    python3 -B bench.py run --src DIR --base EMPTY_DIR --out DIR --model MODEL --set pilot [--runs 1] [--tool]
    python3 -B bench.py score --src DIR --out DIR

DIR holds the PDFs (questions.json names them). The PDFs, the answers and everything converted from them stay local.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

HERE = Path(__file__).resolve().parent
FRAMEWORK = HERE.parents[2]
sys.path.insert(0, str(FRAMEWORK / "evals" / "host"))
import run_claude  # noqa: E402

QUESTIONS = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
ALLOWED = "Read Grep Glob Skill Bash(pdftotext:*) Bash(pdftoppm:*) Bash(pdfinfo:*) Bash(grep:*) Bash(sed:*) Bash(head:*) Bash(wc:*) Bash(ls:*)"
PROMPT = """工作目錄裡有兩份規格：base-2.4.pdf（NVM Express Base Specification 2.4）與 nvm-1.3.pdf（NVM Command Set Specification 1.3）。
可以用 Read（PDF 用 pages 參數）與 pdftotext、pdftoppm、pdfinfo、grep。轉出來的檔放在工作目錄。

問題（{document}）：{ask}

答案會被人拿去對照原文，所以出處要準。最後只輸出一個 JSON，放在 ```json 區塊裡：
{{"answer": "答案，寫出具體的編號、位元、數值與單位",
  "figure": "圖或表的編號，只寫數字；不是圖表就寫空字串",
  "section": "所在章節的編號",
  "pdf_page": PDF 檔的第幾頁（整數，檔案第一頁是 1）,
  "printed_page": "印在那一頁上的頁碼",
  "quote": "支持答案的一段原文，逐字照抄，20 到 300 字元"}}{tool}"""

NOTE = """工作目錄裡有兩份規格：base-2.4.pdf（NVM Express Base Specification 2.4）與 nvm-1.3.pdf（NVM Command Set Specification 1.3）。
可以用 Read（PDF 用 pages 參數）與 pdftotext、pdftoppm、pdfinfo、grep。轉出來的檔放在工作目錄。

依 {document} 為剛接觸 NVMe 的韌體工程師整理重點：{ask}。
寫成 10 到 14 條，每一條一句中文說明，附一個出處。讀者會照出處翻原文，所以出處要準。

最後只輸出一個 JSON，放在 ```json 區塊裡：
{{"points": [{{"claim": "一句中文說明，寫出具體的編號、數值與單位",
  "document": "base-2.4.pdf 或 nvm-1.3.pdf",
  "figure": "圖或表的編號，只寫數字；不是圖表就寫空字串",
  "section": "所在章節的編號",
  "pdf_page": PDF 檔的第幾頁（整數，檔案第一頁是 1）,
  "printed_page": "印在那一頁上的頁碼",
  "quote": "支持這一條的一段原文，逐字照抄，20 到 300 字元"}}]}}{tool}"""


def normal(text: str) -> str:
    """Only what a reader would not call a difference: spaces, line breaks, soft hyphens, quote shapes."""
    text = unicodedata.normalize("NFKC", text).replace("­", "")
    for shapes, plain in (("‘’‚‛`", "'"), ("“”„", '"'), ("‐‑‒–—−", "-")):
        for mark in shapes:
            text = text.replace(mark, plain)
    return re.sub(r"\s+", "", text)


def page_texts(pdf: Path, page: int) -> list[str]:
    """The page read in three orders: a table cell is whole in one and cut up in another."""
    return [normal(subprocess.run(["pdftotext", *mode, "-f", str(page), "-l", str(page), str(pdf), "-"], capture_output=True, text=True).stdout)
            for mode in (["-layout"], ["-raw"], [])]


def quote_on(pdf: Path, page: int, quote: str) -> bool:
    parts = [normal(part) for part in re.split(r"\[\.\.\.\]|\.\.\.|…", quote) if normal(part)]
    if parts and any(all(part in text for part in parts) for text in page_texts(pdf, page)):
        return True
    # A sentence can run on to the next page, where a header and the repeated table head come between (seen in the pilot).
    whole, here, after = "".join(parts), page_texts(pdf, page), page_texts(pdf, page + 1)
    return any(any(whole[:cut] in text for text in here) and any(whole[cut:] in text for text in after) for cut in range(15, len(whole) - 14))


def answer_of(text: str) -> dict | None:
    for block in reversed(re.findall(r"```json\s*(\{.*?\})\s*```", text or "", re.S)):
        try:
            return json.loads(block)
        except ValueError:
            continue
    return None


def number(value) -> int | None:
    found = re.search(r"\d+", str(value))
    return int(found.group()) if found else None


def score(question: dict, reply: dict | None, pdf: Path) -> dict:
    if reply is None:
        return {"format": False}
    page = number(reply.get("pdf_page"))
    pages = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout).group(1))
    exists = page is not None and 1 <= page <= pages
    said = str(reply.get("answer"))
    result = {"format": True, "answer": all(re.search(pattern, said, re.I) for pattern in question["answer"]),
              "pdf_page": page in question["pdf"], "printed_page": number(reply.get("printed_page")) in question["printed"],
              "quote": exists and len(str(reply.get("quote"))) >= 20 and quote_on(pdf, page, str(reply.get("quote")))}
    if question["figure"]:
        result["figure"] = str(number(reply.get("figure"))) in question["figure"]
    return result


OFFSET = {"base-2.4.pdf": 26, "nvm-1.3.pdf": 0}  # PDF page minus printed page in the body of each document


def score_note(reply: dict | None, src: Path) -> list[dict]:
    """One row of marks per point. Numbers in the claim that the cited page does not have are listed for a person to read."""
    rows = []
    for point in (reply or {}).get("points", []):
        pdf, page, quote = src / str(point.get("document")), number(point.get("pdf_page")), str(point.get("quote"))
        if not pdf.is_file() or page is None:
            rows.append({"format": False})
            continue
        text = "".join(page_texts(pdf, page))
        marks = {"format": True, "quote": len(quote) >= 20 and quote_on(pdf, page, quote),
                 "printed_page": number(point.get("printed_page")) == page - OFFSET[pdf.name]}
        if number(point.get("figure")) is not None:
            marks["figure"] = f"Figure{number(point['figure'])}:" in text
        claim = normal(re.sub(r"(Figure|Section|圖|表|節|第)\s*[\d.]+", "", str(point.get("claim"))))
        marks["unseen_numbers"] = [item for item in re.findall(r"(?<![\d.])\d[\dA-Fa-f.:]*[hb]?(?![\d.])", claim) if item.strip(".:") not in text]
        rows.append(marks)
    return rows


def run(args) -> None:
    for attempt in range(1, args.runs + 1):
        for question in QUESTIONS["questions"] + QUESTIONS["notes"]:
            if args.set != "all" and question["set"] != args.set or args.notes and question not in QUESTIONS["notes"]:
                continue
            name = f"{question['id']}-{args.model}-{'tool' if args.tool else 'plain'}-{attempt}"
            out = args.out / f"{name}.jsonl"
            if out.exists():
                continue
            with tempfile.TemporaryDirectory(dir=args.base) as temp:
                work = Path(temp) / "reader"
                work.mkdir()
                subprocess.run([sys.executable, "-B", str(FRAMEWORK / "scripts/agf.py"), "project", "install", "--target", str(work), "--host", "claude",
                                "--skill", "read-research", "--apply"], check=True, capture_output=True)
                for file in QUESTIONS["documents"].values():
                    shutil.copy(args.src / file, work / file)
                tool, allowed = "", ALLOWED
                if args.tool:
                    command = f"python3 -B {FRAMEWORK / 'scripts/agf.py'} source cite"
                    tool = (f"\n\n輸出之前，把 points 的清單（JSON list）存成工作目錄的 citations.json，每一份文件各跑一次下面的命令，列出來的問題改好再輸出：\n"
                            f"{command} 檔案.pdf --list citations.json")
                    allowed += f" Write Edit Bash({command}:*)"
                prompt = (NOTE if question in QUESTIONS["notes"] else PROMPT).format(document=QUESTIONS["documents"][question["doc"]], ask=question["ask"], tool=tool)
                code = run_claude.run(run_claude.find_cli(), work, args.model, prompt, out, allowed=allowed, budget=args.budget, timeout=900,
                                      extra=("--setting-sources", "project"))  # not the user's own hooks and rules
            print(name, "exit", code, flush=True)


def last_text(path: Path) -> tuple[str, float, int]:
    for line in reversed(path.read_text(encoding="utf-8", errors="replace").splitlines()):
        event = json.loads(line) if line.startswith("{") else {}
        if event.get("type") == "result":
            return event.get("result") or "", event.get("total_cost_usd") or 0.0, event.get("num_turns") or 0
    return "", 0.0, 0


def report(args) -> None:
    known = {question["id"]: question for question in QUESTIONS["questions"] + QUESTIONS["notes"]}
    rows, totals = [], {}
    for path in sorted(args.out.glob("*.jsonl")):
        name, model, kind, attempt = re.fullmatch(r"(.+?)-(claude-.+)-(plain|tool)-(\d+)", path.stem).groups()
        question = known[name]
        text, cost, turns = last_text(path)
        reply = answer_of(text)
        if question in QUESTIONS["notes"]:
            points = score_note(reply, args.src)
            rows.append({"question": name, "model": model, "kind": kind, "attempt": int(attempt), "turns": turns, "cost_usd": round(cost, 3), "points": points})
            print(f"{path.stem}: turns {turns}, ${cost:.2f}, {len(points)} points")
            for index, marks in enumerate(points):
                for item in ("format", "quote", "printed_page", "figure"):
                    if item in marks:
                        good, all_ = totals.setdefault((model, kind), {}).get("note " + item, (0, 0))
                        totals[(model, kind)]["note " + item] = (good + marks[item], all_ + 1)
                wrong = [item for item, passed in marks.items() if passed is False or (item == "unseen_numbers" and passed)]
                if wrong and args.verbose:
                    print("   ", index + 1, wrong, marks.get("unseen_numbers") or "", json.dumps(reply["points"][index], ensure_ascii=False))
            continue
        marks = score(question, reply, args.src / QUESTIONS["documents"][question["doc"]])
        rows.append({"question": name, "model": model, "kind": kind, "attempt": int(attempt), "turns": turns, "cost_usd": round(cost, 3), **marks})
        for item, passed in marks.items():
            good, all_ = totals.setdefault((model, kind), {}).get(item, (0, 0))
            totals[(model, kind)][item] = (good + bool(passed), all_ + 1)
        missed = [item for item, passed in marks.items() if not passed]
        print(f"{path.stem}: turns {turns}, ${cost:.2f}, missed {missed or 'nothing'}")
        if missed and args.verbose:
            print("   ", json.dumps(reply, ensure_ascii=False) if reply else text[-400:])
    for (model, kind), items in totals.items():
        print(model, kind, {item: f"{good}/{all_}" for item, (good, all_) in items.items()})
    if args.to:
        args.to.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="action", required=True)
    one = commands.add_parser("run")
    one.add_argument("--base", type=Path, required=True)
    one.add_argument("--model", required=True)
    one.add_argument("--set", default="pilot")
    one.add_argument("--runs", type=int, default=1)
    one.add_argument("--budget", type=float, default=1.5)
    one.add_argument("--tool", action="store_true", help="let the subject check its citations with agf source cite")
    one.add_argument("--notes", action="store_true", help="only the note tasks")
    two = commands.add_parser("score")
    two.add_argument("--to", type=Path)
    two.add_argument("--verbose", action="store_true")
    for item in (one, two):
        item.add_argument("--src", type=Path, required=True)
        item.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args) if args.action == "run" else report(args)


if __name__ == "__main__":
    main()

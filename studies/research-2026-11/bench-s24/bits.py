"""S24: after conversion, is each field still next to its own bit number? Compared with values read from the page images.

    python3 -B bits.py WORK_DIR      (after tools.py WORK_DIR pymupdf4llm docling)
"""
import collections
import json
from pathlib import Path
import re
import sys

# Read from the rendered pages on 2026-12-12. Document, PDF page, field abbreviation, bit number.
TRUTH = {
    "nvm-1.3": {87: {"PIILB": "4", "PIIFB": "3", "PIT3S": "2", "PIT2S": "1", "PIT1S": "0", "PIP": "3", "PIT": "2:0"},
                88: {"GDS": "4", "WZDS": "3", "DRB": "2:0"},
                98: {"QPIFS": "3", "STCRS": "2", "PISTM16B": "1", "PISTS16B": "0"}},
    "base-2.4": {372: {"DEG": "13", "VCM": "12", "FCM": "11", "MDS": "10", "ULIST": "9", "SQA": "8", "NG": "7", "TBKAS": "6", "PLM": "5",
                       "EGS": "4", "RRLVLS": "3", "NSETS": "2", "NOPSPM": "1"}},
}


def verdict(cells: list[str], name: str, bit: str) -> str:
    index = next(number for number, cell in enumerate(cells) if f"({name}):" in cell)
    numbers = re.findall(r"\d+(?::\d+)?", cells[index - 1].replace("<br>", " ")) if index and not re.search(r"[A-Za-z]", cells[index - 1].replace("<br>", "")) else []
    inside = re.match(r"\s*(?:<br>\s*)*(\d+(?::\d+)?)\s*<br>", cells[index])
    numbers = numbers or ([inside.group(1)] if inside else [])
    if len(numbers) > 1:
        return "several bits in one cell"
    return "no bit number" if not numbers else "right" if numbers[0] == bit else f"wrong bit ({numbers[0]})"


def main() -> None:
    tools = Path(sys.argv[1]) / "tools"
    totals: dict = collections.defaultdict(collections.Counter)
    docling = json.loads((tools / "nvm-1.3.json").read_text(encoding="utf-8"))
    for document, pages in TRUTH.items():
        chunks = json.loads((tools / f"{document}.pymupdf4llm.json").read_text(encoding="utf-8"))
        for page, fields in pages.items():
            rows = {"pymupdf4llm": [[cell for cell in line.replace("**", "").strip("|").split("|") if cell.strip()] for line in chunks[page - 1].splitlines() if line.startswith("|")]}
            if document == "nvm-1.3":
                rows["docling"] = [list(dict.fromkeys(cell["text"] for cell in row)) for table in docling["tables"]
                                   if table["prov"] and table["prov"][0]["page_no"] == page for row in table["data"]["grid"]]
            for tool, lines in rows.items():
                for name, bit in fields.items():
                    cells = next((line for line in lines if any(f"({name}):" in cell for cell in line)), None)
                    result = verdict(cells, name, bit) if cells else "not in a table"
                    totals[tool][re.sub(r" \(.*", "", result)] += 1
                    print(document, page, name, bit, tool, result)
    for tool, counts in totals.items():
        print(tool, dict(counts))


if __name__ == "__main__":
    main()

"""What a program can check in a model's answer, whichever vendor made it, before anybody spends time on it.

`source quotes` looks every quote of a list of findings up in the file it names: a finding whose quote is nowhere was
made up or misread. `source names` lists abbreviations that a document spells out in more than one way; a reviewer reads
one sentence at a time and does not notice that a page took the other meaning (2026-12-24: 12 reviews missed 9 of them).
"""

from __future__ import annotations

from collections import defaultdict
import html
import json
from pathlib import Path
import re

from .common import AgfError, within
from .page_review import _bare
from .sources import load_source

FILE_KEYS, QUOTE_KEYS = ("file", "chapter"), ("quote", "old")
SMALL = r"of|and|the|to|for|in|per|with|or|by|on|as"
FULL = re.compile(rf"((?:[A-Z][\w/-]*|{SMALL})(?: (?:[A-Z][\w/-]*|{SMALL}|is|not|be|[0-9]+)){{0,9}}) \(([A-Z][A-Z0-9]{{1,8}})\)")


def words(path: Path) -> str:
    """The text a reader sees: without tags in a page, all pages of a PDF, anything else as it is."""
    if path.suffix.lower() == ".pdf":
        return "\f".join(entry["text"] for entry in load_source(path)["entries"])
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AgfError(f"{path.name} is not UTF-8 text") from exc
    if path.suffix.lower() in {".html", ".htm"}:
        text = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<(script|style)\b.*?</\1>", "", text, flags=re.S | re.I)))
    return text


def differs_from(quote: str, bare_text: str) -> str:
    """The part of a quote that is not in the text any more, when its beginning is: a slip of the pen, not an invention."""
    low, high, whole = 0, len(_bare(quote)), _bare(quote)
    while low < high:
        middle = (low + high + 1) // 2
        low, high = (middle, high) if whole[:middle] in bare_text else (low, middle - 1)
    if low < max(8, len(whole) // 4):
        return ""
    at = next((at for at in range(len(quote)) if len(_bare(quote[:at + 1])) > low), len(quote))
    return quote[at:at + 60]


def _items(path: Path) -> list[dict] | None:
    """The findings of one answer, also when the model wrote a sentence around them; None when there is no list."""
    text = path.read_text(encoding="utf-8-sig", errors="replace") if path.is_file() else ""
    first, last = text.find("["), text.rfind("]")
    try:
        found = json.loads(text[first:last + 1]) if 0 <= first < last else None
    except ValueError:
        return None
    return found if isinstance(found, list) and all(isinstance(item, dict) for item in found) else None


def _places(item: dict) -> list[tuple[str, str]]:
    """Every (file, quote) of a finding: its own, and the ones in a list such as "places", which may leave the file to the finding."""
    mine = next((item[key] for key in FILE_KEYS if item.get(key)), "")
    rows = [item, *(row for value in item.values() if isinstance(value, list) for row in value if isinstance(row, dict))]
    return [(str(next((row[key] for key in FILE_KEYS if row.get(key)), mine)), str(quote)) for row in rows if (quote := next((row[key] for key in QUOTE_KEYS if key in row), None)) is not None]


def _file(root: Path, name: str) -> Path | None:
    for tried in () if not name else (name, f"{name}.md", f"{name}.txt", f"{name}.html"):
        path = within(root, root / tried)
        if path.is_file():
            return path
    return None


def quotes(args) -> dict:
    root, texts = Path(args.root).resolve(), {}
    empty, found, sound = [], [], 0
    for answer in map(Path, args.answers):
        items = _items(answer)
        if items is None:
            empty.append(str(answer))
            continue
        for number, item in enumerate(items, 1):
            places, wrong = _places(item), []
            for name, quote in places:
                try:
                    path = _file(root, name)
                except AgfError:
                    path = None
                try:
                    if path and path not in texts:
                        texts[path] = _bare(words(path))
                except AgfError as exc:
                    wrong.append({"file": name, "quote": quote[:120], "why": f"the file cannot be read: {exc}"})
                    continue
                if not path or not _bare(quote) or _bare(quote) not in texts[path]:
                    rest = differs_from(quote, texts[path]) if path else ""
                    wrong.append({"file": name, "quote": quote[:120], "why": "no such file" if not path else "not in the file", **({"differs_from": rest} if rest else {})})
            if places and not wrong:
                sound += 1
            else:
                found.append({"answer": answer.name, "item": number, "wrong": wrong or [{"why": "it gives no file and quote"}]})
    return {"status": "PROBLEMS" if found or empty else "CLEAN", "sound": sound, "to_ask_again": found, "answers_missing": empty, "_exit_code": 1 if found or empty else 0,
            "summary": f"{sound} findings stand on words that are really there; {len(found)} do not" + (f"; {len(empty)} answers are missing or hold no list" if empty else "") + ".",
            "meaning": "A quote that is there does not make the finding right: read the place before you change anything. Send only the missing answers again."}


def names(text: str) -> dict[str, dict[str, int]]:
    """{abbreviation: {full name in small letters: how often}}, for names whose capitals can spell the abbreviation."""
    found: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for match in FULL.finditer(re.sub(r"\s+", " ", text)):
        parts, short = [part for part in re.split(r"[ /-]", match[1]) if part[:1].isupper()], match[2]
        start = next((at for at, part in enumerate(parts) if part[0] == short[0] and len(parts) - at <= len(short) + 1), None)
        if start is not None:
            found[short][" ".join(parts[start:]).lower()] += 1
    return found


def several(args) -> dict:
    both: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for source in args.source:
        for short, rows in names(words(Path(source))).items():
            for full, count in rows.items():
                both[short][full] += count
    double = {short: dict(sorted(rows.items(), key=lambda row: -row[1])) for short, rows in sorted(both.items()) if len(rows) > 1}
    used = []
    for page in map(Path, args.page):
        text = re.sub(r"\s+", " ", words(page))
        for short, rows in double.items():
            if re.search(rf"(?<![A-Za-z0-9]){short}(?![A-Za-z0-9])", text):
                used.append({"page": str(page), "short": short, "page_says": [full for full in rows if full in text.lower()], "source_has": list(rows)})
    return {"status": "LISTED", "several_names": double, **({"on_the_pages": used} if args.page else {}),
            "summary": f"{len(double)} abbreviations have more than one full name in the source" + (f"; the pages use them in {len(used)} places." if args.page else "."),
            "meaning": "Two spellings of one name are listed too. For each place, look which meaning the paragraph needs."}


def register(commands) -> None:
    item = commands.add_parser("quotes", help="Look up every quote of a model's findings (JSON) in the files it names; list the answers that are missing")
    item.add_argument("answers", nargs="+", metavar="ANSWER.json", help="A list of findings, each with a file (or chapter) and a quote, or with several of them in a list")
    item.add_argument("--root", default=".", help="The folder that the file names start from")
    item.set_defaults(func=quotes)
    item = commands.add_parser("names", help="Abbreviations that a document spells out in more than one way, and which meaning a page took")
    item.add_argument("source", nargs="+", help="The documents to learn the names from: PDF, HTML or text")
    item.add_argument("--page", action="append", default=[], metavar="FILE", help="Also show which full name this page uses (repeatable)")
    item.set_defaults(func=several)

"""Check citations against a PDF: is the quote on the page, is that the page's printed label, is the figure there.

S24 measured what goes wrong in notes taken from an 870-page specification: quotes and page numbers were right,
but one figure number in five named a figure that is on another page."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
import unicodedata

from .common import AgfError

SHORTEST = 20  # characters without spaces; anything shorter can be on a page by chance
FIGURE, TABLE = r"(?:figure|fig\.?|圖)", r"(?:table|tab\.?|表)"
NUMBER = r"(?:[A-Z][.-]?)?\d+(?:[.-]\d+)*"
# Arabic, or a roman numeral that is one: "civil" is made of the same letters and is not.
LABEL = re.compile(r"\d{1,5}|(?=[ivxlc])(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})", re.IGNORECASE)


class NoReader(AgfError):
    pass


def _readings(path: Path) -> list[list[str]]:
    """The document's pages, read in one or more orders: a table cell is whole in one and cut up in another."""
    tool = shutil.which("pdftotext")
    if tool:
        found = []
        for mode in (["-layout"], ["-raw"], []):
            try:
                done = subprocess.run([tool, "-enc", "UTF-8", *mode, str(path), "-"], capture_output=True, timeout=300)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise AgfError(f"pdftotext did not finish: {exc}") from exc
            if done.returncode != 0:
                raise AgfError(f"Cannot read {path}: {done.stderr.decode('utf-8', 'replace').strip()[:300]}")
            pages = done.stdout.decode("utf-8", "replace").split("\f")
            found.append(pages[:-1] if len(pages) > 1 and not pages[-1].strip() else pages)  # each page ends with a form feed
        return found
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise NoReader("Reading a PDF needs pdftotext (poppler) or the optional pypdf; neither is here, and nothing was installed") from exc
    try:
        return [[page.extract_text() or "" for page in PdfReader(str(path)).pages]]
    except Exception as exc:
        raise AgfError(f"Cannot read {path}: {exc}") from exc


def _plain(text: str) -> str:
    """Without what a reader would not call a difference: spaces, line breaks, and the shapes of quotes and dashes."""
    text = unicodedata.normalize("NFKC", text).replace("­", "")
    text = re.sub("[‘’‚‛`]", "'", re.sub("[“”„]", '"', re.sub("[‐-―−]", "-", text)))
    return re.sub(r"\s+", "", text)


def _orders(readings: list[list[str]]) -> list[list[str]]:
    """Each reading as it is, and with words put back together that a hyphen split at a line end."""
    joined = [[re.sub(r"(?<=[a-z])-[ \t]*\n\s*(?=[a-z])", "", text) for text in pages] for pages in readings]
    return [[_plain(text) for text in pages] for pages in [*readings, *joined]]


def _holds(text: str, parts: list[str]) -> bool:
    at = 0
    for part in parts:
        at = text.find(part, at)
        if at < 0:
            return False
        at += len(part)
    return True


def _runs_on(here: list[str], after: list[str], whole: str) -> bool:
    """A sentence can continue on the next page. Only a page number, a page header and a repeated table head may come
    between, so the first half has to be near the end of its page and the second near the start of the next."""
    least = SHORTEST // 2
    ends, starts = [text[-(len(whole) + 120):] for text in here], [text[:len(whole) + 600] for text in after]
    return any(any(whole[:cut] in text for text in ends) and any(whole[cut:] in text for text in starts) for cut in range(least, len(whole) - least + 1))


def _label(text: str) -> str | None:
    """The page number printed alone on one of the first or last two lines, or None."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in [*reversed(lines[-2:]), *lines[:2]]:
        if LABEL.fullmatch(re.sub(r"(?i)^page\s+", "", line)):
            return re.sub(r"(?i)^page\s+", "", line).lower()
    return None


def _captions(readings: list[list[str]], kind: str, number: str) -> list[int]:
    """Pages where a line starts with the caption: the number, then : or . or a dash, or a title that starts with a capital
    ("Figure 3 shows" is a sentence). A table that runs on repeats its caption; a line in a list of figures is not one.
    A sentence that breaks right before "Figure 3: ..." looks the same and is taken for a caption."""
    start = re.compile(rf"^\s*(?i:{kind})\s*(?i:{re.escape(number)})(?:\s*[:：.](?!\d)|\s*[\u2013\u2014-]\s|\s+(?=[A-Z\u3400-\u9fff]))")
    leader = re.compile(r"\.{4}|(\. ){4}")
    found = set()
    for pages in readings:
        for index, text in enumerate(pages, 1):
            lines = text.splitlines()
            if index not in found and any(start.match(line) and not leader.search(line) for line in lines) and sum(bool(leader.search(line)) for line in lines) < 5:
                found.add(index)
    for index in sorted(found):  # a long table does not repeat its caption on every page
        later = [page for page in (index + 2, index + 3) if page in found]
        if later and index + 1 not in found:
            found.update(range(index + 1, later[0]))
    return sorted(found)


def _figure(value) -> tuple[str, str, str] | None:
    """What to look for and what to call it: "174", "Fig. 3", "Table A-1", "表 2"."""
    found = re.search(rf"(?:({TABLE})|{FIGURE})?\s*({NUMBER})", str(value or ""), re.IGNORECASE)
    return ((TABLE, "Table") if found.group(1) else (FIGURE, "Figure")) + (found.group(2),) if found else None


def _ranges(pages: list[int]) -> str:
    spans: list[list[int]] = []
    for page in pages:
        if spans and page == spans[-1][1] + 1:
            spans[-1][1] = page
        else:
            spans.append([page, page])
    return ", ".join(str(first) if first == last else f"{first}-{last}" for first, last in spans)


def check(path: Path, citations: list[dict]) -> dict:
    """One result per citation, with the problems found; `found_on` says where the quote or figure really is."""
    readings = _readings(path)
    plain = _orders(readings)
    total = len(readings[0])
    captions: dict[tuple, list[int]] = {}
    results = []
    for number, citation in enumerate(citations, 1):
        page, quote = citation["page"], str(citation.get("quote") or "")
        problems: list[dict] = []
        results.append({"number": number, "page": page, "problems": problems})
        if not 1 <= page <= total:
            problems.append({"kind": "page", "message": f"The file has pages 1 to {total}."})
            continue
        here = [pages[page - 1] for pages in plain]
        if not any(here):
            problems.append({"kind": "no-text", "message": f"Page {page} has no text layer; compare it with the page by eye."})
            continue
        parts = [part for part in map(_plain, re.split(r"\[\.\.\.\]|\.\.\.|…", quote)) if part]
        whole = "".join(parts)
        if len(whole) < SHORTEST:
            problems.append({"kind": "quote-too-short", "message": f"A quote needs at least {SHORTEST} characters without spaces to show anything."})
        elif not any(_holds(text, parts) for text in here) and not (
                page < total and len(parts) == 1 and _runs_on(here, [pages[page] for pages in plain], whole)):
            found = sorted({index for pages in plain for index, text in enumerate(pages, 1) if _holds(text, parts)})
            if not found and page > 1 and len(parts) == 1 and _runs_on([pages[page - 2] for pages in plain], here, whole):
                found = [page - 1]  # it starts on the page before: that is the page to cite
            problems.append({"kind": "quote", "found_on": found,
                             "message": f"The quote is not on page {page}" + (f"; it is on page {_ranges(found)}." if found else ", nor word for word on any other page.")})
        printed = _label(readings[0][page - 1])
        claimed = re.sub(r"(?i)^\s*(?:pages?\b|pp?\.|第)?\s*|\s*頁?\s*$", "", str(citation.get("printed") or "")).lower()
        if claimed and printed and claimed != printed:
            problems.append({"kind": "printed-page", "printed": printed, "message": f"Page {page} of the file is printed as {printed}, not {claimed}."})
        if (figure := _figure(citation.get("figure"))):
            kind, name, label = figure
            if (kind, label) not in captions:
                captions[kind, label] = _captions(readings, kind, label)
            if page not in (found := captions[kind, label]):
                problems.append({"kind": "figure", "found_on": found, "message": f"{name} {label} is not on page {page}"
                                 + (f"; it is on page {_ranges(found)}. Cite that page for the figure, or leave the figure out."
                                    if found else ", and no caption for it was found.")})
    return {"pages": total, "citations": results}


def _page(value) -> int:
    if isinstance(value, bool) or not (isinstance(value, int) or isinstance(value, str) and value.strip().isdecimal()):
        raise ValueError(f"a page is a whole number, not {value!r}")
    return int(value)


def _listed(path: Path, document: str) -> tuple[list[dict], int]:
    """The citations of this document with their place in the list, and how many name another one."""
    wanted, others = [], 0
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(items, list):
            raise ValueError("not a list")
        for number, item in enumerate(items, 1):
            name = re.split(r"[\\/]", str(item.get("document") or document))[-1]
            if name.lower() != document.lower():
                others += 1
                continue
            wanted.append({"number": number, "page": _page(item.get("page", item.get("pdf_page"))), "quote": item.get("quote"),
                           "printed": item.get("printed", item.get("printed_page")), "figure": item.get("figure")})
        if not wanted:
            raise ValueError(f"no citation of {document} in it ({others} name another document)")
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        raise AgfError(f"--list needs a JSON list of objects with page (or pdf_page), quote, and optionally printed (printed_page), figure and document: {exc}") from exc
    return wanted, others


def run(args) -> dict:
    path = Path(args.input).resolve()
    if path.suffix.lower() != ".pdf" or not path.is_file():
        raise AgfError(f"Not a local PDF: {path}")
    if args.list:
        wanted, others = _listed(Path(args.list), path.name)
    elif args.page is None or not args.quote:
        raise AgfError("Give --page and --quote, or --list with a JSON file")
    else:
        wanted, others = [{"number": 1, "page": args.page, "quote": args.quote, "printed": args.printed, "figure": args.figure}], 0
    try:
        found = check(path, wanted)
    except NoReader as exc:
        return {"status": "UNAVAILABLE", "detail": str(exc), "_exit_code": 3}
    for item, citation in zip(found["citations"], wanted):
        item["number"] = citation["number"]
    wrong = [item for item in found["citations"] if item["problems"]]
    return {"status": "MISMATCH" if wrong else "MATCH", "source": str(path), "pages": found["pages"], "checked": len(wanted), "other_documents": others,
            "citations": wrong, "_exit_code": 1 if wrong else 0,
            "limitation": "Compares words and numbers with the PDF's text layer. It does not judge whether the quote supports the claim, "
                          "and a page label it cannot find is not reported."}


def register(commands) -> None:
    cite = commands.add_parser("cite", help="Check that a quote, its page label and its figure number match the PDF page they name")
    cite.add_argument("input")
    cite.add_argument("--page", type=int, help="Page of the file, counted from 1")
    cite.add_argument("--quote", help="Text copied word for word; ... leaves text out")
    cite.add_argument("--printed", help="The page number printed on that page")
    cite.add_argument("--figure", help="Figure number, or \"Table 3\"")
    cite.add_argument("--list", metavar="FILE", help="JSON list of {page, quote, printed, figure, document}; only problems are printed")
    cite.set_defaults(func=run)

"""Check citations against a PDF: is the quote on the page, is that the page's printed label, is the figure there.

S24 measured what goes wrong in notes taken from an 870-page specification: quotes and page numbers were right,
but one figure number in five named a figure that is on another page."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shutil
import subprocess
import unicodedata

from .common import AgfError

SHORTEST = 20  # characters without spaces; anything shorter can be on a page by chance
# A whole Chinese sentence is often shorter. From 10 characters on it counts when no other page of the document has it:
# in three Chinese documents (2026-12-23) a piece of 10 characters also stood on another page 19 % of the time.
SHORTEST_CHINESE = 10
FIGURE, TABLE = r"(?:figure|fig\.?|圖)", r"(?:table|tab\.?|表)"
NUMBER = r"(?:[A-Z][.-]?)?\d+(?:[.-]\d+)*"
# Arabic, or a roman numeral that is one: "civil" is made of the same letters and is not.
LABEL = re.compile(r"\d{1,5}|(?=[ivxlc])(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})", re.IGNORECASE)


class NoReader(AgfError):
    pass


def _readings(path: Path, modes: tuple = ("-layout", "-raw", ""), first: int = 1, last: int | None = None) -> list[list[str]]:
    """The document's pages, or only first to last, read in one or more orders: a table cell is whole in one and cut up in another. The orders are
    read at the same time: one after another took 7 seconds for 1,900 pages."""
    tool = shutil.which("pdftotext")
    if tool:
        def read(mode: str) -> list[str]:
            try:
                done = subprocess.run([tool, "-enc", "UTF-8", "-f", str(first), *(["-l", str(last)] if last else []), *([mode] if mode else []), str(path), "-"], capture_output=True, timeout=300)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise AgfError(f"pdftotext did not finish: {exc}") from exc
            if done.returncode != 0:
                raise AgfError(f"Cannot read {path}: {done.stderr.decode('utf-8', 'replace').strip()[:300]}")
            pages = done.stdout.decode("utf-8", "replace").split("\f")
            return pages[:-1] if len(pages) > 1 and not pages[-1].strip() else pages  # each page ends with a form feed

        with ThreadPoolExecutor(len(modes)) as pool:
            return list(pool.map(read, modes))
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise NoReader("Reading a PDF needs pdftotext (poppler) or the optional pypdf; neither is here, and nothing was installed") from exc
    try:
        return [[page.extract_text() or "" for page in PdfReader(str(path)).pages[first - 1:last]]]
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
    name = rf"(?i:{kind})\s*(?i:{re.escape(number)})"
    # One publisher puts a link mark (§) before or after the number, in captions and in sentences alike.
    start = re.compile(rf"^\s*(?:{name}(?:\s*[:：.](?!\d)|\s*[\u2013\u2014-]\s|\s*§|\s+(?=[A-Z\u3400-\u9fff]))|§\s*{name}(?:\s*[:：§]|\s+(?=[A-Z0-9\u3400-\u9fff])))")
    # The same publisher, in captions only: the mark between the word and the number, or after a title that starts with a
    # digit, or at the start of the caption's second line. (In a sentence it stands before the word: "in § Table 7-4".)
    marked = re.compile(rf"^\s*(?:(?i:{kind})\s*§\s*(?i:{re.escape(number)})(?![\w-]|\.\d)|{name}\s*\n\s*§"
                        rf"|{name}[ \t]+\d[^\n]*(?:§[ \t]*$|\n\s*§(?!\s*(?:Section|Chapter|Appendix|{FIGURE}|{TABLE}))))", re.MULTILINE)
    leader = re.compile(r"\.{4}|(\. ){4}")
    found = set()
    spellings = {number, number.upper(), number.lower()}
    for pages in readings:
        for index, text in enumerate(pages, 1):
            if not any(spelling in text for spelling in spellings):
                continue  # most pages of a long document; reading their lines for every caption took minutes
            lines = text.splitlines()
            if index not in found and (marked.search(text) or any(start.match(line) and not leader.search(line) for line in lines)) and sum(bool(leader.search(line)) for line in lines) < 5:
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


def _shown(pages: list[int], offset: int) -> str:
    """Pages of the file as the reader cites them: `offset` is how far the file runs ahead of the printed numbers."""
    front = [page for page in pages if page <= offset]
    return ", ".join(filter(None, [_ranges([page - offset for page in pages if page > offset]), f"{_ranges(front)} of the file, before page 1" if front else ""]))


def _missing_fields(readings: list[list[str]], span: range, fields: list[str], figure_pages: list[int], offset: int = 0) -> list[dict]:
    """Field names that stand on none of the cited pages, with the pages that define them: "Name (ABC)". In a table that runs
    over forty pages the figure number is right and the page is not; only the field tells."""
    problems = []
    for name in fields:
        word = re.compile(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])")
        if any(word.search(pages[page - 1]) for pages in readings for page in span):
            continue
        defined = [index for index, text in enumerate(readings[0], 1) if f"({name})" in text]
        found = [page for page in defined if page in figure_pages] or defined[:5]
        problems.append({"kind": "field", "field": name, "found_on": found, "message": f"{name} is not on page {_shown(list(span), offset)}"
                         + (f"; it is defined on page {_shown(found, offset)}." if found else ", and no definition of it was found.")})
    return problems


def _tree(path: Path) -> list[dict] | None:
    """The section tree of the bookmarks, or None when it cannot be read; then sections are not compared."""
    from .pdfspec import NoReader as NoTree, sections
    try:
        return sections(path) or None
    except NoTree:
        return None


def _section(tree: list[dict], number: str) -> dict | None:
    wanted = re.compile(rf"(?:(?:Section|Annex|Appendix|第)\s*)?{re.escape(number)}(?![\w]|\.\d)", re.IGNORECASE)
    return next((item for item in tree if wanted.match(item["title"])), None)


def _note_line(lines: list[str], parts: list[str]) -> int | None:
    """The line with the mark of the footnote that holds the quote: a note stands at the foot of the page, after other
    headings, and belongs to where its number is. Only numbers from 10 up: "1." is more often the first line of a list."""
    starts = [(number, match.group(1)) for number, line in enumerate(lines) if (match := re.match(r"\s*(\d{2,3})\.\s+\S", line))]
    for (first, label), stop in zip(starts, [*(number for number, _ in starts[1:]), len(lines)]):
        if _holds(_plain("\n".join(lines[first:stop])), parts):
            mark = re.compile(rf"(?<![\w.,-]){label}(?![\w.,-])")
            return next((number for number, line in enumerate(lines[:starts[0][0]]) if mark.search(line)), None)
    return None


def _other_section(tree: list[dict], place: dict, readings: list[list[str]], page: int, parts: list[str]) -> str | None:
    """The heading a quote stands under when that is not the cited section or one inside it. Several sections often share a
    page, so the page alone does not show it. None when the headings cannot be told apart from the text."""
    from .pdfspec import _heading
    at = tree.index(place)
    inner = next((n for n, item in enumerate(tree[at + 1:], at + 1) if item["level"] <= place["level"]), len(tree))
    for pages in readings:
        lines, current = pages[page - 1].splitlines(), None
        starts = [(number, n) for number, line in enumerate(lines) for n, item in enumerate(tree) if item["page"] == page and _heading(line.replace("§", " "), item["title"])]
        if len({n for _, n in starts}) != sum(item["page"] == page for item in tree):
            continue  # a heading was not found as one line: no claim
        before = next((n for n in range(len(tree) - 1, -1, -1) if tree[n]["page"] < page), None)
        if (noted := _note_line(lines, parts)) is not None:
            current = next((n for number, n in reversed(starts) if number <= noted), before)
            return None if current is None or at <= current < inner else tree[current]["title"]
        for (first, n), stop in zip([(0, before), *starts], [*(number for number, _ in starts), len(lines)]):
            text = _plain("\n".join(lines[first:stop]))
            # A quote that runs on to the next page belongs to the heading under which it starts.
            onward = stop == len(lines) and len(parts) == 1 and page < len(pages) and _runs_on([text], [_plain(pages[page])], parts[0])
            if _holds(text, parts) or onward:
                current = n if current is None or at <= n < inner else current
        if current is not None:
            return None if at <= current < inner else tree[current]["title"]
    return None


def check(path: Path, citations: list[dict], offset: int = 0) -> dict:
    """One result per citation, with the problems found; `found_on` says where the quote or figure really is.

    `page` is a page or (first, last). A citation without a quote is checked for its place only. A `section` has to hold the
    cited pages, and stands for its own pages when no page is given; both need the PDF's bookmarks. The pages given are pages
    of the file; with an `offset` the messages name the printed ones, which are the ones the caller has to write."""
    readings = _readings(path)
    tree = _tree(path) if any(citation.get("section") for citation in citations) else None
    plain = _orders(readings)
    total = len(readings[0])
    captions: dict[tuple, list[int]] = {}
    results = []
    for number, citation in enumerate(citations, 1):
        named = str(citation.get("section") or "").lstrip("§ ")
        place = _section(tree, named) if tree and named else None
        if citation.get("page") is None:
            if not place:
                why = f"No page was given and no bookmark starts with {named!r}." if tree else "Without a page, a section needs the PDF's bookmarks and pdfminer.six."
                results.append({"number": number, "page": None, "problems": [{"kind": "section", "message": why}]})
                continue
            citation = {**citation, "page": (place["page"], place["end"])}
        page, last = citation["page"] if isinstance(citation["page"], tuple) else (citation["page"],) * 2
        quote, fields, span = str(citation.get("quote") or ""), list(citation.get("fields") or []), range(page, last + 1)
        problems: list[dict] = []
        results.append({"number": number, "page": page if page == last else f"{page}-{last}", "problems": problems})
        if not 1 <= page <= last <= total:
            problems.append({"kind": "page", "message": f"The file has pages 1 to {total}." + (f" It runs {offset} pages ahead of the printed numbers." if offset else "")})
            continue
        if named and tree and not (place and place["page"] <= page and last <= place["end"]):
            problems.append({"kind": "section", "message": f"No bookmark starts with {named}." if not place else
                             f"Section {named} is on page {_shown(list(range(place['page'], place['end'] + 1)), offset)}, not on all of {_shown(list(span), offset)}."})
        if not any(pages[n - 1] for pages in plain for n in span):
            problems.append({"kind": "no-text", "message": f"Page {_shown([page], offset)} has no text layer; compare it with the page by eye."})
            continue
        parts = [part for part in map(_plain, re.split(r"\[\.\.\.\]|\.\.\.|…", quote)) if part]
        whole = "".join(parts)
        # With a range, the quote is looked for on each of its pages, and the first one answers for the page label.
        page = next((n for n in span if any(_holds(pages[n - 1], parts) for pages in plain)), page) if parts else page
        here = [pages[page - 1] for pages in plain]
        if not quote and (citation.get("figure") or fields):
            pass  # only the place was cited, so only the place is checked
        elif len(whole) < SHORTEST and len(re.findall(r"[\u3400-\u9fff]", whole)) < SHORTEST_CHINESE:
            problems.append({"kind": "quote-too-short", "message": f"A quote needs at least {SHORTEST} characters without spaces to show anything"
                             f" ({SHORTEST_CHINESE} Chinese characters, when no other page has them)."})
        elif len(whole) < SHORTEST and any(_holds(text, parts) for text in here) and (
                others := sorted({index for pages in plain for index, text in enumerate(pages, 1) if index not in span and _holds(text, parts)})):
            problems.append({"kind": "quote-too-short", "found_on": others,
                             "message": f"This short quote is also on page {_shown(others, offset)}; quote more of the sentence."})
        elif not any(_holds(text, parts) for text in here) and not (
                page < total and len(parts) == 1 and _runs_on(here, [pages[page] for pages in plain], whole)):
            found = sorted({index for pages in plain for index, text in enumerate(pages, 1) if _holds(text, parts)})
            if not found and page > 1 and len(parts) == 1 and _runs_on([pages[page - 2] for pages in plain], here, whole):
                found = [page - 1]  # it starts on the page before: that is the page to cite
            problems.append({"kind": "quote", "found_on": found,
                             "message": f"The quote is not on page {_shown([page], offset)}" + (f"; it is on page {_shown(found, offset)}." if found else ", nor word for word on any other page.")})
        if parts and place and not problems and (other := _other_section(tree, place, readings, page, parts)):
            problems.append({"kind": "section", "message": f"The quote is on page {_shown([page], offset)}, but under {other}, not under {named}."})
        printed = _label(readings[0][span[0] - 1])
        claimed = re.sub(r"(?i)^\s*(?:pages?\b|pp?\.|第)?\s*|\s*頁?\s*$", "", str(citation.get("printed") or "")).lower()
        if claimed and printed and claimed != printed:
            problems.append({"kind": "printed-page", "printed": printed, "message": f"Page {span[0]} of the file is printed as {printed}, not {claimed}."})
        found = []
        if (figure := _figure(citation.get("figure"))):
            kind, name, label = figure
            if (kind, label) not in captions:
                captions[kind, label] = _captions(readings, kind, label)
            if not set(span) & set(found := captions[kind, label]):
                problems.append({"kind": "figure", "found_on": found, "message": f"{name} {label} is not on page {_shown(list(span), offset)}"
                                 + (f"; it is on page {_shown(found, offset)}. Cite that page for the figure, or leave the figure out."
                                    + (f" If the {name.lower()} runs on without a new caption, cite {found[-1] - offset}-{last - offset}." if offset < found[-1] < page <= found[-1] + 30 else "")
                                    if found else ", and no caption for it was found.")})
        problems.extend(_missing_fields(readings, span, fields, found, offset))
    unread = "" if tree or not any(citation.get("section") for citation in citations) else "The PDF has no bookmarks, or pdfminer.six is not here."
    return {"pages": total, "citations": results, "sections_not_compared": unread}


CONDITION = re.compile(r"\b(?:if|unless|except(?:ions?)?|only|intended|permitted|optional(?:ly)?|not required|implementation specific|otherwise|"
                       r"recommended|when|while|until|prior to|completed by)\b|除非|如果|若|僅|只有|例外|不適用", re.IGNORECASE)


ABBREVIATED = re.compile(r"\b(Figs?|Tab|Secs?|Nos?|Eqs?|Vol|Refs?|Ch|pp?)\. (?=\d)")  # "Fig. 1." ends no sentence at "Fig." and starts no list
ITEM = r"(?:\d{1,2}[.)]|[a-z]\))\s\S"
SENTENCE = re.compile(r"(?<=[.:;])(?<![.:;] \d\.)(?<![.:;] \d\d\.)(?<!; and \d\.)(?<!; or \d\.)\s(?=[A-Z(•◦▪])|"
                      rf"(?:(?<=[.:;])|(?<=; and)|(?<=; or))\s(?={ITEM})|(?<=[。；])|(?=[•◦▪])")


def conditions(text: str, quote: str, before: int = 3, after: int = 4, longest: int = 300, items: int = 12) -> list[str]:
    """The sentences around a quote that limit it: if, unless, only, permitted, ... Most errors a review found in one
    teaching chapter were not strong words; the chapter left out a condition that stood next to the cited sentence.
    When the quoted sentence ends with a colon ("the following conditions are met:"), its list is what limits it."""
    parts = [part for part in map(_plain, re.split(r"\[\.\.\.\]|\.\.\.|…", quote)) if part]
    joined = ABBREVIATED.sub("\\1.\0", re.sub(r"\s+", " ", text))
    sentences = [part.replace("\0", " ").strip() for part in SENTENCE.split(joined) if part.strip()]
    ends, size = [], 0
    for sentence in sentences:
        size += len(_plain(sentence))
        ends.append(size)
    start = "".join(map(_plain, sentences)).find(parts[0]) if parts else -1
    if start < 0:
        return []
    at = next(number for number, end in enumerate(ends) if end > start)
    listed = range(0)
    if re.search(r"[:：]$", sentences[at]):
        stop = next((number for number in range(at + 1, len(sentences)) if not re.match(rf"[•◦▪]|{ITEM}", sentences[number])), len(sentences))
        listed = range(at, min(stop, at + items + 1)) if stop > at + 1 else listed
    around = range(max(at - before, 0), min(at + after + 1, len(sentences)))
    chosen = [sentences[number] for number in sorted({*around, *listed}) if number in listed or CONDITION.search(sentences[number])]
    return [sentence[:longest] + ("…" if len(sentence) > longest else "") for sentence in chosen]


def limits(path: Path, wanted: list[dict]) -> list[list[str]]:
    """For each citation, the limiting sentences beside its quote."""
    from .pdfspec import without_headers
    pages, found = without_headers(_readings(path, ("-layout",))[0]), []
    for citation in wanted:
        first, last = citation["page"] if isinstance(citation["page"], tuple) else (citation["page"] or 0,) * 2
        found.append(conditions("\n".join(pages[first - 1:last]), str(citation["quote"])) if citation.get("quote") and first else [])
    return found


def _page(value):
    """A page of the file, or (first, last) for "147-149"."""
    found = None if isinstance(value, bool) else re.fullmatch(r"\s*(\d+)(?:\s*[-\u2013]\s*(\d+))?\s*", str(value))
    if not found or found.group(2) and int(found.group(2)) < int(found.group(1)):
        raise ValueError(f"a page is a whole number or a range such as 147-149, not {value!r}")
    return (int(found.group(1)), int(found.group(2))) if found.group(2) else int(found.group(1))


def _names(value) -> list[str]:
    return [name.strip() for name in (value.split(",") if isinstance(value, str) else value or []) if str(name).strip()]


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
            page = item.get("page", item.get("pdf_page"))
            wanted.append({"number": number, "page": None if page is None and item.get("section") else _page(page), "section": item.get("section"), "quote": item.get("quote"),
                           "printed": item.get("printed", item.get("printed_page")), "figure": item.get("figure"), "fields": _names(item.get("fields"))})
        if not wanted:
            raise ValueError(f"no citation of {document} in it ({others} name another document)")
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        raise AgfError(f"--list needs a JSON list of objects with page (or pdf_page), quote, and optionally printed (printed_page), figure and document: {exc}") from exc
    return wanted, others


def _facts(name: str, *arguments: str) -> str:
    tool = shutil.which(name)
    try:
        return subprocess.run([tool, *arguments], capture_output=True, timeout=60).stdout.decode("utf-8", "replace") if tool else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _from_ocr(path: Path, page: int = 1) -> bool:
    """Whether a program read the text of this page from a picture: the file names such a program, or one picture covers the page.
    Scanners write many names (two NASA reports of 1969 and 1971: "Pdf.Capture", "Acrobat Capture"), so the picture counts as well."""
    facts = _facts("pdfinfo", "-f", str(page), "-l", str(page), str(path))
    if re.search(r"(?im)^(?:creator|producer):.*(?:ocr|tesseract|abbyy|capture)", facts):
        return True
    if not (size := re.search(r"(?m)^Page\s+\d+ size:\s+([\d.]+) x ([\d.]+)", facts)):
        return False
    short, long = sorted(map(float, size.groups()))
    for row in _facts("pdfimages", "-f", str(page), "-l", str(page), "-list", str(path)).splitlines()[2:]:
        cells = row.split()  # page num type width height color comp bpc enc interp object ID x-ppi y-ppi size ratio
        try:
            sides = sorted(72 * int(cells[at]) / int(cells[at + 9]) for at in (3, 4))
        except (IndexError, ValueError, ZeroDivisionError):
            continue
        if sides[0] >= 0.9 * short and sides[1] >= 0.9 * long:
            return True
    return False


def run(args) -> dict:
    path = Path(args.input).resolve()
    if path.suffix.lower() != ".pdf" or not path.is_file():
        raise AgfError(f"Not a local PDF: {path}")
    if args.list:
        wanted, others = _listed(Path(args.list), path.name)
    elif args.page is None and not args.section or not (args.quote or args.figure or args.field or args.page and args.section):
        raise AgfError("Give --page or --section with --quote, --figure or --field, or --list with a JSON file")
    else:
        try:
            page = None if args.page is None else _page(args.page)
        except ValueError as exc:
            raise AgfError(f"--page: {exc}") from exc
        wanted, others = [{"number": 1, "page": page, "section": args.section, "quote": args.quote, "printed": args.printed, "figure": args.figure, "fields": _names(args.field)}], 0
    try:
        found = check(path, wanted)
    except NoReader as exc:
        return {"status": "UNAVAILABLE", "detail": str(exc), "_exit_code": 3}
    for item, citation in zip(found["citations"], wanted):
        item["number"] = citation["number"]
    wrong = [item for item in found["citations"] if item["problems"]]
    beside = {}
    if getattr(args, "conditions", False):
        for citation, near in zip(wanted, limits(path, wanted)):
            if citation.get("quote"):
                first = citation["page"][0] if isinstance(citation["page"], tuple) else citation["page"]
                beside[f"{citation['number']}: {f'p. {first}' if first else '§' + str(citation['section'])}, {str(citation['quote'])[:50]}"] = near
    place_only = sum(not item.get("quote") for item in wanted)
    return {"status": "MISMATCH" if wrong else "MATCH", "source": str(path), "pages": found["pages"], "checked": len(wanted), "place_only": place_only, "other_documents": others,
            **({"sections_not_compared": found["sections_not_compared"]} if found["sections_not_compared"] else {}),
            "citations": wrong, **({"conditions": beside} if beside else {}), "_exit_code": 1 if wrong else 0,
            **({"text_from_ocr": "A program read this text from pictures and misreads characters, Chinese ones often, and 1 as l or I, 0 as O. Compare a refused quote "
                                 "with the picture of the page by eye before you call it wrong."}
               if (refused := [item["page"] for item in wrong if any(problem["kind"] == "quote" for problem in item["problems"])])
               and any(_from_ocr(path, page) for page in dict.fromkeys(int(re.match(r"\d+", str(page)).group()) for page in refused)) else {}),
            "limitation": "Compares words and numbers with the PDF's text layer. It does not judge whether the source supports the claim; "
                          "for the place_only ones not even a quote was compared, "
                          "and a page label it cannot find is not reported."}


def register(commands) -> None:
    cite = commands.add_parser("cite", help="Check that a quote, its page label and its figure number match the PDF page they name")
    cite.add_argument("input")
    cite.add_argument("--page", help="Page of the file, counted from 1, or a range such as 147-149")
    cite.add_argument("--section", help="Section number, such as 7.5.1.2.1: compared with the bookmarks, and enough without --page")
    cite.add_argument("--quote", help="Text copied word for word; ... leaves text out")
    cite.add_argument("--printed", help="The page number printed on that page")
    cite.add_argument("--figure", help="Figure number, or \"Table 3\"")
    cite.add_argument("--field", metavar="NAMES", help="Field names that must stand on the cited pages, separated by commas; tells which page defines them")
    cite.add_argument("--list", metavar="FILE", help="JSON list of {page, section, quote, printed, figure, fields, document}; only problems are printed")
    cite.add_argument("--conditions", action="store_true", help="Also print the sentences around each quote that limit it (if, unless, only, permitted, ...), to compare with your own text")
    cite.set_defaults(func=run)

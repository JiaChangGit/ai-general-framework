"""Read a long specification by its own structure: the section tree in its bookmarks and the ruling lines of its tables.

Round 6 compared ways to keep a bit field next to its bit number on 27 fields of two NVMe specifications. Converters that
turn the page into Markdown got 15 of 27 and 10 of 14. Taking the cell from the lines drawn on the page got all 27, with
no OCR and no model. It needs a PDF with a text layer and drawn table lines."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import re

from .common import AgfError

THIN = 2.0  # points; a ruling line is drawn as a line or as a very flat rectangle
DOUBLE = 8.0  # points; an inner table may stick out of its cell by this much, so lines this close are one border
RAISED = 4.0  # points; a footnote mark sits this much above its line at most


class NoReader(AgfError):
    pass


def _pdfminer():
    try:
        from pdfminer import high_level, layout, pdfdocument, pdfpage, pdfparser, pdftypes
    except ImportError as exc:
        raise NoReader("This needs the optional pdfminer.six (MIT); it is not here, and nothing was installed") from exc
    return high_level, layout, pdfdocument, pdfpage, pdfparser, pdftypes


# ---- the section tree ---------------------------------------------------------------------------------------------

def sections(path: Path) -> list[dict]:
    """Every bookmark in order: level, title, the page it starts on and the page the next one of its level or above starts on."""
    _, _, pdfdocument, pdfpage, pdfparser, pdftypes = _pdfminer()
    with path.open("rb") as stream:
        document = pdfdocument.PDFDocument(pdfparser.PDFParser(stream))
        numbers = {page.pageid: index for index, page in enumerate(pdfpage.PDFPage.create_pages(document), 1)}

        def page_of(target):
            target = pdftypes.resolve1(target)
            if isinstance(target, (bytes, str)) or type(target).__name__ == "PSLiteral":
                name = target if isinstance(target, (bytes, str)) else target.name
                try:
                    target = pdftypes.resolve1(document.get_dest(name))
                except Exception:  # a bookmark may name a place that does not exist
                    return None
            if isinstance(target, dict):
                target = pdftypes.resolve1(target.get("D"))
            return numbers.get(getattr(target[0], "objid", None)) if isinstance(target, list) and target else None

        try:
            entries = [(level, re.sub(r"^Section (?=(?:[A-Z]\.)?\d)", "", re.sub(r"\s+", " ", title).strip()), page_of(dest if dest is not None else (pdftypes.resolve1(action) or {}).get("D")))
                       for level, title, dest, action, _ in document.get_outlines()]
        except pdfdocument.PDFNoOutlines:
            return []
        total = len(numbers)
    result = [{"level": level, "title": title, "page": page, "end": total} for level, title, page in entries if page]
    for index, item in enumerate(result):
        following = next((other["page"] for other in result[index + 1:] if other["level"] <= item["level"]), None)
        if following:
            item["end"] = max(item["page"], following)  # the next section may start halfway down the same page
    return result


def _key(text: str) -> str:
    return re.sub(r"\W+", "", text).lower()


def _heading(line: str, title: str) -> bool:
    """A heading's number is often missing from the text layer, so the words are enough."""
    words = _key(re.sub(r"^(?:[A-Z]\.)?[\d.]+\s+", "", title))
    return bool(words) and _key(re.sub(r"^\s*(?:[A-Z]\.)?[\d.]+\s+", "", line)) == words


def cut(pages: list[str], start: str, stop: str | None) -> str:
    """The text between two headings."""
    lines = [line for page in pages for line in page.splitlines()]
    first = next((number for number, line in enumerate(lines) if _heading(line, start)), None)
    if first is None:
        return "\n".join(lines)  # not found as one line: whole pages are better than nothing
    last = next((number for number in range(first + 1, len(lines)) if stop and _heading(lines[number], stop)), len(lines))
    return "\n".join(lines[first:last])


# ---- tables by their ruling lines ---------------------------------------------------------------------------------

def merge(segments: list[tuple]) -> list[tuple]:
    """Join touching pieces of one line: (from, to, position). Cells are often drawn one border at a time."""
    by: dict = defaultdict(list)
    for low, high, at in segments:
        by[round(at)].append((low, high))
    joined = []
    for at, pieces in by.items():
        pieces.sort()
        low, high = pieces[0]
        for a, b in pieces[1:]:
            if a <= high + 3:
                high = max(high, b)
            else:
                joined.append((low, high, at))
                low, high = a, b
        joined.append((low, high, at))
    return joined


def text_of(chars: list[tuple]) -> str:
    """Characters (x0, y0, x1, y1, text) as lines of text, top to bottom. The same character drawn twice counts once."""
    rows: dict = defaultdict(dict)
    for x0, y0, x1, y1, text in chars:
        rows[round((y0 + y1) / 2)].setdefault((round(x0), text), (x0, x1, text))
    lines: list[list] = []
    for y in sorted(rows, reverse=True):
        if lines and lines[-1][0] - y <= RAISED:
            # A footnote mark comes first but stands above its line: measure the next distance from the line itself.
            lines[-1][0] = y if len(rows[y]) > len(lines[-1][1]) else lines[-1][0]
            lines[-1][1].update(rows[y])
        else:
            lines.append([y, dict(rows[y])])
    out = []
    for _, row in lines:
        line, end = "", None
        for x0, x1, text in sorted(row.values()):
            if end is not None and x0 - end > 1.5 and not line.endswith(" ") and text != " ":
                line += " "
            line, end = line + text, x1
        out.append(re.sub(r"\s+", " ", line).strip())
    return "\n".join(line for line in out if line)


def cells(chars: list[tuple], horizontal: list[tuple], vertical: list[tuple]) -> list[dict]:
    """The smallest ruled box around each character, with the text in it. A table inside a cell gets boxes of its own."""
    horizontal, vertical = merge(horizontal), merge(vertical)
    boxes: dict = defaultdict(list)
    for char in chars:
        x, y = (char[0] + char[2]) / 2, (char[1] + char[3]) / 2
        borders: list[list] = []
        for at in sorted(at for low, high, at in vertical if low - 1 <= y <= high + 1):
            if borders and at - borders[-1][1] <= DOUBLE:
                borders[-1][1] = at
            else:
                borders.append([at, at])
        left = next((last for first, last in reversed(borders) if last <= x), None)
        right = next((first for first, last in borders if last > x), None)
        if (left is None) != (right is None):
            # A table drawn without its side borders ends where the lines above and below it end.
            over = min((line for line in horizontal if line[0] <= x <= line[1] and line[2] > y), key=lambda line: line[2], default=None)
            under = max((line for line in horizontal if line[0] <= x <= line[1] and line[2] <= y), key=lambda line: line[2], default=None)
            side = left if right is None else right
            # The one border there is must reach both lines; underlined links are short lines above each other as well.
            if over and under and abs(over[0] - under[0]) <= 3 and abs(over[1] - under[1]) <= 3 and over[0] < side < over[1] and any(
                    abs(at - side) <= DOUBLE and low <= under[2] + 3 and high >= over[2] - 3 for low, high, at in vertical):
                left, right = over[0] if left is None else left, over[1] if right is None else right
        if left is None or right is None or right <= left:
            continue
        # only a line as wide as the cell bounds it: a narrower one belongs to a table inside the cell
        across = [at for low, high, at in horizontal if low <= left + 3 and high >= right - 3]
        top, bottom = min((at for at in across if at > y), default=None), max((at for at in across if at <= y), default=None)
        boxes[left, right, top, bottom].append(char)
    found = [{"left": left, "right": right, "top": 10**6 if top is None else top, "bottom": -10**6 if bottom is None else bottom, "text": text, "full": _full(inside, right)}
             for (left, right, top, bottom), inside in boxes.items() if (text := text_of(inside))]
    return sorted(found, key=lambda cell: (-cell["top"], cell["left"], -cell["bottom"]))


def _full(chars: list[tuple], right: float) -> bool:
    """Whether the first line of a cell reaches its border, so that not one character more had room there."""
    ink = [char for char in chars if char[4].strip()]
    top = max((char[1] + char[3]) / 2 for char in ink) if ink else 0
    first = [char for char in ink if (char[1] + char[3]) / 2 > top - 2]
    return bool(first) and right - max(char[2] for char in first) < 2.2 * max(char[2] - char[0] for char in first)


def _joined(text: str, full: bool) -> str:
    """A cell's lines as one. A narrow cell breaks a long range inside a number: "1801:180", "0". Those two parts are joined only
    when the first line fills the cell and the result is a range of equally long numbers, the higher first. "31:1", "0" may be two fields."""
    parts = (re.fullmatch(r"(\d+):(\d+)\n(\d+)", text) if full else None) or re.fullmatch(r"(\d+):()\s+(\d+)", text)
    if parts and len(parts[1]) == len(parts[2] + parts[3]) >= 3 and int(parts[1]) > int(parts[2] + parts[3]):
        return f"{parts[1]}:{parts[2]}{parts[3]}"
    return text.replace("\n", " ")


def rows(found: list[dict]) -> list[dict]:
    """The last cell of every row, with the cells left of it as its path. A row of a table inside a cell also carries the
    path of that outer cell: "331:328 > O > O > R > 29". A dash stands for an empty cell."""
    def around(cell: dict, other: dict) -> bool:
        return other is not cell and other["bottom"] - 1 <= (cell["top"] + cell["bottom"]) / 2 <= other["top"] + 1

    def before(cell: dict) -> tuple[dict | None, bool]:
        """The nearest cell to the left, and whether an empty cell lies between. For the first cell of an inner table it is
        the cell left of the one the table lies in."""
        left = [other for other in found if around(cell, other) and other["right"] <= cell["left"]]
        # a cell beside a whole inner table belongs to the outer row, not to the inner row at its middle
        left = [other for other in left if other["top"] >= cell["top"] - 1 and other["bottom"] <= cell["bottom"] + 1] or left
        if not left:
            return None, False
        nearest = max(left, key=lambda other: (other["right"], other["bottom"] - other["top"]))
        inside = any(around(cell, other) and nearest["right"] <= other["left"] < cell["left"] and other["right"] > cell["right"] - DOUBLE for other in found)
        return nearest, cell["left"] - nearest["right"] > DOUBLE and not inside

    ahead = {id(cell): before(cell) for cell in found}
    parts = {id(seen) for seen, _ in ahead.values() if seen is not None}
    result = []
    for cell in found:
        if id(cell) in parts:
            continue  # it is part of another cell's path
        path, seen = [], cell
        while len(path) < 12:
            seen, gap = ahead[id(seen)]
            if seen is None:
                break
            path[:0] = [_joined(seen["text"], seen["full"])] + ["-"] * gap
        result.append({"path": path, "text": _joined(cell["text"], cell["full"])})
    return result


def read_pages(path: Path, pages: list[int]):
    """For each page number: its characters and ruling lines."""
    high_level, layout, *_ = _pdfminer()

    def walk(item):
        if isinstance(item, layout.LTContainer):
            for child in item:
                yield from walk(child)
        else:
            yield item

    for number, page in zip(sorted(pages), high_level.extract_pages(str(path), page_numbers=[page - 1 for page in sorted(pages)], laparams=None)):
        chars, horizontal, vertical = [], [], []
        for item in walk(page):
            if isinstance(item, layout.LTChar):
                chars.append((item.x0, item.y0, item.x1, item.y1, item.get_text()))
            elif isinstance(item, (layout.LTLine, layout.LTRect, layout.LTCurve)):
                width, height = item.x1 - item.x0, item.y1 - item.y0
                if height <= THIN < width:
                    horizontal.append((item.x0, item.x1, (item.y0 + item.y1) / 2))
                elif width <= THIN < height:
                    vertical.append((item.y0, item.y1, (item.x0 + item.x1) / 2))
                elif min(width, height) > THIN and isinstance(item, layout.LTRect) and item.stroke:  # a box drawn as one shape, not a shaded background
                    horizontal += [(item.x0, item.x1, item.y0), (item.x0, item.x1, item.y1)]
                    vertical += [(item.y0, item.y1, item.x0), (item.y0, item.y1, item.x1)]
        yield number, chars, horizontal, vertical


# ---- commands -----------------------------------------------------------------------------------------------------

def _pdf(value: str) -> Path:
    path = Path(value).resolve()
    if path.suffix.lower() != ".pdf" or not path.is_file():
        raise AgfError(f"Not a local PDF: {path}")
    return path


def _pages(value: str, total: int | None = None) -> list[int]:
    found = re.fullmatch(r"(\d+)(?:-(\d+))?", value.strip())
    first, last = (int(found.group(1)), int(found.group(2) or found.group(1))) if found else (0, 0)
    if not 1 <= first <= last or last - first > 60:
        raise AgfError(f"--pages takes one page or a range of at most 60, such as 208 or 208-209, not {value!r}")
    return list(range(first, last + 1))


def _unavailable(exc: NoReader) -> dict:
    return {"status": "UNAVAILABLE", "detail": str(exc), "_exit_code": 3}


AROUND, MOST = 40, 0.7  # pages read on each side of a section, and the share of them a running header stands on: a table's heading row
# repeats over dozens of pages too. Same text as from the whole file for all 1,341 sections of PCIe 6.0 and 1,032 of NVMe 2.4 (2026-12-22).


def without_headers(pages: list[str], share: float = 0.2) -> list[str]:
    """Pages without the running header and the page number."""
    edges: dict = defaultdict(int)
    for page in pages:
        lines = [re.sub(r"\s+", " ", line).strip() for line in page.splitlines() if line.strip()]
        for line in {*lines[:2], *lines[-2:]}:
            edges[line] += 1
    running = {line for line, count in edges.items() if count > max(5, int(len(pages) * share))}

    def kept(page: str) -> str:
        lines = [line for line in page.splitlines() if line.strip()]
        return "\n".join(line for number, line in enumerate(lines) if not (
            re.sub(r"\s+", " ", line).strip() in running or (number < 2 or number >= len(lines) - 2) and re.fullmatch(r"\s*(?:\d{1,5}|[ivxlc]+)\s*", line)))

    return [kept(page) for page in pages]


def _where(page: int, printed: str | None) -> str:
    """The page of the file, and the number printed on it when that is another one: citations need the printed one."""
    return f"(p. {page}, printed {printed})" if printed and printed != str(page) else f"(p. {page})"


def _printed(path: Path, pages: list[int]) -> dict[int, str | None]:
    """The numbers printed on these pages; nothing when no reader is here, because the outline is still right without them."""
    from .citations import _label
    from .sources import _open_pdf
    try:
        encrypted, _, read = _open_pdf(path)
        return {} if encrypted else dict(zip(pages, map(_label, read(pages))))
    except AgfError:
        return {}


def outline(args) -> dict:
    from .citations import _label, _readings
    path = _pdf(args.input)
    try:
        tree = sections(path)
    except NoReader as exc:
        return _unavailable(exc)
    if not tree:
        return {"status": "NO_OUTLINE", "detail": "This PDF has no bookmarks; use source excerpt --query", "_exit_code": 1}
    if args.section:
        index = next((number for number, item in enumerate(tree) if item["title"].lower().startswith(args.section.lower())
                      and not item["title"][len(args.section):][:1].isalnum() and not re.match(r"\.\d", item["title"][len(args.section):])), None)
        if index is None:
            raise AgfError(f"No section starts with {args.section!r}")
        item = tree[index]
        first, last = max(1, item["page"] - AROUND), item["end"] + AROUND  # the whole of a 1,900-page file took 3 seconds
        pages = _readings(path, ("-layout",), first, last)[0]
        if len(pages) <= item["page"] - first:
            raise AgfError(f"The bookmark {item['title']!r} points to page {item['page']}, and the file ends before it")
        whole = first == 1 and len(pages) < last
        label = lambda page: _label(pages[min(page - first, len(pages) - 1)])  # noqa: E731
        following = next((other["title"] for other in tree[index + 1:] if other["level"] <= item["level"]), None)
        text = cut(without_headers(pages, 0.2 if whole else MOST)[item["page"] - first:item["end"] - first + 1], item["title"], following)
        text = re.sub(r"[ \t]{2,}", "  ", re.sub(r"\n\s*\n+", "\n", text))
        size = len(text)
        inner = [f"{other['title']} {_where(other['page'], label(other['page']))}" for other in tree[index + 1:] if item["page"] <= other["page"] <= item["end"]
                 and other["level"] > item["level"] and (following is None or tree.index(other) < next(n for n, o in enumerate(tree) if n > index and o["title"] == following))]
        return {"status": "SECTION", "title": item["title"], "pages": [item["page"], item["end"]],
                "printed": [label(item["page"]), label(item["end"])], "inside": inner,
                "text": text[args.start:args.start + args.max_chars], "characters": size, "cut_at": args.start + args.max_chars if size > args.start + args.max_chars else None}
    wanted = re.compile(args.find, re.IGNORECASE) if args.find else None
    chosen = [item for item in tree if (wanted.search(item["title"]) if wanted else item["level"] <= args.level)]
    shown = chosen[:args.limit]
    printed = _printed(path, sorted({item["page"] for item in shown}))
    return {"status": "OUTLINE", "sections": len(tree), "shown": len(shown),
            "tree": [f"{'  ' * (item['level'] - 1)}{item['title']} {_where(item['page'], printed.get(item['page']))}" for item in shown]}


def lead(text: str, figure: str, titles: list[str] | tuple = (), longest: int = 1500) -> str:
    """The paragraphs between the section heading and a figure's caption. Conditions for the whole table stand there and
    nowhere in its rows: one base specification says before the SMART table, and only there, that nothing in it is
    specific to a namespace. `titles` are the bookmarks of these pages: "6 Overview" looks like any other line without them."""
    lines = text.splitlines()
    caption = next((n for n, line in enumerate(lines) if re.match(rf"\s*(?:§\s*)?(?i:figure|fig\.?|table|圖|表)\s*{re.escape(figure)}\s*(?:[:：.§]|[A-Z\u3400-\u9fff])", line)), None)
    if not caption:
        return ""
    start = max((n for n, line in enumerate(lines[:caption]) if re.match(r"\s*(?:[A-Z]\.)?\d+(?:\.\d+)+\.?\s+\S|\s*(?i:figure|table)\s+\d+\s*:", line)
                 or any(_heading(line, title) for title in titles)), default=0)
    return re.sub(r"[ \t]+", " ", "\n".join(line.strip() for line in lines[start:caption] if line.strip()))[-longest:]


def _first_row(found: list[dict]) -> list[str]:
    """The cells of a page's first row of two or more cells, as a continued table repeats them."""
    for cell in found:
        row = [other for other in found if abs(other["top"] - cell["top"]) <= 1 and abs(other["bottom"] - cell["bottom"]) <= 1]
        if len(row) > 1:
            return [_key(other["text"]) for other in sorted(row, key=lambda other: other["left"])]
    return []


def _continued(path: Path, page: int, texts: list[str], most: int = 30) -> list[int]:
    """The pages after a caption on which the same table runs on: they repeat its heading row and carry no new caption
    above it. Some publishers print the caption only once."""
    heading, more = None, []
    for number, chars, horizontal, vertical in read_pages(path, list(range(page, min(page + most, len(texts)) + 1))):
        found = cells(chars, horizontal, vertical)
        if number == page:
            rows_here = {tuple(_first_row(found[start:])) for start in range(len(found))} - {()}
            heading = rows_here
            continue
        first = _first_row(found)
        above = next((line for line in texts[number - 1].splitlines() if re.match(r"\s*(?:§\s*)?(?i:table|figure|表|圖)\s*[\dA-Z][\d.-]*\s*(?:[:：§]|\s[A-Z\u3400-\u9fff])", line)
                      or first and _key(line).startswith(first[0])), "")
        if not first or tuple(first) not in heading or not _key(above).startswith(first[0]):
            break
        more.append(number)
    return more


def table(args) -> dict:
    path, before = _pdf(args.input), ""
    try:
        if args.pages:
            pages = _pages(args.pages)
        elif args.figure:
            from .citations import FIGURE, _captions, _figure, _readings
            readings = _readings(path)
            kind, name, label = _figure(args.figure) or (FIGURE, "Figure", str(args.figure))
            pages = _captions(readings, kind, label)
            if not pages:
                raise AgfError(f"No caption for {name} {label} was found")
            pages += _continued(path, pages[-1], readings[0])
            # The table often starts at the top of a page and its introduction ends on the page before.
            first = pages[0]
            titles = [item["title"] for item in sections(path) if first - 1 <= item["page"] <= first]
            before = lead("\n".join(without_headers(readings[0])[max(first - 2, 0):first]), label, titles)
        else:
            raise AgfError("Give --pages or --figure")
        found = []
        for number, chars, horizontal, vertical in read_pages(path, pages):
            for row in rows(cells(chars, horizontal, vertical)):
                found.append({"page": number, **row})
    except NoReader as exc:
        return _unavailable(exc)
    total = len(found)
    if args.field:
        names = [name.strip() for name in args.field.split(",")]
        # "Capability Supported (CSUPP): ..." in one family of specifications, "Memory Space Enable - ..." in another
        found = [row for row in found if any(re.search(rf"\({re.escape(name)}\)|^{re.escape(name)}(?: -|\s*[:–—])", cell) for name in names for cell in [*row["path"], row["text"]])]

    def short(text: str) -> str:
        return text[:args.width] + ("…" if len(text) > args.width else "")

    lines = [f"p. {row['page']} | {' > '.join(map(short, row['path']))} | {short(row['text'])}" for row in found]
    if not total:
        return {"status": "NO_TABLE", "pages": pages, "detail": "No ruled table on these pages; look at the page itself", "_exit_code": 1}
    return {"status": "TABLE", "pages": pages, **({"before": before} if before else {}), "rows": total, "shown": len(lines), "table": lines,
            "limitation": "Reads drawn table lines. A table without lines, or a scanned page, gives nothing or the wrong cells; check a value that matters on the page."}


def register(commands) -> None:
    item = commands.add_parser("outline", help="The section tree of a PDF from its bookmarks, or the text of one section")
    item.add_argument("input")
    item.add_argument("--level", type=int, default=2, help="Show headings down to this level")
    item.add_argument("--find", help="Show headings that match this expression, at any level")
    item.add_argument("--section", metavar="START", help="Print the text of the section whose title starts with this, such as 8.1.27.4")
    item.add_argument("--start", type=int, default=0, help="With --section: skip this many characters")
    item.add_argument("--max-chars", type=int, default=12000)
    item.add_argument("--limit", type=int, default=120)
    item.set_defaults(func=outline)
    item = commands.add_parser("table", help="Rows of a ruled table, each with the cells left of it (bit numbers stay with their field)")
    item.add_argument("input")
    item.add_argument("--pages", help="Page of the file, counted from 1, or a range such as 208-209")
    item.add_argument("--figure", help="Every page that carries this caption, and the pages its table runs on to: 217, or \"Table 7-4\"")
    item.add_argument("--field", help="Only rows that define these fields, such as SES,PI or \"Memory Space Enable\"")
    item.add_argument("--width", type=int, default=400, help="Longest text shown for a row")
    item.set_defaults(func=table)

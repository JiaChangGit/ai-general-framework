"""Turn one text file into a teaching page: situation, numbered drawings, sections with their sources, questions.

Drawings stay text (boxes and lines on a small grid), so a chapter can be reviewed and changed like any other text. Nearly
every mistake in such a drawing is geometric: a text wider than its box, a line through a word, two labels on top of each
other. `layout` finds those by arithmetic, before anyone looks at a screenshot.

The format is described in docs/teaching-page.md. Standard library only."""

from __future__ import annotations

import html
import json
from pathlib import Path
import re
import shlex

from .common import AgfError, json_text, write_text

E = html.escape
CJK = "\u3400-\u9fff"
WIDE = re.compile("[\u1100-\u115f\u2e80-\ua4cf\uac00-\ud7a3\uf900-\ufaff\ufe30-\ufe6f\uff00-\uff60\uffe0-\uffe6\u2018-\u201d\u2026]")
ROW = 20  # units between the lines of one text in a drawing
SIZES = {"": 14, "strong": 15, "small": 12}
WORDS = {
    "zh": {"before": "", "story": "情境", "confuse": "容易搞混", "check": "檢查自己", "next": "接下來", "contents": "本頁內容", "sources": "想看原文",
           "assume": "容易以為", "fact": "其實", "theme": "切換明暗", "scroll": "可橫向捲動", "pages": "（{} 頁）", "colon": "：", "comma": "，"},
    "en": {"before": "", "story": "The situation", "confuse": "Easily confused", "check": "Check yourself", "next": "Next", "contents": "On this page",
           "sources": "Where to read it", "assume": "People assume", "fact": "What is true", "theme": "Light or dark", "scroll": "Scrollable", "pages": " (p. {})",
           "colon": ": ", "comma": ", "}}
PAIRS = ("confuse", "check")  # blocks of two cells per line
SOURCE = re.compile(r"([A-Za-z]\w*)(?: §(\S+))?(?: ([FT])([0-9A-Z][0-9A-Z.-]*))? (\d+)(?:-(\d+))?")
COLOURS = {"paper": ("#f6f7f7", "#14191d"), "surface": ("#ffffff", "#1c2329"), "ink": ("#1d2a33", "#e6ecf0"), "muted": ("#51626e", "#aebcc6"),
           "line": ("#cdd6db", "#3e4d57"), "accent": ("#145f9d", "#81bdf0"), "soft": ("#eaf2f9", "#1b354b")}


class PageError(AgfError):
    def __init__(self, line: int, message: str):
        super().__init__(f"line {line}: {message}")
        self.line, self.message = line, message


# ---- the file -----------------------------------------------------------------------------------------------------

def settings(path: Path | None) -> dict:
    """The series file: what all pages of one series share. Every key is optional."""
    found = json.loads(path.read_text(encoding="utf-8-sig")) if path else {}
    known = {"lang", "edition", "sources", "links", "labels", "editions", "require", "limits", "avoid", "colours", "noindex"}
    if not isinstance(found, dict) or set(found) - known:
        raise AgfError(f"{path}: a series file is an object with these keys: {', '.join(sorted(known))}")
    lang = found.get("lang", "zh")
    if lang not in WORDS:
        raise AgfError(f"lang is one of {', '.join(WORDS)}, not {lang!r}")
    colours = {name: tuple(found.get("colours", {}).get(name, pair)) for name, pair in COLOURS.items()}
    if set(found.get("colours", {})) - set(COLOURS) or any(len(pair) != 2 or not all(re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in pair) for pair in colours.values()):
        raise AgfError(f"colours takes {', '.join(COLOURS)}, each as two values such as [\"#145f9d\", \"#81bdf0\"], light and dark")
    return {"edition": "", "sources": {}, "links": {}, "editions": {}, "require": [], "limits": {}, "avoid": {}, "noindex": False, **found,
            "lang": lang, "labels": {**WORDS[lang], **found.get("labels", {})}, "colours": colours}


def _source(text: str, line: int, series: dict) -> dict:
    place, *rest = (cell.strip() for cell in text.split(" | "))
    match = SOURCE.fullmatch(place)
    if not match or not rest:
        raise PageError(line, f"a source line reads \"@ B §7.5.1 T7-4 918-919 | what to look for | words on that page\", not {text!r}")
    name, section, kind, number, start, end = match.groups()
    if name not in series["sources"]:
        raise PageError(line, f"source {name} is not in the series file")
    if end and int(end) < int(start):
        raise PageError(line, f"pages {start}-{end} run backwards")
    return {"line": line, "source": name, "section": section or "", "figure": f"{'Figure' if kind == 'F' else 'Table'} {number}" if kind else "",
            "pages": (int(start), int(end or start)), "look": rest[0], "words": " | ".join(rest[1:])}


def load(text: str, series: dict) -> dict:
    """The page's header, blocks and sections in the order they were written, each with the number of its first line."""
    head, blocks, fence = {}, [], False
    for number, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        if "\ufffd" in line:
            raise PageError(number, "a character is broken (U+FFFD); write it again")
        if line.startswith("```"):
            fence = not fence
        mark = None if fence else re.match(r"(---|===) (.+)", line)
        if mark:
            blocks.append({"kind": "block" if mark[1] == "---" else "section", "name": mark[2].strip(), "line": number + 1, "lines": [], "at": number})
        elif blocks:
            if blocks[-1]["kind"] == "block" and not fence and line.startswith("@ ") and line[2:].split(" ")[0] in series["sources"]:
                raise PageError(number, f"a source line belongs to a section (=== title); under --- {blocks[-1]['name']} it would be printed as text")
            blocks[-1]["lines"].append(line)
        elif line.strip():
            name, colon, value = line.partition(": ")
            if not colon:
                raise PageError(number, f"the header takes \"name: value\" lines, not {line!r}")
            head[name.strip()] = value.strip()
    if fence:
        raise PageError(number, "a ``` block is not closed")
    if "title" not in head:
        raise PageError(1, "the header needs a title")
    page = {"head": head, "body": [], "editions": {}}
    known = {*("before", "story", "next"), *PAIRS, *(set(series["labels"]) - set(WORDS["zh"]))}
    for block in blocks:
        name = block["name"]
        if block["kind"] == "section":
            block["sources"], kept = [], []
            for offset, line in enumerate(block["lines"]):
                if line.startswith("@ "):
                    block["sources"].append(_source(line[2:], block["line"] + offset, series))
                    line = ""
                kept.append(line)
            block["lines"] = kept
        elif name in PAIRS:
            block["pairs"] = [(block["line"] + offset, [cell.strip() for cell in line.split(" | ")]) for offset, line in enumerate(block["lines"]) if line.strip()]
            wrong = next((line for line, cells in block["pairs"] if len(cells) != 2), None)
            if wrong:
                raise PageError(wrong, f"every line of {name} takes two cells with \" | \" between them")
        elif name in series["editions"]:
            page["editions"][name] = block
            continue
        elif name not in known:
            raise PageError(block["at"], f"unknown block {name!r}; known: {', '.join(sorted(known | set(series['editions'])))}")
        page["body"].append(block)
    written = {block["name"] for block in page["body"] if block["kind"] == "block"} | set(page["editions"])
    if missing := [name for name in series["require"] if name not in written]:
        raise PageError(1, f"missing: {', '.join(missing)}")
    return page


# ---- drawings -----------------------------------------------------------------------------------------------------

def _drawing(header: str, body: list[str], line: int) -> dict:
    """`draw WIDTH HEIGHT | ALT TEXT` and its commands, as shapes."""
    size, bar, alt = header.partition("|")
    found = re.fullmatch(r"\s*(\d+)\s+(\d+)\s*", size)
    if not found or not alt.strip():
        raise PageError(line, "a drawing starts with ```draw WIDTH HEIGHT | what it shows")
    shape = {"width": int(found[1]), "height": int(found[2]), "alt": alt.strip(), "caption": "", "boxes": [], "lines": [], "texts": []}
    for number, text in enumerate(body, line + 1):
        if not text.strip():
            continue
        if text.startswith("caption "):
            shape["caption"] = text[8:].strip()
            continue
        try:
            lexer = shlex.shlex(text, posix=True)
            lexer.whitespace_split, lexer.escape, lexer.commenters, lexer.quotes = True, "", "", '"'
            kind, *args = list(lexer)
            if kind == "box":
                _, x, y, w, h, label, *style = args
                x, y, w, h = map(float, (x, y, w, h))
                _styles(style, ("soft", "accent", "dash", "over"))
                if w <= 0 or h <= 0:
                    raise ValueError("a box takes X Y WIDTH HEIGHT, and both sizes are more than 0")
                shape["boxes"].append({"at": (x, y, x + w, y + h), "text": label, "style": style, "line": number})
                if label:
                    rows = label.split("\\n")
                    shape["texts"].append({"x": x + w / 2, "y": y + h / 2 - (len(rows) - 1) * ROW / 2 + 5, "rows": rows, "anchor": "middle", "tone": "", "line": number,
                                           "box": len(shape["boxes"]) - 1})
            elif kind == "line":
                points = [float(value) for value in args if re.fullmatch(r"-?\d+(?:\.\d+)?", value)]
                style = args[len(points):]
                _styles(style, ("arrow", "both", "dash", "accent", "muted"))
                if len(points) < 4 or len(points) % 2:
                    raise ValueError("a line takes two or more points")
                shape["lines"].append({"points": list(zip(points[::2], points[1::2])), "style": style, "line": number})
            elif kind == "text":
                x, y, label, *style = args
                _styles(style, ("start", "middle", "end", "muted", "strong", "accent", "small"))
                shape["texts"].append({"x": float(x), "y": float(y), "rows": label.split("\\n"), "anchor": next((s for s in style if s in ("start", "middle", "end")), "start"),
                                       "tone": " ".join(s for s in style if s in ("muted", "strong", "accent", "small")), "line": number, "box": None})
            else:
                raise ValueError("a drawing knows box, line, text and caption")
        except ValueError as exc:
            raise PageError(number, f"cannot read {text!r}: {exc}") from exc
    return shape


def _styles(given: list[str], known: tuple) -> None:
    if unknown := [name for name in given if name not in known]:
        raise ValueError(f"unknown style {unknown[0]!r}; known: {', '.join(known)}")


def _width(text: str, size: float) -> float:
    """About how wide a line of text is. Fonts differ by a few percent, so the checks leave room."""
    return size * sum(1 if WIDE.match(c) else .3 if c in " .,:;'|!()[]ijlIt" else .68 if c.isupper() or c in "mw%@" else .56 for c in text)


def _area(text: dict, lang: str) -> tuple:
    size = max((SIZES[tone] for tone in text["tone"].split() if tone in SIZES), default=14)
    size = 12 if "small" in text["tone"].split() else size
    width = max(_width(spaced(row, lang), size) for row in text["rows"])
    left = text["x"] - {"start": 0, "middle": width / 2, "end": width}[text["anchor"]]
    return left, text["y"] - .8 * size, left + width, text["y"] + ROW * (len(text["rows"]) - 1) + .2 * size


def _shared(a: tuple, b: tuple) -> tuple[float, float]:
    """How far two areas reach into each other, across and down; not positive means they do not."""
    return min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])


def _inside(a: tuple, b: tuple, slack: float = 1) -> bool:
    return a[0] >= b[0] - slack and a[1] >= b[1] - slack and a[2] <= b[2] + slack and a[3] <= b[3] + slack


def _crosses(start: tuple, end: tuple, area: tuple) -> bool:
    """Whether the segment has a piece inside the area (Liang and Barsky's clipping)."""
    low, high = 0.0, 1.0
    for axis in (0, 1):
        step = end[axis] - start[axis]
        for near, sign in ((area[axis], -1), (area[axis + 2], 1)):
            p, q = sign * step, sign * (near - start[axis])
            if p == 0:
                if q <= 0:
                    return False
            elif p < 0:
                low = max(low, q / p)
            else:
                high = min(high, q / p)
    return high - low > 1e-6


def layout(shape: dict, lang: str = "zh") -> list[tuple[int, str]]:
    """What would look wrong in a drawing: (line, message). Distances are in the drawing's own units."""
    problems, canvas = [], (0, 0, shape["width"], shape["height"])
    say = lambda line, message: problems.append((line, message))
    named = lambda text: "「" + "".join(text["rows"])[:24] + "」"
    areas = [_area(text, lang) for text in shape["texts"]]
    for text, area in zip(shape["texts"], areas):
        if text["box"] is not None:
            box = shape["boxes"][text["box"]]["at"]
            wide, high = area[2] - area[0], ROW * (len(text["rows"]) - 1) + 14
            if wide > box[2] - box[0] - 6:
                say(text["line"], f"{named(text)} is about {wide:.0f} wide and its box {box[2] - box[0]:.0f}")
            if high > box[3] - box[1] - 4:
                say(text["line"], f"{named(text)} needs about {high:.0f} of height and its box has {box[3] - box[1]:.0f}")
        elif not _inside(area, canvas):
            say(text["line"], f"{named(text)} runs out of the drawing: it reaches {area[2]:.0f},{area[3]:.0f} of {shape['width']},{shape['height']}")
    for box in shape["boxes"]:
        if not _inside(box["at"], canvas):
            say(box["line"], "the box runs out of the drawing")
    for line in shape["lines"]:
        if any(not _inside((*point, *point), canvas) for point in line["points"]):
            say(line["line"], "the line runs out of the drawing")
        tips = line["points"][-1:] * bool({"arrow", "both"} & set(line["style"])) + line["points"][:1] * ("both" in line["style"])
        cover = next((box for box in shape["boxes"] if box["line"] > line["line"] and any(_inside((*tip, *tip), box["at"], -2) for tip in tips)), None)
        if cover:
            say(line["line"], f"the arrow's tip is hidden under the box in line {cover['line']}; write the line after that box")
    for n, (text, area) in enumerate(zip(shape["texts"], areas)):
        for other, there in zip(shape["texts"][n + 1:], areas[n + 1:]):
            across, down = _shared(area, there)
            if across > 3 and down > 3:
                say(other["line"], f"{named(other)} lies on {named(text)}")
        if text["box"] is None:
            for box in shape["boxes"]:
                across, down = _shared(area, box["at"])
                if across > 3 and down > 3 and not _inside(area, box["at"], 3):
                    say(text["line"], f"{named(text)} crosses the edge of the box in line {box['line']}")
        core = (area[0] + 2, area[1] + 2, area[2] - 2, area[3] - 2)
        for line in shape["lines"]:
            covered = text["box"] is not None and shape["boxes"][text["box"]]["line"] > line["line"]  # a box drawn later hides the line
            if not covered and any(_crosses(a, b, core) for a, b in zip(line["points"], line["points"][1:])):
                say(line["line"], f"the line runs through {named(text)}")
    for n, box in enumerate(shape["boxes"]):
        for other in shape["boxes"][n + 1:]:
            if "over" in other["style"]:  # the writer says that it overlaps on purpose
                continue
            across, down = _shared(box["at"], other["at"])
            if across > 2 and down > 2 and not _inside(box["at"], other["at"]) and not _inside(other["at"], box["at"]):
                say(other["line"], f"the box overlaps the one in line {box['line']}")
    return problems


def _text(text: dict, lang: str) -> str:
    spans = "".join(f'<tspan x="{text["x"]:g}" dy="{ROW if n else 0}">{E(spaced(row, lang))}</tspan>' for n, row in enumerate(text["rows"]))
    tone = "".join(f" ap-{name}" for name in text["tone"].split())
    return f'<text x="{text["x"]:g}" y="{text["y"]:g}" text-anchor="{text["anchor"]}" class="ap-text{tone}">{spans}</text>'


def _svg(shape: dict, parts: list[str], key: str, words: dict, lang: str) -> str:
    heads = "".join(f'<marker id="{key}-{tone}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                    f'<path d="M0 0 L10 5 L0 10 z" class="ap-head-{tone}"/></marker>' for tone in ("ink", "accent", "muted")) if shape.get("lines") else ""
    caption = f'<figcaption>{E(spaced(shape["caption"], lang))}</figcaption>' if shape["caption"] else ""
    return (f'<figure class="ap-figure"><div class="ap-scroll" tabindex="0" role="group" aria-label="{E(words["scroll"], quote=True)}">'
            f'<svg viewBox="0 0 {shape["width"]} {shape["height"]}" role="img" aria-labelledby="{key}-t"><title id="{key}-t">{E(spaced(shape["alt"], lang))}</title>'
            f'{f"<defs>{heads}</defs>" if heads else ""}{"".join(parts)}</svg></div>{caption}</figure>')


def draw(shape: dict, key: str, words: dict, lang: str) -> str:
    parts = []  # in the order they were written: a box covers the lines above it in the file
    for box in shape["boxes"]:
        left, top, right, bottom = box["at"]
        parts.append((box["line"], f'<rect x="{left:g}" y="{top:g}" width="{right - left:g}" height="{bottom - top:g}" rx="4" class="ap-box{"".join(" ap-" + s for s in box["style"] if s != "over")}"/>'))
    for line in shape["lines"]:
        tone = next((s for s in line["style"] if s in ("accent", "muted")), "ink")
        path = " L".join(f"{x:g} {y:g}" for x, y in line["points"])
        end = f' marker-end="url(#{key}-{tone})"' if {"arrow", "both"} & set(line["style"]) else ""
        end += f' marker-start="url(#{key}-{tone})"' if "both" in line["style"] else ""
        parts.append((line["line"], f'<path d="M{path}" class="ap-line ap-line-{tone}{" ap-dashed" if "dash" in line["style"] else ""}"{end}/>'))
    return _svg(shape, [part for _, part in sorted(parts, key=lambda part: part[0])] + [_text(text, lang) for text in shape["texts"]], key, words, lang)


def bits(caption: str, body: list[str], line: int, key: str, words: dict, lang: str) -> str:
    """One register row: every line is "31:24 NAME VALUE" or "0 NAME VALUE", from the highest bit down."""
    fields = []
    for number, text in enumerate(body, line + 1):
        found = re.fullmatch(r"(\d+)(?::(\d+))? (\S+) (\S+)", text.strip())
        if not found:
            raise PageError(number, f"a bits line reads \"31:24 NAME VALUE\", not {text!r}")
        high, low = int(found[1]), int(found[2] or found[1])
        if low > high or fields and fields[-1][1] != high + 1:
            raise PageError(number, f"bit {high} does not follow" + (f" bit {fields[-1][1]}" if fields else ""))
        fields.append((high, low, found[3], found[4]))
    width, need = 756, [max(_width(name, 15), _width(value, 15), _width(f"{high}:{low}", 12)) + 12 for high, low, name, value in fields]
    extra = [(high - low) ** .5 for high, low, *_ in fields]
    spare = max(0, width - sum(need))
    sizes = [n + spare * e / (sum(extra) or 1) for n, e in zip(need, extra)]
    scale, parts, x = min(1, width / sum(sizes)), [], 2.0
    for (high, low, name, value), size in zip(fields, sizes):
        w = size * scale
        quiet = name in ("保留", "其他", "Reserved", "Other")
        parts.append(f'<rect x="{x:.1f}" y="24" width="{w:.1f}" height="58" class="ap-box{"" if quiet else " ap-soft"}"/>')
        for y, text, tone in ((16, f"{high}:{low}" if high != low else str(high), "small muted"), (48, name, "muted" if quiet else "strong"), (70, value, "mono muted" if quiet else "mono")):
            parts.append(_text({"x": round(x + w / 2, 1), "y": y, "rows": [text], "anchor": "middle", "tone": tone}, lang))
        x += w
    said = words["comma"].join(f"bits {high}:{low} {name}={value}" for high, low, name, value in fields)
    return _svg({"width": 760, "height": 88, "alt": f"{caption}{words['colon']}{said}", "caption": caption}, parts, key, words, lang)


# ---- text ---------------------------------------------------------------------------------------------------------

def spaced(text: str, lang: str = "zh") -> str:
    """One space between Chinese and Latin text or digits, whatever the writer typed."""
    return re.sub(rf"(?<=[{CJK}])(?=[A-Za-z0-9])|(?<=[A-Za-z0-9])(?=[{CJK}])", " ", text) if lang == "zh" else text


class Writer:
    """Turns the small Markdown subset into HTML and keeps the drawings it met, for `layout`."""

    def __init__(self, series: dict, key: str, lang: str | None = None):
        self.series, self.key, self.count, self.shapes = series, key, 0, []
        self.lang = lang or series["lang"]
        self.words = series["labels"] if self.lang == series["lang"] else WORDS.get(self.lang, WORDS["en"])

    def _link(self, name: str) -> str:
        links = self.series["links"]
        found = re.fullmatch(r"([A-Za-z-]+)(\d+)", name)
        if name in links:
            return self._target(links[name])
        if found and found[1] in links:
            return self._target(links[found[1]].replace("{n}", found[2]).replace("{nnn}", found[2].zfill(3)))
        raise PageError(self.line, f"[[{name}]] has no address in the series file")

    def _target(self, address: str) -> str:
        if not re.match(r"(?:https?://|#|\.{0,2}/|[\w-]+(?:/|\.html))", address):
            raise PageError(self.line, f"a link goes to http(s), a relative page or #place, not {address!r}")
        return address

    def inline(self, text: str) -> str:
        out = []
        for part in re.split(r"(`[^`]+`|\[\[[^\]|]+(?:\|[^\]]+)?\]\]|\[[^\]]+\]\([^)\s]+\)|\*\*.+?\*\*)", text):
            if part.startswith("`") and len(part) > 2:
                out.append(f"<code>{E(part[1:-1])}</code>")
            elif part.startswith("[["):
                name, _, label = part[2:-2].partition("|")
                out.append(f'<a href="{E(self._link(name), quote=True)}">{E(spaced(label or name, self.lang))}</a>')
            elif found := re.fullmatch(r"\[([^\]]+)\]\(([^)\s]+)\)", part):
                out.append(f'<a href="{E(self._target(found[2]), quote=True)}">{E(spaced(found[1], self.lang))}</a>')
            elif part.startswith("**") and len(part) > 4:
                out.append(f"<strong>{self.inline(part[2:-2])}</strong>")
            else:
                out.append(E(part))
        # Text only, never an attribute; code keeps what the writer typed.
        pieces, code = [], False
        for piece in re.split(r"(<[^>]+>)", "".join(out)):
            code = piece == "<code>" or code and piece != "</code>"
            pieces.append(piece if code or piece.startswith("<") else spaced(piece, self.lang))
        return "".join(pieces)

    def table(self, head: list[str], rows: list[list[str]], cls: str = "ap-rows") -> str:
        """Every cell names its column, so a phone can show a row as a short labelled list instead of cutting it off."""
        names = [E(spaced(cell, self.lang), quote=True) for cell in head]
        cell = lambda n, text: (f'<th scope="row" data-label="{names[n]}">{text}</th>' if not n else f'<td data-label="{names[n]}">{text}</td>')
        return (f'<div class="ap-table {cls}" tabindex="0" role="region" aria-label="{E(self.words["scroll"], quote=True)}"><table><thead><tr>'
                + "".join(f'<th scope="col">{self.inline(name)}</th>' for name in head) + "</tr></thead><tbody>"
                + "".join("<tr>" + "".join(cell(n, self.inline(text)) for n, text in enumerate(row)) + "</tr>" for row in rows) + "</tbody></table></div>")

    def blocks(self, lines: list[str], first: int) -> str:
        out, n = [], 0
        while n < len(lines):
            line, self.line = lines[n], first + n
            if not line.strip():
                n += 1
            elif line.startswith("```"):
                end = next(m for m in range(n + 1, len(lines)) if lines[m].startswith("```"))
                kind, _, header = line[3:].partition(" ")
                self.count += 1
                key = f"{self.key}-f{self.count}"
                if kind == "draw":
                    shape = _drawing(header, lines[n + 1:end], self.line)
                    self.shapes.append(shape)
                    out.append(draw(shape, key, self.words, self.lang))
                elif kind == "bits":
                    out.append(bits(header.strip(), lines[n + 1:end], self.line, key, self.words, self.lang))
                else:
                    out.append(f"<pre><code>{E(chr(10).join(lines[n + 1:end]))}</code></pre>")
                n = end + 1
            elif line.startswith("### "):
                out.append(f"<h3>{self.inline(line[4:])}</h3>")
                n += 1
            elif line.startswith("|"):
                rows = []
                while n < len(lines) and lines[n].startswith("|"):
                    rows.append([cell.strip() for cell in lines[n].strip().strip("|").split("|")] if lines[n].strip() != "|" else [])
                    n += 1
                if len(rows) < 3 or any(len(row) != len(rows[0]) for row in rows) or not all(re.fullmatch(r":?-+:?", cell) for cell in rows[1]):
                    raise PageError(self.line, "a table needs a head, a line of dashes and rows that all have as many cells")
                out.append(self.table(rows[0], rows[2:]))
            elif re.match(r"(?:- |\d+\. )", line):
                pattern, items = r"- " if line.startswith("- ") else r"\d+\. ", []
                while n < len(lines) and re.match(pattern, lines[n]):
                    self.line = first + n
                    items.append(f"<li>{self.inline(re.sub('^' + pattern, '', lines[n]))}</li>")
                    n += 1
                tag = "ul" if pattern == "- " else "ol"
                out.append(f"<{tag}>{''.join(items)}</{tag}>")
            else:
                paragraph = []
                while n < len(lines) and lines[n].strip() and not re.match(r"(?:```|### |\||- |\d+\. )", lines[n]):
                    paragraph.append(lines[n].strip())
                    n += 1
                out.append(f"<p>{self.inline(('' if self.lang == 'zh' else ' ').join(paragraph))}</p>")
        return "\n".join(out)


# ---- the page -----------------------------------------------------------------------------------------------------

def _place(item: dict, series: dict) -> str:
    first, last = item["pages"]
    parts = [series["sources"][item["source"]]["name"], f"§{item['section']}" if item["section"] else "", item["figure"]]
    return " ".join(part for part in parts if part) + series["labels"]["pages"].format(first if first == last else f"{first}–{last}")


def render(page: dict, series: dict) -> tuple[str, Writer]:
    """The page's body, without the frame around it."""
    head, words = page["head"], series["labels"]
    writer = Writer(series, f"p{re.sub(r'[^0-9A-Za-z]+', '-', head.get('number') or head.get('slug') or '')}")
    edition = re.sub(r"\{(\w+)\}", lambda m: head.get(m[1], ""), series["edition"])
    opening, contents, out, number = "", [], [], 0
    for block in page["body"]:
        name, text = block["name"], ""
        writer.line = block["at"]
        if block["kind"] == "section":
            number += 1
            title, anchor = writer.inline(name), f"s-{number}"
            text = writer.blocks(block["lines"], block["line"])
            if block["sources"]:
                places = "".join(f"<li>{writer.inline(item['look'])}{E(words['colon'])}{E(_place(item, series))}</li>" for item in block["sources"])
                text += f'<div class="ap-source"><p>{E(words["sources"])}</p><ul>{places}</ul></div>'
        elif name == "before":
            opening = writer.blocks(block["lines"], block["line"])
            continue
        else:
            title, anchor = E(words[name]), name
            if name == "confuse":
                text = writer.table([words["assume"], words["fact"]], [cells for _, cells in block["pairs"]], "ap-stack")
            elif name == "check":
                text = '<dl class="ap-check">' + "".join(f"<dt>{writer.inline(q)}</dt><dd>{writer.inline(a)}</dd>" for _, (q, a) in block["pairs"]) + "</dl>"
            else:
                text = writer.blocks(block["lines"], block["line"])
        if name != "next" or block["kind"] == "section":
            contents.append(f'<li><a href="#{anchor}">{re.sub("<[^>]+>", "", title)}</a></li>')
        out.append(f'<section class="ap-section" id="{anchor}"><h2>{title}</h2>{text}</section>')
    top = (f'<header>{f"""<p class="ap-edition">{E(edition)}</p>""" if edition else ""}<h1>{E(spaced(head["title"], series["lang"]))}</h1>{opening}</header>'
           + (f'<nav class="ap-contents" aria-label="{E(words["contents"], quote=True)}"><ol>{"".join(contents)}</ol></nav>' if len(contents) > 2 else ""))
    return "\n".join([top, *out]), writer


def render_edition(page: dict, name: str, series: dict) -> tuple[str, Writer]:
    """A short edition, such as a summary in another language. Its block is named after the language when that differs."""
    if name not in page["editions"]:
        raise AgfError(f"This page has no edition {name!r}; it has: {', '.join(page['editions']) or 'none'}")
    lang, block = name if name in WORDS else series["lang"], page["editions"][name]
    writer = Writer(series, f"e-{name}", lang)
    return writer.blocks(block["lines"], block["line"]), writer


CSS = """
.ap{color:var(--ap-ink);background:var(--ap-paper);font:17px/1.9 -apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans TC","PingFang TC","Microsoft JhengHei",sans-serif;-webkit-text-size-adjust:100%;min-height:100vh;padding:clamp(16px,3vw,36px)}
.ap *{box-sizing:border-box}
.ap main{max-width:820px;margin:auto}
.ap-top{max-width:820px;margin:0 auto;display:flex;justify-content:flex-end}
.ap-top button{font:inherit;font-size:.88em;background:var(--ap-surface);color:var(--ap-ink);border:1px solid var(--ap-line);border-radius:5px;padding:.4rem .8rem;min-height:44px;cursor:pointer}
.ap :focus-visible{outline:3px solid var(--ap-accent);outline-offset:3px}
.ap h1{font-size:clamp(1.7rem,3.2vw,2.4rem);line-height:1.4;margin:.2rem 0 1rem}
.ap h2{font-size:clamp(1.3rem,2.5vw,1.6rem);line-height:1.55;margin:0 0 1rem}
.ap h3{font-size:1.05rem;line-height:1.65;margin:1.6em 0 .4em;color:var(--ap-accent)}
.ap p{margin:.7rem 0 1.15rem;overflow-wrap:anywhere}
.ap a{color:var(--ap-accent);text-underline-offset:.2em}
.ap code{font-size:.92em;background:var(--ap-soft);padding:.1em .35em;border-radius:3px;overflow-wrap:anywhere}
.ap pre{overflow-x:auto;background:var(--ap-soft);padding:1rem;border-radius:4px;line-height:1.6}.ap pre code{padding:0;background:none}
.ap :is(ul,ol){padding-left:1.5rem}.ap li{margin:.4rem 0}
.ap-edition{color:var(--ap-muted);font-size:.9em}
.ap-contents{margin:1.6rem 0 0;border-top:1px solid var(--ap-line)}
.ap .ap-contents ol{list-style:none;margin:0;padding:0}.ap .ap-contents li{margin:0;border-bottom:1px solid var(--ap-line)}
.ap .ap-contents a{display:block;padding:.55rem 0;color:var(--ap-ink);text-decoration:none;line-height:1.6}.ap .ap-contents a:hover{color:var(--ap-accent)}
.ap-section{padding:2.6rem 0 1rem;border-bottom:1px solid var(--ap-line);scroll-margin-top:1rem}.ap-section:last-child{border-bottom:0}
.ap-source{margin-top:1.4rem;font-size:.85em;line-height:1.75;color:var(--ap-muted)}.ap .ap-source :is(p,ul){margin:0}.ap .ap-source li{margin:.1rem 0}
.ap-check dt{font-weight:650;margin-top:1.2rem}.ap-check dd{margin:.3rem 0 0}
.ap-figure{margin:1.4rem 0 1.8rem}.ap-scroll{overflow-x:auto}
.ap-figure svg{display:block;width:100%;min-width:640px;height:auto}.ap-figure figcaption{margin-top:.5rem;font-size:.88em;line-height:1.7;color:var(--ap-muted)}
.ap-text{fill:var(--ap-ink);font-size:14px;font-family:inherit}.ap-text.ap-strong{font-size:15px;font-weight:650}.ap-text.ap-small{font-size:12px}
.ap-text.ap-muted{fill:var(--ap-muted)}.ap-text.ap-accent{fill:var(--ap-accent)}.ap-text.ap-mono{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:13px}
.ap-box{fill:var(--ap-surface);stroke:var(--ap-muted)}.ap-box.ap-soft{fill:var(--ap-soft);stroke:var(--ap-accent)}.ap-box.ap-accent{fill:var(--ap-surface);stroke:var(--ap-accent);stroke-width:2.5}.ap-box.ap-dash{stroke-dasharray:5 4}
.ap-line{fill:none;stroke-width:1.6}.ap-line-ink{stroke:var(--ap-ink)}.ap-line-accent{stroke:var(--ap-accent);stroke-width:2}.ap-line-muted{stroke:var(--ap-muted)}.ap-dashed{stroke-dasharray:6 5}
.ap-head-ink{fill:var(--ap-ink)}.ap-head-accent{fill:var(--ap-accent)}.ap-head-muted{fill:var(--ap-muted)}
.ap-table{overflow-x:auto;margin:1.2rem 0 1.6rem;border-top:2px solid var(--ap-ink);border-bottom:1px solid var(--ap-ink)}
.ap-table table{width:100%;min-width:33em;border-collapse:collapse}
.ap-table :is(th,td){text-align:left;vertical-align:top;font-weight:400;font-size:.95em;line-height:1.7;padding:.6rem .8rem .6rem 0;min-width:7.5em;border-bottom:1px solid var(--ap-line)}
.ap-table thead th{color:var(--ap-muted);font-size:.88em}.ap-table tbody tr:last-child :is(th,td){border-bottom:0}
@media(max-width:640px){
.ap-table table{min-width:0}.ap-table thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.ap-table :is(table,tbody,tr){display:block}.ap-table tbody tr{padding:.7em 0;border-bottom:1px solid var(--ap-line)}.ap-table tbody tr:last-child{border-bottom:0}
.ap-table tbody :is(th,td){display:block;padding:.15em 0;border:0}
.ap-table tbody :is(th,td):not([data-label=""])::before{content:attr(data-label) "\\ff1a";color:var(--ap-muted);font-size:.88em}
.ap-stack tbody :is(th,td){position:relative;padding-left:5.4em}.ap-stack tbody :is(th,td)::before{position:absolute;left:0}
}
@media print{.ap{padding:0}.ap-top,.ap-contents{display:none}.ap-figure{break-inside:avoid}.ap-figure svg{min-width:0}}
"""
SCRIPT = ("(function(){var r=document.documentElement;document.querySelector('[data-theme-toggle]').addEventListener('click',function(){"
          "var d=r.dataset.theme?r.dataset.theme==='dark':matchMedia('(prefers-color-scheme: dark)').matches;r.dataset.theme=d?'light':'dark';});})();")


def style(series: dict) -> str:
    light, dark = ("".join(f"--ap-{name}:{pair[n]};" for name, pair in series["colours"].items()) for n in (0, 1))
    return (f":root{{color-scheme:light dark;{light}}}\n@media(prefers-color-scheme:dark){{:root:not([data-theme=light]){{{dark}}}}}\n"
            f":root[data-theme=dark]{{color-scheme:dark;{dark}}}\n:root[data-theme=light]{{color-scheme:light}}\nbody{{margin:0}}{CSS}")


def frame(title: str, body: str, series: dict, lang: str) -> str:
    robots = '<meta name="robots" content="noindex">' if series["noindex"] else ""
    return (f'<!doctype html>\n<html lang="{"zh-Hant" if lang == "zh" else lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">{robots}'
            f"<title>{E(spaced(title, lang))}</title><style>{style(series)}</style></head><body><div class=\"ap\">"
            f'<div class="ap-top"><button type="button" data-theme-toggle>{E(series["labels"]["theme"])}</button></div>\n<main>{body}</main></div>\n<script>{SCRIPT}</script>\n</body></html>\n')


# ---- checks -------------------------------------------------------------------------------------------------------

def _fences(lines: list[str]) -> list[str]:
    """The same lines with everything inside ``` left empty, so line numbers stay."""
    out, inside = [], False
    for line in lines:
        mark = line.startswith("```")
        out.append("" if inside or mark else line)
        inside ^= mark
    return out


def review(page: dict, series: dict, shapes: list[dict]) -> list[dict]:
    """What the text and the drawings themselves show: limits of the series, words to avoid, figure numbers, geometry."""
    found, limits = [], series["limits"]
    say = lambda line, kind, message: found.append({"line": line, "kind": kind, "message": message})
    for shape in shapes:
        for line, message in layout(shape, series["lang"]):
            say(line, "drawing", message)
    captions = [int(m[1]) for shape in shapes if (m := re.match(r"(?:圖|Figure|Fig\.)\s*(\d+)", shape["caption"]))]
    if captions != list(range(1, len(captions) + 1)):
        say(1, "figures", f"the captions count {', '.join(map(str, captions))}")
    for block in [*page["body"], *page["editions"].values()]:
        lines = _fences(block["lines"])
        if block["kind"] == "section":
            if len(block["sources"]) < limits.get("sources", 0):
                say(block["at"], "sources", f"{block['name']}: {len(block['sources'])} of {limits['sources']} sources")
        if "bold" in limits and (bold := sum(line.count("**") for line in lines) // 2) > limits["bold"]:
            say(block["at"], "bold", f"{block['name']}: {bold} bold passages, the series allows {limits['bold']}")
        for offset, line in enumerate(lines):
            for name, pattern in series["avoid"].items():
                if match := re.search(pattern, line):
                    say(block["line"] + offset, "avoid", f"{name}: {match[0]!r}")
            if captions:
                for match in re.finditer(r"(?<![A-Za-z0-9 ])圖\s*(\d+)", line):
                    if int(match[1]) not in captions:
                        say(block["line"] + offset, "figures", f"圖 {match[1]} is not on this page")
    return found


def sources(page: dict, series: dict, files: dict[str, Path], conditions: bool = False) -> tuple[list[dict], dict, dict]:
    """Every source line compared with its PDF: findings, the limiting sentences beside each place, and what was not compared."""
    from . import citations
    found, limits, skipped = [], {}, {}
    items = [item for block in page["body"] for item in block.get("sources", ())]
    for name in sorted({item["source"] for item in items}):
        mine = [item for item in items if item["source"] == name]
        if name not in files:
            skipped[name] = f"{len(mine)} places, no PDF given"
            continue
        offset = series["sources"][name].get("offset", 0)
        wanted = [{"page": tuple(number + offset for number in item["pages"]), "quote": item["words"], "figure": item["figure"], "section": item["section"]} for item in mine]
        compared = citations.check(files[name], wanted, offset)
        if compared["sections_not_compared"]:
            skipped[f"{name} sections"] = compared["sections_not_compared"]
        for item, result in zip(mine, compared["citations"]):
            for problem in result["problems"]:
                found.append({"line": item["line"], "kind": f"source-{problem['kind']}", "message": problem["message"]})
        if conditions:
            for item, near in zip(mine, citations.limits(files[name], wanted)):
                limits[f"line {item['line']}: {item['look']}"] = near
    return found, limits, skipped


# ---- commands -----------------------------------------------------------------------------------------------------

def _open(args) -> tuple[Path, dict, dict, Path | None]:
    path = Path(args.input)
    beside = path.parent / "series.json"
    chosen = Path(args.series) if args.series else beside if beside.is_file() else None
    series = settings(chosen)
    try:
        return path, load(path.read_text(encoding="utf-8-sig"), series), series, chosen
    except PageError as exc:
        raise AgfError(f"{path.name}, {exc}") from exc


def build(args) -> dict:
    path, page, series, _ = _open(args)
    try:
        body, writer = render_edition(page, args.edition, series) if args.edition else render(page, series)
    except PageError as exc:
        raise AgfError(f"{path.name}, {exc}") from exc
    title = page["head"].get(f"title-{writer.lang}", page["head"]["title"])
    if args.edition and not args.fragment:
        body = f'<header><p class="ap-edition">{E(series["editions"][args.edition])}</p><h1>{E(spaced(title, writer.lang))}</h1></header>\n{body}'
    text = body + "\n" if args.fragment else frame(title, body, series, writer.lang)
    target = write_text(args.out, text, overwrite=args.force)
    problems = [{"line": line, "message": message} for shape in writer.shapes for line, message in layout(shape, writer.lang)]
    return {"status": "BUILT", "out": str(target), "bytes": len(text.encode()), "sections": sum(block["kind"] == "section" for block in page["body"]),
            "drawings": len(writer.shapes), **({"drawing_problems": problems} if problems else {}),
            "limitation": "The page was not opened in a browser. `agf make page check` compares the sources."}


def check(args) -> dict:
    path, page, series, chosen = _open(args)
    files = {}
    for name, item in series["sources"].items():
        if item.get("file") and (local := (chosen.parent / item["file"])).is_file():
            files[name] = local
    for pair in args.pdf:
        name, equals, value = pair.partition("=")
        if not equals or name not in series["sources"] or not Path(value).is_file():
            raise AgfError(f"--pdf takes NAME=FILE with a name from the series file and an existing PDF, not {pair!r}")
        files[name] = Path(value)
    try:
        _, writer = render(page, series)
        for name in page["editions"]:
            writer.shapes += render_edition(page, name, series)[1].shapes
    except PageError as exc:
        raise AgfError(f"{path.name}, {exc}") from exc
    findings = review(page, series, writer.shapes)
    from .citations import NoReader
    try:
        wrong, limits, skipped = sources(page, series, files, args.conditions)
    except NoReader as exc:
        wrong, limits, skipped = [], {}, {"all": str(exc)}
    findings = sorted(findings + wrong, key=lambda item: item["line"])
    return {"status": "PROBLEMS" if findings else "CLEAN", "findings": findings, "drawings": len(writer.shapes),
            "sources": sum(len(block.get("sources", ())) for block in page["body"]), **({"not_compared": skipped} if skipped else {}),
            **({"conditions": limits} if limits else {}), "_exit_code": 1 if findings else 0,
            "limitation": "Text widths are estimated. A source that matches shows that the words are on the page, not that the text says what they mean."}


def example(args) -> dict:
    """A small page and its series file, to start from."""
    folder = Path(__file__).resolve().parent.parent / "templates/pages"
    target = Path(args.folder)
    made = [write_text(target / name, (folder / name).read_text(encoding="utf-8")) for name in ("example.md", "series.json")]
    return {"status": "CREATED", "files": [str(path) for path in made], "next_steps": [f"agf make page {made[0]} --out {target / 'example.html'}"]}


def register(subparsers) -> None:
    group = subparsers.add_parser("page", help="Build a teaching page with drawings and sources from one text file, and check it")
    commands = group.add_subparsers(dest="page_operation", required=True)
    item = commands.add_parser("build", help="Write one self-contained HTML file")
    item.add_argument("input")
    item.add_argument("--out", required=True)
    item.add_argument("--edition", help="Build this short edition (a block such as `--- en`) instead of the page")
    item.add_argument("--fragment", action="store_true", help="Only the body, for a site that has its own frame and styles")
    item.add_argument("--force", action="store_true", help="Replace an existing file")
    item.set_defaults(func=build)
    other = commands.add_parser("check", help="Drawings, figure numbers, the series' limits, and every source against its PDF")
    other.add_argument("input")
    other.add_argument("--pdf", action="append", default=[], metavar="NAME=FILE", help="The PDF of a source; may be repeated")
    other.add_argument("--conditions", action="store_true", help="Also print the sentences beside each source that limit it")
    other.set_defaults(func=check)
    for command in (item, other):
        command.add_argument("--series", help="The series file (default: series.json beside the input)")
    from . import page_review
    page_review.register(commands)
    from . import web
    item = commands.add_parser("site", help="Follow every link of a finished site: broken links, missing anchors, pages that nobody links to")
    item.add_argument("base", help="Its address, such as https://name.github.io, or the folder it was built into")
    item.add_argument("--public", metavar="ADDRESS", help="With a folder: links that start with this address belong to the site")
    item.add_argument("--most", type=int, default=5000, help="Stop after this many files (default 5000)")
    item.add_argument("--show", type=int, default=40, help="Show at most this many of each kind (default 40)")
    item.set_defaults(func=web.site)
    item = commands.add_parser("example", help="Write a small example page and its series file into a folder")
    item.add_argument("folder")
    item.set_defaults(func=example)

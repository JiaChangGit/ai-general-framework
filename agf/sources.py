"""Local document excerpts with content identity and physical source anchors."""

from __future__ import annotations

import difflib
import hashlib
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
import subprocess

from .common import AgfError

MAX_SOURCE_UNITS = 50_000
MAX_TEXT_BYTES = 50_000_000
MAX_PDF_TEXT_CHARS = 20_000_000
_LINE_BREAKS = "\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029"


def _check_line_count(text: str) -> None:
    # Count splitlines() units before allocating its list; CRLF is one break.
    count = sum(text.count(character) for character in _LINE_BREAKS) - text.count("\r\n")
    count += bool(text and text[-1] not in _LINE_BREAKS)
    if count > MAX_SOURCE_UNITS:
        raise AgfError(f"Source exceeds {MAX_SOURCE_UNITS} lines; select a smaller local source or use context extract for a known range")


class SourceUnavailable(AgfError):
    pass


def _hash(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


class _HTMLText(HTMLParser):
    def __init__(self, source: str):
        # Keep entity callbacks separate so an encoded newline does not advance
        # the physical source line. Adjacent fragments are joined before emit.
        super().__init__(convert_charrefs=False)
        self.entries = []
        self.ignored = []
        self.source_lines = source.split("\n")
        self.pending = []
        self.pending_line = None

    def _flush(self):
        value = "".join(self.pending)
        self.pending = []
        _check_line_count(value)
        if value.strip():
            if len(self.entries) >= MAX_SOURCE_UNITS:
                raise AgfError(f"HTML source exceeds {MAX_SOURCE_UNITS} text units; select a smaller local source")
            self.entries.append({"anchor": f"line:{self.pending_line}", "line": self.pending_line, "text": value.strip()})
        self.pending_line = None

    def _append(self, value, line):
        if self.pending_line is not None and self.pending_line != line:
            self._flush()
        if self.pending_line is None:
            self.pending_line = line
        self.pending.append(value)

    def _reference(self, name, prefix):
        if self.ignored:
            return
        line, column = self.getpos()
        end = column + len(prefix) + len(name)
        semicolon = self.source_lines[line - 1][end:end + 1] == ";"
        raw = prefix + name + (";" if semicolon else "")
        self._append(unescape(raw), line)

    def handle_starttag(self, tag, attrs):
        self._flush()
        if tag in {"script", "style", "noscript"}:
            self.ignored.append(tag)

    def handle_endtag(self, tag):
        self._flush()
        if tag in self.ignored:
            self.ignored.remove(tag)

    def handle_data(self, data):
        if self.ignored:
            return
        start = self.getpos()[0]
        for offset, part in enumerate(data.split("\n")):
            if offset:
                self._flush()
            self._append(part, start + offset)

    def handle_entityref(self, name):
        self._reference(name, "&")

    def handle_charref(self, name):
        self._reference(name, "&#")

    def close(self):
        super().close()
        self._flush()


def _open_pdf(path: Path):
    """(encrypted, number of pages, reader of chosen pages): poppler when it is here, or the optional pypdf."""
    info, tool = shutil.which("pdfinfo"), shutil.which("pdftotext")
    if info and tool:
        def run(*command):
            try:
                done = subprocess.run(command, capture_output=True, timeout=300)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise AgfError(f"Cannot extract PDF: {exc}") from exc
            if done.returncode != 0:
                raise AgfError(f"Cannot extract PDF: {done.stderr.decode('utf-8', 'replace').strip()[:300]}")
            return done.stdout.decode("utf-8", "replace")

        facts = dict(re.findall(r"(?m)^(Pages|Encrypted):\s*(\S+)", run(info, str(path))))

        def read(numbers):
            runs: list[list[int]] = []
            for number in numbers:
                if runs and number == runs[-1][1] + 1 and number - runs[-1][0] < 200:  # in parts, so that the text limit is met before all of it is in memory
                    runs[-1][1] = number
                else:
                    runs.append([number, number])
            for first, last in runs:
                pages = run(tool, "-enc", "UTF-8", "-layout", "-f", str(first), "-l", str(last), str(path), "-").split("\f")
                # The columns of a table stay apart; the rest of the empty space only costs the reader.
                yield from ("\n".join(re.sub(r"[ \t]{3,}", "  ", line.strip()) for line in page.splitlines() if line.strip()) for page in pages[:last - first + 1])

        return facts.get("Encrypted", "no") != "no", int(facts.get("Pages", 0)), read
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise SourceUnavailable("PDF extraction is UNAVAILABLE: neither pdftotext with pdfinfo (poppler) nor the optional pypdf is here; no package was installed") from exc
    reader = PdfReader(str(path))
    encrypted = bool(reader.is_encrypted)
    return encrypted, 0 if encrypted else len(reader.pages), lambda numbers: (reader.pages[number - 1].extract_text() or "" for number in numbers)


def load_source(path: str | Path, pages: str | None = None, metadata_only: bool = False) -> dict:
    path = Path(path)
    if not path.is_file():
        raise AgfError(f"Local source not found: {path}")
    suffix = path.suffix.lower()
    if suffix in {".html", ".htm", ".txt", ".md", ".rst", ".log"} and path.stat().st_size > MAX_TEXT_BYTES:
        raise AgfError("Text source exceeds 50 MB; select a smaller local source")
    result = {"source": str(path.resolve()), "sha256": _hash(path)}
    if suffix == ".pdf":
        try:
            encrypted, total_pages, read = _open_pdf(path)
            if encrypted:
                raise AgfError("Encrypted PDF is not supported; provide an authorized decrypted local copy")
            if not pages and total_pages > MAX_SOURCE_UNITS:
                raise AgfError(f"PDF exceeds {MAX_SOURCE_UNITS} pages; use a smaller PDF or source excerpt --pages for a smaller range")
            selected = _page_selection(pages, total_pages) if pages else set(range(1, total_pages + 1))
            entries = []
            extracted_chars = 0
            chosen = sorted(selected)
            for index, text in zip(chosen, ("" for _ in chosen) if metadata_only else read(chosen)):
                extracted_chars += len(text)
                if extracted_chars > MAX_PDF_TEXT_CHARS:
                    raise AgfError(f"PDF extracted text exceeds {MAX_PDF_TEXT_CHARS} characters; select a smaller page range")
                entries.append({"anchor": f"page:{index}", "page": index, "text": text})
        except AgfError:
            raise
        except Exception as exc:
            raise AgfError(f"Cannot extract PDF: {exc}") from exc
        result.update({"format": "pdf", "entries": entries, "total_units": total_pages,
                       "text_extracted": not metadata_only, "anchor_basis": "1-based physical PDF page",
                       "limitations": ["Physical PDF pages may differ from printed page labels.",
                                        "Text extraction does not verify tables, figures, formulas or reading order.",
                                        "No OCR is performed; image-only pages can have empty text."]})
    elif suffix in {".html", ".htm", ".txt", ".md", ".rst", ".log"}:
        if pages:
            raise AgfError("--pages applies only to PDF sources")
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeError as exc:
            raise AgfError("Source must be UTF-8; use an explicit encoding conversion first") from exc
        _check_line_count(text)
        if suffix in {".html", ".htm"}:
            parser = _HTMLText(text)
            parser.feed(text)
            parser.close()
            entries, format = parser.entries, "html"
            limitations = ["Static HTML text only; scripts, styles, layout and browser-rendered content are not evaluated.",
                           "Line anchors refer to the original HTML source, not browser display lines."]
        else:
            entries = [{"anchor": f"line:{index + 1}", "line": index + 1, "text": line}
                       for index, line in enumerate(text.splitlines())]
            format, limitations = "text", []
        result.update({"format": format, "entries": entries, "anchor_basis": "1-based original source line", "limitations": limitations})
    else:
        raise AgfError("Supported local sources: PDF, HTML, UTF-8 TXT/MD/RST/LOG")
    return result


def _unavailable(exc):
    return {"status": "UNAVAILABLE", "detail": str(exc), "_exit_code": 3}


def _inspect(args):
    try:
        source = load_source(args.input, metadata_only=True)
    except SourceUnavailable as exc:
        return _unavailable(exc)
    entries = source.pop("entries")
    return {"status": "INSPECTED", **source, "units": len(entries),
            "empty_units": None if source.get("text_extracted") is False else sum(not unit["text"].strip() for unit in entries)}


def _page_selection(value: str, total: int) -> set[int]:
    selected = set()
    try:
        for part in value.split(","):
            bounds = part.strip().split("-")
            if len(bounds) > 2:
                raise ValueError()
            first, last = int(bounds[0]), int(bounds[-1])
            if not 1 <= first <= last <= total:
                raise ValueError()
            if last - first + 1 > MAX_SOURCE_UNITS:
                raise AgfError(f"Page selection exceeds {MAX_SOURCE_UNITS} pages; choose a smaller range")
            selected.update(range(first, last + 1))
            if len(selected) > MAX_SOURCE_UNITS:
                raise AgfError(f"Page selection exceeds {MAX_SOURCE_UNITS} pages; choose a smaller range")
    except ValueError as exc:
        raise AgfError(f"Pages must be within 1..{total}, for example 2,4-6") from exc
    return selected


CJK = "\u3400-\u9fff\uff00-\uffef\u3000-\u303f"


def _wanted(query: str, regex: bool) -> re.Pattern:
    """The words of a query in any letter case, over line breaks: a sentence in a PDF is cut wherever the line ends."""
    if not regex:
        query = r"\s+".join(re.sub(rf"(?<=[{CJK}])(?=[{CJK}])", " ", word).replace(" ", r"\s*") for word in map(re.escape, query.split()))
    try:
        return re.compile(query, re.IGNORECASE)
    except re.error as exc:
        raise AgfError(f"--regex: {exc}") from exc


def _windows(text: str, wanted: re.Pattern, context: int) -> list[str]:
    """Every place where the words stand, each with its surroundings; places close to each other are one window."""
    spans: list[list[int]] = []
    for match in wanted.finditer(text):
        if match.end() == match.start():
            continue
        start, end = max(0, match.start() - context), min(len(text), match.end() + context)
        if spans and start <= spans[-1][1]:
            spans[-1][1] = end
        else:
            spans.append([start, end])
    return [text[start:end] for start, end in spans]


def _excerpt(args):
    if args.limit < 1 or args.max_chars < 1 or args.context < 0 or args.start_line < 1:
        raise AgfError("limit, max-chars and start-line must be positive; context cannot be negative")
    if args.end_line is not None and args.end_line < args.start_line:
        raise AgfError("end-line must not precede start-line")
    if args.query is not None and not args.query.strip():
        raise AgfError("Query cannot be empty")
    if args.regex and args.query is None:
        raise AgfError("--regex needs --query")
    from .citations import _label, _ranges
    wanted = _wanted(args.query, args.regex) if args.query else None
    try:
        source = load_source(args.input, pages=args.pages)
    except SourceUnavailable as exc:
        return _unavailable(exc)
    entries = source.pop("entries")
    if args.pages and source["format"] != "pdf":
        raise AgfError("--pages applies only to PDF sources")
    if source["format"] == "pdf" and (args.start_line != 1 or args.end_line is not None):
        raise AgfError("Use --pages for a PDF, not line selectors")
    pages = _page_selection(args.pages, source.get("total_units", len(entries))) if args.pages else None
    query = args.query.casefold() if args.query else None
    matches = []
    for entry in entries:
        if pages is not None and entry["page"] not in pages:
            continue
        if "line" in entry and (entry["line"] < args.start_line or (args.end_line is not None and entry["line"] > args.end_line)):
            continue
        text = entry["text"]
        if not text.strip():
            continue
        if "page" in entry and (printed := _label(text)) and printed != str(entry["page"]):
            entry = {**entry, "printed": printed}  # the number the page itself shows; citations often need this one
        if wanted and ("page" in entry or args.regex):
            matches += [{k: v for k, v in entry.items() if k != "text"} | {"text": window} for window in _windows(text, wanted, args.context)]
            continue
        if query:
            index = text.casefold().find(query)
            if index < 0:
                continue
            # Casefold may change character counts; keep the whole unit when
            # this happens rather than inventing a precise character offset.
            if len(text.casefold()) == len(text):
                start, end = max(0, index - args.context), min(len(text), index + len(query) + args.context)
                text = text[start:end]
        matches.append({k: v for k, v in entry.items() if k != "text"} | {"text": text})
    excerpts, used = [], 0
    for entry in matches[:args.limit]:
        available = args.max_chars - used
        if available <= 0:
            break
        clipped = len(entry["text"]) > available
        excerpts.append({**entry, "text": entry["text"][:available], "truncated": clipped})
        used += len(excerpts[-1]["text"])
        if clipped:
            break
    where = {"matching_pages": _ranges(sorted({entry["page"] for entry in matches}))} if query and source["format"] == "pdf" else {}
    return {"status": "EXCERPTED", **source, "query": args.query, "matches": len(matches), **where, "excerpts": excerpts,
            "truncated": len(excerpts) < len(matches) or any(e["truncated"] for e in excerpts), "text_characters": used}


def _diff(args):
    if args.limit < 1 or args.max_chars < 1:
        raise AgfError("limit and max-chars must be positive")
    try:
        left, right = load_source(args.before), load_source(args.after)
    except SourceUnavailable as exc:
        return _unavailable(exc)
    a, b = left.pop("entries"), right.pop("entries")
    aa = [" ".join(unit["text"].split()) for unit in a]
    bb = [" ".join(unit["text"].split()) for unit in b]
    # Repeated lines can make SequenceMatcher quadratic before any output limit
    # is applied. Reject comparisons beyond a conservative work budget instead
    # of silently changing the matching heuristic or implying a complete diff.
    if aa == bb:
        operations = []
    else:
        if len(aa) + len(bb) > 10000 or len(aa) * len(bb) > 4_000_000:
            raise AgfError("Source diff comparison exceeds the unit/work budget; compare smaller local sections.")
        operations = [operation for operation in difflib.SequenceMatcher(a=aa, b=bb, autojunk=False).get_opcodes() if operation[0] != "equal"]
    changes, used = [], 0
    for kind, i, j, k, l in operations[:args.limit]:
        available = args.max_chars - used
        if available < 1:
            break
        before, after = "\n".join(aa[i:j]), "\n".join(bb[k:l])
        first = before[:available]
        second = after[:available - len(first)]
        changes.append({"kind": kind, "before_anchors": [u["anchor"] for u in a[i:j]],
                        "after_anchors": [u["anchor"] for u in b[k:l]], "before": first, "after": second,
                        "truncated": len(first) < len(before) or len(second) < len(after)})
        used += len(first) + len(second)
    return {"status": "CANDIDATE_DIFF", "before": left, "after": right, "changes": changes,
            "total_change_groups": len(operations),
            "truncated": len(changes) != len(operations) or any(c["truncated"] for c in changes),
            "limitation": "Whitespace-normalized text candidates only. Reflow/extraction may mislead; no semantic or spec-compliance judgment."}


def register(subparsers):
    parser = subparsers.add_parser("source", help="Inspect local documents with anchors and check citations against PDFs")
    commands = parser.add_subparsers(dest="source_operation", required=True)
    from . import citations, pdfspec, quotes
    citations.register(commands)
    quotes.register(commands)
    pdfspec.register(commands)
    inspect = commands.add_parser("inspect", help="Format, size and hash of a local document, without its text")
    inspect.add_argument("input")
    inspect.set_defaults(func=_inspect)
    excerpt = commands.add_parser("excerpt", help="Read chosen pages or lines, or every place where some words stand")
    excerpt.add_argument("input")
    excerpt.add_argument("--query", help="Words to look for, in any letter case; in a PDF also over line breaks")
    excerpt.add_argument("--regex", action="store_true", help="The query is a regular expression")
    excerpt.add_argument("--pages", help="Pages of a PDF, counted from 1: 686-689 or 2,4-6; a query looks only there")
    excerpt.add_argument("--start-line", type=int, default=1)
    excerpt.add_argument("--end-line", type=int)
    excerpt.add_argument("--context", type=int, default=180)
    excerpt.add_argument("--limit", type=int, default=10)
    excerpt.add_argument("--max-chars", type=int, default=6000)
    excerpt.set_defaults(func=_excerpt)
    diff = commands.add_parser("diff")
    diff.add_argument("before")
    diff.add_argument("after")
    diff.add_argument("--limit", type=int, default=20)
    diff.add_argument("--max-chars", type=int, default=6000)
    diff.set_defaults(func=_diff)

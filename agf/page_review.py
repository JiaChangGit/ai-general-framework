"""agf make page review: another vendor's model compares teaching pages with the documents they were written from.

The Codex CLI gets a new folder with the pages and the text of the sources, and nothing else; it can read and not write, and
its commands have no network. It has to give a page and a quote for every statement it compared, also for the right ones. A program then
looks for each quote: an answer without quotes that are really in the source is not a review, however sure it sounds.

Twenty chapters were checked this way by hand before this command existed. What went wrong was never the model: a folder
Codex would not start in, a prompt with a file name left out, a different script for the quotes each time."""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from itertools import accumulate
import json
import os
from pathlib import Path
import re
import tempfile
import time

from . import ask, citations, review
from .common import AgfError
from .sources import SourceUnavailable, load_source

TEMPLATE = Path(__file__).resolve().parent.parent / "templates/pages/review-prompt.md"
VERDICTS = ("ok", "wrong", "misleading", "minor")
NAME = re.compile(r"[A-Za-z]\w{0,30}")


def _pages(given: list[str]) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for value in given:
        path = Path(value).expanduser().resolve()
        if not path.is_file():
            raise AgfError(f"No such page: {value}")
        if path.name in found:
            raise AgfError(f"Two pages are called {path.name}; the reviewer could not tell them apart")
        found[path.name] = path
    return found


def _sources(given: list[str], pages: dict[str, Path]) -> dict[str, dict]:
    """{name: {path, text}}; the pages of a PDF are separated by form feeds, another document is one page."""
    found: dict[str, dict] = {}
    for value in given:
        name, equals, place = value.partition("=")
        path = Path(place).expanduser()
        if not equals or not NAME.fullmatch(name) or not path.is_file():
            raise AgfError(f"--source takes NAME=FILE with a short name and an existing document, not {value!r}")
        if name in found or f"{name}.txt" in pages:
            raise AgfError(f"The name {name} is used twice")
        pdf = path.suffix.lower() == ".pdf"
        if pdf or path.suffix.lower() in {".html", ".htm"}:
            text = ("\f" if pdf else "\n").join(entry["text"] for entry in load_source(path)["entries"])
        else:  # also program code, which is the source of a page that explains a program
            try:
                text = path.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError as exc:
                raise AgfError(f"{path.name} is not UTF-8 text") from exc
        if not text.strip():
            raise AgfError(f"{path.name} has no text to compare with; a scanned document needs OCR first")
        found[name] = {"path": path.resolve(), "text": text, "pdf": pdf}
    return found


def _private(pages: dict[str, Path], sources: dict[str, dict], focus: str) -> list[dict]:
    """What must not go out. A published document may hold an address of its publisher, so there only keys count."""
    found = [{"file": name, "reason": why} for name, path in pages.items()
             if (why := "its name marks it as private" if ask.PRIVATE_NAME.search("/" + name) else ask.scan_text(path.read_text(encoding="utf-8", errors="replace")))]
    for item in sources.values():
        if ask.PRIVATE_NAME.search("/" + item["path"].name):
            found.append({"file": item["path"].name, "reason": "its name marks it as private"})
        elif ask.looks_secret(item["text"]):  # the lines, never what they hold: a false alarm is then seen in one step
            lines = [] if item["pdf"] else ask.secret_lines(item["text"])
            found.append({"file": item["path"].name, "reason": "it holds something that looks like a key", "lines": lines[:20]})
    return found + ([{"file": "--focus", "reason": why}] if (why := ask.scan_text(focus)) else [])


def _opened(outputs: list[str], pages: dict[str, Path], sources: dict[str, dict]) -> bool:
    """Whether a command printed text of a source that no page holds. A name in a command proves nothing: `echo S.txt` opens no file (Codex review, 2026-12-23)."""
    lines = {line.strip() for item in sources.values() for line in item["text"].splitlines()}
    size = min(20, max(map(len, lines)))

    def windows(text: str) -> set[str]:
        return {text[at:at + size] for at in range(len(text) - size + 1)}

    pieces = {line[at:at + size] for line in lines for at in range(0, len(line) - size + 1, size)}
    for path in pages.values():
        pieces = pieces - windows(path.read_text(encoding="utf-8", errors="replace")) or pieces
    return any(not pieces.isdisjoint(windows(output)) for output in outputs)


def prompt_for(pages: dict[str, Path], sources: dict[str, dict], focus: str) -> str:
    text = TEMPLATE.read_text(encoding="utf-8").replace(" The words below in capitals are filled in by whoever sends this.", "")
    about = "; ".join(f"{name}.txt is {item['path'].name}" for name, item in sources.items())
    for word, value in (("PAGE_FILES", ", ".join(pages)), ("SOURCE_FILES", ", ".join(f"{name}.txt" for name in sources)), ("SOURCE_NAME", " | ".join(sources))):
        if word not in text:
            raise AgfError(f"{TEMPLATE.name} has no {word}")
        text = text.replace(word, value)
    return text.rstrip() + f"\n\nThe sources: {about}. This is a review, not a take-over; hand-off files do not concern you.\n" + (f"\nFor this review: {focus}\n" if focus else "")


def answers(text: str) -> tuple[list[dict], int]:
    """(usable items, how many were not). An item needs the file, the source, a page number, a quote and a verdict."""
    first, last = text.find("["), text.rfind("]")
    try:
        given = json.loads(text[first:last + 1]) if 0 <= first < last else None
    except ValueError:
        given = None
    if not isinstance(given, list):
        return [], 0
    good = [item for item in given if isinstance(item, dict) and all(isinstance(item.get(key), str) for key in ("file", "source", "statement", "quote"))
            and type(item.get("page")) is int and item.get("verdict") in VERDICTS]
    return good, len(given) - len(good)


def _bare(text: str) -> str:
    """Without spaces, and without the marks of comments and emphasis, which nobody copies into a quote the same way."""
    return re.sub(r"[*#`]|//+", "", citations._plain(text))


def compare(items: list[dict], pages: dict[str, Path], sources: dict[str, dict]) -> None:
    """Writes into each item whether its quote is there: `quote_is` on-the-page, on-another-page (with `found_on`) or not-found.
    A source without pages gets the line where the quote starts."""
    for item in items:
        item["source"] = item["source"].removesuffix(".txt")
        if item["source"] not in sources or item["file"] not in pages:
            item["quote_is"] = "not-found"
    for name, source in sources.items():
        mine = [item for item in items if item["source"] == name and "quote_is" not in item]
        if source["pdf"] and mine:
            results = citations.check(source["path"], [{"page": item["page"], "quote": item["quote"]} for item in mine])["citations"]
            for item, result in zip(mine, results):
                found = next((problem.get("found_on") for problem in result["problems"] if problem["kind"] == "quote"), None)
                item["quote_is"] = "on-the-page" if not result["problems"] else "on-another-page" if found else "not-found"
                item.update({"found_on": found} if found else {})
        if source["pdf"] or not mine:
            continue
        lines = [_bare(line) for line in source["text"].splitlines()]
        whole, starts = "".join(lines), [0, *accumulate(map(len, lines))]
        for item in mine:
            quote = _bare(item["quote"])
            at = whole.find(quote) if len(quote) >= citations.SHORTEST_CHINESE else -1
            item["quote_is"] = "on-the-page" if at >= 0 else "not-found"
            item.update({"line": bisect_right(starts, at)} if at >= 0 else {})


def page_review(args) -> dict:
    pages = _pages(args.inputs)
    try:
        sources = _sources(args.source, pages)
    except SourceUnavailable as exc:
        return {"status": "UNAVAILABLE", "detail": str(exc), "_exit_code": 3}
    for path in [*pages.values(), *(item["path"] for item in sources.values())]:
        if (mode := ask.mode_of(path.parent)) != "personal":
            return {"status": "BLOCKED", "_exit_code": 5, "meaning": f"The data mode of the project that holds {path.name} is {mode}; its files go to Codex (OpenAI) only in personal mode."}
    focus = (args.focus or "").strip()
    if blocked := _private(pages, sources, focus):
        return {"status": "BLOCKED", "blocked": blocked, "_exit_code": 5, "meaning": review.NOTHING_SENT}
    report: dict = {"pages": list(pages), "sources": {name: str(item["path"]) for name, item in sources.items()}}
    prompt = prompt_for(pages, sources, focus)
    if args.dry_run:
        return {"status": "DRY_RUN", **report, "prompt": prompt, "meaning": "Nothing was sent."}
    if not args.sources_may_be_sent:
        return {"status": "BLOCKED", **report, "_exit_code": 5, "meaning": "The whole text of these sources goes to Codex (OpenAI). Many specifications and papers "
                "do not allow that. Ask the owner of the documents, then add --sources-may-be-sent; nothing was sent."}
    cli, problem = ask.codex_cli()
    if not cli:
        return {"status": "UNAVAILABLE", "detail": problem, "_exit_code": 3}
    with tempfile.TemporaryDirectory(prefix="agf-page-review-", ignore_cleanup_errors=True) as work:
        folder, scratch = Path(work).resolve() / "pages", Path(work).resolve() / "tmp"
        for new in (folder, scratch):
            new.mkdir()
        review._git(folder, "init", "--quiet")  # Codex does not start in a folder that is not a Git repository
        for name, path in pages.items():
            (folder / name).write_bytes(path.read_bytes())
        for name, item in sources.items():
            (folder / f"{name}.txt").write_text(item["text"], encoding="utf-8")
        environment = {name: os.environ[name] for name in review.KEPT if name in os.environ} | {name: str(scratch) for name in ("TMPDIR", "TEMP", "TMP")}
        argv = [cli, "exec", "--json", "--ephemeral", "--sandbox", "read-only", "-c", 'web_search="disabled"', "-c", f'model_reasoning_effort="{args.effort}"',
                *(["-m", args.model] if args.model else []), "-C", str(folder), "-"]
        started = time.monotonic()
        code, out, err = review._run(argv, prompt, folder, environment, args.timeout)
        report["seconds"] = round(time.monotonic() - started)
        seen = review._events(out)
        report["outside"] = review._elsewhere(seen["commands"], (work, str(Path(work).resolve())))[:20]
    items, unusable = answers(seen["text"])
    compare(items, pages, sources)
    there = Counter(item["quote_is"] for item in items)
    counted = [item for item in items if item["quote_is"] != "not-found"]
    if args.out and seen["text"]:
        Path(args.out).expanduser().write_text((json.dumps(items, ensure_ascii=False, indent=1) if items else seen["text"]) + "\n", encoding="utf-8")
        report["paths"] = {"answer": str(Path(args.out).expanduser().resolve())}
    opened = _opened(seen["outputs"], pages, sources)
    problems = review._failures(code, err, seen["problems"], args.timeout) \
        + ([] if seen["completed"] else ["its turn did not complete"]) + ([] if opened else ["none of its commands printed text of a source, so it opened none"]) \
        + ([] if items else ["its answer holds no list of compared statements"]) + ([] if counted or not items else ["none of its quotes is in the source"])
    failed = code != 0 or not seen["completed"] or not opened or not counted
    # A focus that asked for a number of statements got 140 invented quotes out of 235; without it, in smaller batches, 3 out of 49.
    advice = [f"{there['not-found']} of {len(items)} quotes are not in the sources, so little was compared. Ask again with fewer pages at a time, and take any number of statements out of --focus."] \
        if there["not-found"] * 3 > len(items) else []
    return {"status": "NOT_A_REVIEW" if failed else "REVIEWED", **report, "tokens": seen["tokens"], "compared": len(counted),
            "verdicts": dict(Counter(item["verdict"] for item in counted)), "to_decide": [item for item in counted if item["verdict"] != "ok"],
            "quotes": dict(there), "not_counted": [item for item in items if item["quote_is"] == "not-found"], "unusable_items": unusable,
            "pages_without_a_statement": [name for name in pages if all(item["file"] != name for item in counted)],
            "problems": problems, "next_steps": advice, "_exit_code": 1 if failed else 0,
            "meaning": "Nobody compared the pages with the source; do not write that they were reviewed." if failed else
            "Read the source around each item in to_decide before you change the page: in earlier rounds many were already answered by the page or by the next sentence of the source."}


def register(commands) -> None:
    parser = commands.add_parser("review", help="Another vendor's model (Codex CLI) compares pages with their sources; every quote it gives is looked up")
    parser.add_argument("inputs", nargs="+", metavar="PAGE", help="The pages, as text files")
    parser.add_argument("--source", action="append", required=True, metavar="NAME=FILE", help="A document the pages were written from: PDF, HTML, text or program code (repeatable)")
    parser.add_argument("--sources-may-be-sent", action="store_true", help="You know that the whole text of these documents may go to Codex (OpenAI)")
    parser.add_argument("--focus", help="What to look at first, what is already settled, what is out of scope")
    parser.add_argument("--model", help="A model of the Codex CLI (default: the account's default)")
    parser.add_argument("--effort", choices=["low", "medium", "high"], default="high")
    parser.add_argument("--timeout", type=int, default=1500, help="Seconds for the whole review (default 1500)")
    parser.add_argument("--out", help="Also write the compared statements to this file, as JSON")
    parser.add_argument("--dry-run", action="store_true", help="Check everything and show the prompt; nothing is sent")
    parser.set_defaults(func=page_review)

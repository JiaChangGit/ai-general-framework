"""Where does a text, an animation, a narration or a page look made by a machine? It points at places; it gives no marks.

Until 2026-12-25 it gave a score from 0 to 100. In a blind vote the score did not agree with what the user felt, and texts rewritten
to lower it did not read better to them (studies/records/natural-2026-12-22.md). A mistake (a misread word) blocks, a habit never does."""
from __future__ import annotations

from collections import defaultdict
import html
import json
from pathlib import Path
import re
import subprocess

from . import natural_voice, natural_vote
from .common import AgfError, read_json
from .drafts import HABITS, own_language, sentences

ROOT = Path(__file__).resolve().parent.parent
IMAGE = "agf-impeccable:4.13.16"
LINEAR = (0.0, 0.0, 1.0, 1.0)
LEAST_MOVES = 8
# The habits that models showed more often than people in at least two of five kinds of Chinese text, among those that stand in one sentence.
PLACES = {"不是…而是…": HABITS["不是…而是…"], "三項以上並列": HABITS["三項以上並列"], "引號強調": r"「[^」\n]{1,8}」"}
MEANING = "Places to look at again, not proof of who made it: people write and animate like this too. Change a place only when it reads badly."


def clean(text: str) -> str:
    """Running text of a plain, Markdown or HTML file: no front matter, code, tables, headings, menus and signs."""
    text = re.sub(r"(?s)\A---\n.*?\n---\n", "", text.replace("\r\n", "\n"))
    text = re.sub(r"(?ms)^(```|~~~).*?^\1\s*$", "", text)
    text = re.sub(r"(?is)<!--.*?-->|<(script|style|svg|title|nav|header|footer|table|pre|code|figcaption|button|h[1-6])\b.*?</\1\s*>", "", text)
    text = re.sub(r"(?i)</?(?:p|li|ul|ol|dl|dt|dd|div|section|article|main|aside|details|summary|blockquote|figure|br|hr)\b[^>]*>", "\n", text)
    text = html.unescape(re.sub(r"<[^>\n]+>", "", text))
    lines = [re.sub(r"\*\*|__|`|^\s*(?:[-*>]|\d+\.)\s+", "", line).strip() for line in text.split("\n") if not re.match(r"\s*(?:\||#|===|---)", line)]
    return "\n".join(own_language([line for line in lines if line])).strip()


def half_width(text: str) -> list[str]:
    """English punctuation between two Chinese characters. A model does this through a whole story and no other number shows it (2026-12-25)."""
    return [text[max(0, hit.start() - 6):hit.end() + 6].replace("\n", " ") for hit in re.finditer(r"(?<=[\u4e00-\u9fff」』）》”’])[,;:?!](?=\s*[\u4e00-\u9fff「『（《“‘」』）》”’])", text)]


def text(args) -> dict:
    results, wrong = {}, 0
    for name in args.files:
        body = clean(Path(name).read_text(encoding="utf-8-sig"))
        marks = half_width(body)
        places = {habit: [sentence[:80] for sentence in sentences(body) if re.search(pattern, sentence)] for habit, pattern in PLACES.items()}
        results[name] = {"habits": {habit: {"count": len(found), "places": found[:args.limit]} for habit, found in places.items() if found}}
        if marks:
            wrong += 1
            results[name]["half_width_marks"] = {"count": len(marks), "what": "半形標點夾在中文字中間，要改成全形（，；：？！）", "places": marks[:args.limit]}
    return {"status": "WARN" if wrong else "OK", "files": results, "meaning": MEANING}


def _number(value) -> float:
    while isinstance(value, list):
        value = value[0] if value else 0
    return float(value or 0)


def from_lottie(data: dict) -> list[dict]:
    """Every change between two keyframes of a Lottie file. Holds and unchanged values are not moves."""
    rate, moves = float(data.get("fr") or 30), []

    def walk(node, element: str, name: str) -> None:
        if isinstance(node, list):
            for index, item in enumerate(node):
                walk(item, f"{element}.{index}" if isinstance(item, dict) and "ty" in item else element, name)
        elif isinstance(node, dict):
            keys = node.get("k")
            if isinstance(keys, list) and len(keys) > 1 and all(isinstance(key, dict) and "t" in key for key in keys):
                for one, two in zip(keys, keys[1:]):
                    start, end = one.get("s"), one.get("e", two.get("s"))
                    if one.get("h") or start is None or end is None or start == end or two["t"] <= one["t"]:
                        continue
                    out, into = one.get("o") or {}, one.get("i") or {}
                    easing = (_number(out.get("x")), _number(out.get("y")), _number(into.get("x", 1)), _number(into.get("y", 1))) if out and into else LINEAR
                    moves.append({"element": element, "property": name, "start": one["t"] / rate, "duration": (two["t"] - one["t"]) / rate, "easing": easing,
                                  "from": start, "to": end})
            else:
                for key, item in node.items():
                    if isinstance(item, (dict, list)):
                        walk(item, element, key if len(str(key)) < 4 or name == "" else name)

    walk(data.get("layers", []), "layer", "")
    for asset in data.get("assets", []):
        walk(asset.get("layers", []), "asset", "")
    return moves


def checked(moves, name) -> list[dict]:
    try:
        moves = [{**move, "start": float(move["start"]), "duration": float(move["duration"]), "easing": [float(part) for part in move.get("easing") or LINEAR]} for move in moves or []]
        if any(len(move["easing"]) != 4 for move in moves):
            raise ValueError("an easing has four numbers")
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise AgfError(f"{name}: every move needs start and duration in seconds, and easing as the four numbers of a cubic Bezier curve ({exc})") from exc
    moves = [move for move in moves if move["duration"] > 0]
    if len(moves) < LEAST_MOVES:
        raise AgfError(f"{name}: fewer than {LEAST_MOVES} moves say nothing about habits")
    return moves


def read(path: str | Path) -> list[dict]:
    """A Lottie file, or {"moves": [...]} written by whoever made the animation."""
    data = read_json(path)
    if isinstance(data, dict):
        data = from_lottie(data) if "layers" in data else data.get("moves")
    return checked(data, Path(path).name)


def repeated(moves: list[dict]) -> dict:
    """The length and the gap used most, and when."""
    lengths, gaps, starts = defaultdict(list), defaultdict(list), sorted({round(move["start"], 2) for move in moves})
    for move in moves:
        lengths[round(move["duration"], 2)].append(round(move["start"], 2))
    for one, two in zip(starts, starts[1:]):
        gaps[round(two - one, 2)].append(one)
    result = {}
    for name, group in (("length", lengths), ("gap", gaps)):
        if group:
            value, at = max(group.items(), key=lambda entry: len(entry[1]))
            result[name] = {"seconds": value, "times": len(at), "of": sum(map(len, group.values())), "at": sorted(at)[:12]}
    return result


def motion(args) -> dict:
    moves = read(args.file)
    together = defaultdict(int)
    for move in moves:
        together[round(move["start"], 2)] += 1
    return {"status": "OK", "moves": len(moves), "repeated": repeated(moves), "starts_together": [{"at": at, "moves": count} for at, count in sorted(together.items()) if count > 1][:12],
            "meaning": "repeated: the length and the pause used most, and when. When nearly every move has the same, vary them. " + MEANING}


def voice(args) -> dict:
    samples = natural_voice.read(args.file)
    script = Path(args.script).read_text(encoding="utf-8-sig") if args.script else ""
    heard = read_json(args.heard) if args.heard else {}
    wrong = natural_voice.misread(heard) if args.heard else []
    numbers = {"listen_yourself": heard["digits"], "listen_yourself_why": "Speech recognition writes these numbers the same way however they were read."} if heard.get("digits") else {}
    result = {"status": "MISREAD" if wrong else "OK", "misread": wrong, "words_checked": bool(args.heard), **numbers, "_exit_code": 1 if wrong else 0}
    try:
        measured = natural_voice.measure(samples)
    except AgfError as exc:  # one short sentence, recorded again: too little to measure, but its words can be checked
        if not args.heard:
            raise
        return {**result, "note": str(exc)}
    if script:
        result["characters_a_second"] = round(len(re.findall(r"[\u3400-\u9fff]", script)) / measured["talking"], 1)
    return {**result, "seconds": measured["seconds"], "pauses": measured["pauses"][:args.limit]}


def page(args) -> dict:
    """Impeccable (Apache-2.0) knows the looks of machine-made pages; here it runs in a container without network."""
    target = Path(args.file).resolve()
    if not target.is_file():
        raise AgfError(f"No such page: {target}")
    command = ["docker", "run", "--rm", "--pull", "never", "--network", "none", "--read-only", "--tmpfs", "/tmp", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
               "-v", f"{target.parent}:/work:ro", IMAGE, "detect", "--json", "--no-config", target.name]
    try:
        run = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=120)
        found = json.loads(run.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {"status": "UNAVAILABLE", "summary": f"The container {IMAGE} gave no answer; build it first (docs/packs/natural.md)", "_exit_code": 3}
    grouped: dict = {}
    for item in found:
        entry = grouped.setdefault(item["antipattern"], {"rule": item["name"], "taste": item.get("category") == "slop", "count": 0, "lines": [], "what": item["description"]})
        entry["count"] += 1
        entry["lines"] = (entry["lines"] + [item.get("line")])[:5]
    return {"status": "WARN" if grouped else "OK", "findings": sorted(grouped.values(), key=lambda entry: (not entry["taste"], -entry["count"])),
            "meaning": "taste: a look known from machine-made pages; the others are faults of reading and layout. A page drawn by a script is seen as its file, not as it looks on screen."}


def register(subparsers) -> None:
    group = subparsers.add_parser("natural", help="Point at the places in a text, an animation, a narration or a page that look made by a machine")
    commands = group.add_subparsers(dest="natural_operation", required=True)
    item = commands.add_parser("text", help="Traditional Chinese text: sentences with three habits of models, and half-width punctuation")
    item.add_argument("files", nargs="+")
    item.add_argument("--limit", type=int, default=12, help="How many sentences to show")
    item.set_defaults(func=text)
    item = commands.add_parser("motion", help="Timing of an animation: a Lottie file, or a JSON list of moves")
    item.add_argument("file")
    item.set_defaults(func=motion)
    item = commands.add_parser("voice", help="A narration as 16-bit WAV: misread words, pauses and speed")
    item.add_argument("file")
    item.add_argument("--script", help="The text that should be read, for the speed")
    item.add_argument("--heard", help="What speech recognition heard, from templates/voice/listen.py; a misread word exits with 1")
    item.add_argument("--limit", type=int, default=40, help="How many pauses to show")
    item.set_defaults(func=voice)
    item = commands.add_parser("page", help="An HTML page, with Impeccable in a container without network")
    item.add_argument("file")
    item.set_defaults(func=page)
    item = commands.add_parser("vote", help="Write a blind vote as one HTML page that works offline, and its key")
    item.add_argument("pairs", help='JSON list of questions with "id", "kind", "people" and "machine"; a side holds text, html, audio or image')
    item.add_argument("--output", required=True)
    item.add_argument("--seed", type=int, default=1, help="Another number shuffles the questions and sides another way")
    item.add_argument("--overwrite", action="store_true")
    item.set_defaults(func=natural_vote.make)
    item = commands.add_parser("tally", help="Read the answers of a blind vote against its key")
    item.add_argument("key")
    item.add_argument("--answers", nargs="+", required=True, metavar="NAME=CODE", help="The first voter is the one the others are compared with")
    item.set_defaults(func=natural_vote.tally)

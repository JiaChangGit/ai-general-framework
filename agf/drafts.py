"""Check your own text before someone else does: does a new part contradict a finished one, and has the tone drifted.

Both only count and quote. Whether two statements disagree, and whether a text reads well, is for a reader to judge."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import re
import statistics

from .common import AgfError

# Field and status names as specifications write them: CSTS.RDY, SES, "Invalid Queue Identifier", FwCommit.
NAME = re.compile(r"(?<![A-Za-z0-9_.])(?:[A-Z][A-Z0-9]{1,}(?:\.[A-Z][A-Z0-9]*)*|[A-Z][a-z]+[A-Z][A-Za-z]+|[A-Z][A-Za-z0-9/-]*(?: (?:of|to|by|in|and|or|the|is|not|due|[A-Z][A-Za-z0-9/-]*)){1,9}(?<= [A-Z])?[A-Za-z0-9/-]*)(?![A-Za-z0-9_])")
NOT_NAMES = re.compile(r"[A-Z]\d+|(?:A|An|The|This|If|For|When|With|In|On|At|To|Not) .*")  # Q35 and F101 number things in the text itself
TAIL = re.compile(r"(?: (?:of|to|by|in|and|or|the|is|not|due))+$")

# Habits of machine-written Chinese that can be counted. The kinds follow the collections of speak-human-tw and
# stop-slop (both MIT); none of them is wrong by itself, so they are compared with a text the user approved.
# Which of them people really use less than models is measured in adapters/natural.json (agf make natural text).
HABITS = {
    "段首粗體": r"(?m)^\s*(?:[-*]\s+)?\*\*[^*\n]+\*\*",
    "自問自答的小標": r"(?m)^\s*\*\*[^*\n]*[？?]\*\*",
    "「所以」開頭": r"(?:^|[。！？\n])\s*所以",
    "「因此」「這意味著」": r"因此|這意味著|換句話說|也就是說",
    "不是…而是…": r"(?:不是|並非|不再是|不在於)[^。！？\n]{1,40}?而(?:是|在於)|不(?:僅|只|單|光)(?:僅|是|只是)?[^。！？\n]{1,40}?(?:更|還|也|而且|亦)",
    "「其實」「真正」": r"其實|真正|關鍵在於|本質上|說到底|值得注意",
    "空泛的形容": r"巧妙|貼心|強大|完美|重要的是|至關重要|不可或缺|重要的?(?:意義|角色|里程碑|一環|力量|基石)|關鍵的?(?:角色|時刻|力量|一步)|深遠|多元|全面|顯著|奠定|彰顯|見證|打造|邁向|攜手|賦能|嶄新|獨特|無限|堅實|璀璨|蘊含|承載|交織|底蘊|韌性|脈絡",
    "段落用連接詞開頭": r"(?m)^\s*(?:此外|另外|同時|然而|因此|所以|總之|綜上|總的來說|總而言之|整體而言|與此同時|不僅如此|更重要的是|值得一提|值得注意|隨著|透過|這也|這不僅|從這個角度)",
    "破折號": r"——|—",
    "三項以上並列": r"(?:[^，。、！？\n]{1,14}、){2,}[^，。、！？\n]{1,14}",
    "冒號揭曉": r"[^\n，。]{2,16}：(?=[^\n]{2,})",
    "括號補充": r"（[^）\n]{2,}）",
}


def own_language(lines: list[str]) -> list[str]:
    """In a text with a Chinese and an English edition, the Chinese one: the English half would only repeat it."""
    chinese = [line for line in lines if re.search(r"[\u3400-\u9fff]", line)]
    return chinese if sum(map(len, chinese)) * 5 > sum(map(len, lines)) else lines


def prose(text: str) -> str:
    """Only running text: without front matter, code, drawings, tables, headings, links and field lines."""
    text = re.sub(r"(?s)\A---\n.*?\n---\n", "", text)
    text = re.sub(r"(?ms)^(```|~~~).*?^\1\s*$", "", text)
    text = re.sub(r"(?is)<(script|style|svg)\b.*?</\1\s*>", "", text)
    text = re.sub(r"<[^>\n]+>", "", text)
    text = re.sub(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]|\[([^\]]+)\]\([^)]*\)", lambda found: found.group(1) or found.group(2), text)
    lines = [line for line in text.splitlines() if not re.match(r"\s*(?:\||#|===|---|[a-z-]+: )", line) and " | " not in line]
    return "\n".join(own_language(lines))


def sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[。！？?!])|\n+|(?<=[a-z0-9)]\.)\s+(?=[A-Z])", text) if len(part.strip()) > 3]


def names(text: str) -> dict[str, list[str]]:
    """Each technical name with the sentences it stands in. Tables count here: that is where facts are."""
    text = re.sub(r"(?ms)^(```|~~~).*?^\1\s*$", "", text)
    found: dict = defaultdict(list)
    for sentence in own_language(sentences(re.sub(r"[ \t]*\|[ \t]*", " ｜ ", text))):
        for name in {TAIL.sub("", match.group(0)).strip() for match in NAME.finditer(sentence)}:
            if len(name) > 1 and not NOT_NAMES.fullmatch(name) and sentence not in found[name]:
                found[name].append(sentence)
    return found


def _read(values: list[str]) -> dict[str, str]:
    texts = {}
    for value in values:
        path = Path(value)
        files = sorted(path.rglob("*.md")) if path.is_dir() else [path]
        if not files or not all(file.is_file() for file in files):
            raise AgfError(f"Not a text file or a folder with .md files: {value}")
        for file in files:
            try:
                texts[str(file)] = file.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                raise AgfError(f"Cannot read {file}: {exc}") from exc
    return texts


def compare(args) -> dict:
    """What the finished parts say about the names a new part uses, rarest first: a name in every sentence says little."""
    new, done = _read([args.new]), _read(args.finished)
    done = {path: text for path, text in done.items() if Path(path).resolve() not in {Path(item).resolve() for item in new}}
    if not done:
        raise AgfError("Nothing to compare with: --finished names only the new text itself")
    mine = names("\n".join(new.values()))
    theirs: dict = defaultdict(dict)
    for path, text in done.items():
        for name, where in names(text).items():
            if name in mine:
                theirs[name][path] = where
    wanted = [name.strip() for name in args.name.split(",")] if args.name else None
    order = [name for name in (wanted or sorted(theirs, key=lambda name: (sum(map(len, theirs[name].values())), name)))
             if name in theirs and (wanted or sum(map(len, theirs[name].values())) <= args.common)]
    shown = [{"name": name, "new": mine[name][:args.sentences],
              "finished": {Path(path).name: where[:args.sentences] for path, where in sorted(theirs[name].items())}} for name in order[args.skip:args.skip + args.limit]]
    return {"status": "SHARED_NAMES", "shared": len(order), "too_common": len(theirs) - len(order) if not wanted else 0, "names": shown,
            "meaning": "Read each pair: do they say the same thing? This lists sentences, it does not find contradictions."}


def bold_percent(text: str) -> float:
    """How much of the text is marked bold, in Markdown or HTML. Headings and code do not count; bold from a stylesheet is not seen."""
    text = re.sub(r"(?s)\A---\n.*?\n---\n", "", text)
    text = re.sub(r"(?ms)^(```|~~~).*?^\1\s*$|^#+ .*?$|`[^`\n]+`", "", text)
    text = re.sub(r"(?is)<!--.*?-->|<(script|style|svg|title|h[1-6]|th|dt|code|pre)\b.*?</\1\s*>", "", text)
    bold = [found[1] or found[2] for found in re.findall(r"(?is)<(strong|b)\b[^>]*>(.*?)</\1\s*>|\*\*([^*\n]+)\*\*", text)]

    def size(part: str) -> int:
        return len(re.sub(r"<[^>]+>|\s|\*\*", "", part))

    return round(100 * sum(map(size, bold)) / max(1, size(text)), 1)


def habits(text: str) -> dict:
    body = prose(text)
    size = len(re.sub(r"\s", "", body))
    if size < 200:
        raise AgfError("Less than 200 characters of running text; there is nothing to count")
    lengths = [len(re.sub(r"\s", "", item)) for item in sentences(body)]
    return {"characters": size, "sentence_median": round(statistics.median(lengths)), "sentence_spread": round(statistics.pstdev(lengths)), "bold_percent": bold_percent(text),
            "per_1000": {name: round(len(re.findall(pattern, body)) / size * 1000, 1) for name, pattern in HABITS.items()}}


def tone(args) -> dict:
    texts, approved = _read(args.texts), habits("\n\n".join(_read(args.like).values()))
    result, drifted = {}, 0
    for path, text in texts.items():
        found = habits(text)
        more = {name: f"{value} (approved text: {approved['per_1000'][name]})" for name, value in found["per_1000"].items()
                if value >= approved["per_1000"][name] + args.margin and value >= 2 * approved["per_1000"][name]}
        if approved["sentence_spread"] >= 8 and found["sentence_spread"] < 0.6 * approved["sentence_spread"]:
            more["句子長短太平均"] = f"spread {found['sentence_spread']} (approved text: {approved['sentence_spread']})"
        if found["bold_percent"] >= max(approved["bold_percent"] + 3, 2 * approved["bold_percent"]):
            more["粗體太多"] = f"{found['bold_percent']}% of the text (approved text: {approved['bold_percent']}%)"
        drifted += bool(more)
        result[Path(path).name] = more or "close to the approved text"
    return {"status": "DRIFTED" if drifted else "CLOSE", "approved": approved, "texts": result, "_exit_code": 1 if drifted else 0,
            "meaning": "Counts per 1000 characters compared with a text the user approved. It does not measure whether a text reads well, and a habit is not an error."}


def register(subparsers) -> None:
    group = subparsers.add_parser("draft", help="Compare your own text with finished parts and with a text the user approved")
    commands = group.add_subparsers(dest="draft_operation", required=True)
    item = commands.add_parser("compare", help="What finished parts say about the names a new part uses")
    item.add_argument("new")
    item.add_argument("--finished", nargs="+", required=True, metavar="FILE_OR_FOLDER")
    item.add_argument("--name", help="Only these names, separated by commas")
    item.add_argument("--common", type=int, default=12, help="Leave out names the finished parts use in more sentences than this")
    item.add_argument("--sentences", type=int, default=3)
    item.add_argument("--limit", type=int, default=25)
    item.add_argument("--skip", type=int, default=0)
    item.set_defaults(func=compare)
    item = commands.add_parser("tone", help="Count habits of machine-written Chinese against a text the user approved")
    item.add_argument("texts", nargs="+")
    item.add_argument("--like", nargs="+", required=True, metavar="APPROVED_TEXT")
    item.add_argument("--margin", type=float, default=1.0, help="How many more per 1000 characters count as drift")
    item.set_defaults(func=tone)

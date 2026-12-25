"""What can be counted in Traditional Chinese text that people and models do differently."""
from __future__ import annotations

import html
import re
import statistics

from .drafts import HABITS, own_language, sentences

HAN = re.compile(r"[\u3400-\u9fff]")
ENDS = "。！？!?；;"
PIECE = 300  # characters; counted on longer texts the numbers would depend on the length
LEAST = 200  # characters; below this one sentence more or less changes every number

# A habit can be pointed at. The patterns are those of `agf make text tone`; bold text and small headings are left to it,
# because the texts this was measured on have none.
PLACES = {name: HABITS[name] for name in ("不是…而是…", "「其實」「真正」", "空泛的形容", "三項以上並列", "段落用連接詞開頭", "冒號揭曉", "破折號", "括號補充", "「所以」開頭", "「因此」「這意味著」")}
COUNTED = {
    **PLACES,
    "語氣詞（了、呢、吧）": r"[了呢吧啊嗎嘛罷呀哩]",
    "就、才、又、卻": r"[就才又卻倒便都還很]",
    "我、你、他": r"[我你妳他她]",
    "分號": r"；",
    "問句": r"[^。！？\n]{2,}？",
    "引號強調": r"「[^」\n]{1,8}」",
    "一串「的」": r"[^，。；：！？\n]*?的[^，。；：！？\n]{1,14}的[^，。；：！？\n]{0,14}",
    "比喻": r"如同|彷彿|宛如|猶如|就像|好似|恰似|像是一",
}
# Of these only "models do it more" is a habit of machines. That encyclopedias use more brackets says nothing about a caption.
ONLY_MORE = {*PLACES, "分號", "問句", "引號強調", "一串「的」", "比喻"}


def clean(text: str) -> str:
    """Running text of a plain, Markdown or HTML file: no front matter, code, tables, headings, menus and signs."""
    text = re.sub(r"(?s)\A---\n.*?\n---\n", "", text.replace("\r\n", "\n"))
    text = re.sub(r"(?ms)^(```|~~~).*?^\1\s*$", "", text)
    text = re.sub(r"(?is)<!--.*?-->|<(script|style|svg|title|nav|header|footer|table|pre|code|figcaption|button|h[1-6])\b.*?</\1\s*>", "", text)
    text = re.sub(r"(?i)</?(?:p|li|ul|ol|dl|dt|dd|div|section|article|main|aside|details|summary|blockquote|figure|br|hr)\b[^>]*>", "\n", text)
    text = html.unescape(re.sub(r"<[^>\n]+>", "", text))
    lines = [re.sub(r"\*\*|__|`|^\s*(?:[-*>]|\d+\.)\s+", "", line).strip() for line in text.split("\n") if not re.match(r"\s*(?:\||#|===|---)", line)]
    return "\n".join(own_language([line for line in lines if line])).strip()


def size(text: str) -> int:
    return len(HAN.findall(text))


def spread(lengths: list[float]) -> float:
    """Standard deviation over mean: 0 when all are equally long."""
    return statistics.pstdev(lengths) / statistics.mean(lengths) if len(lengths) > 2 and statistics.mean(lengths) else 0.0


def variety(text: str, window: int = 200) -> float:
    """Share of different neighbouring characters within a moving window: high when no word is allowed to come back."""
    letters = "".join(HAN.findall(text))
    pairs = [letters[index:index + 2] for index in range(len(letters) - 1)]
    if len(pairs) <= window:
        return len(set(pairs)) / max(1, len(pairs))
    parts = [pairs[index:index + window] for index in range(0, len(pairs) - window + 1, window // 2)]
    return statistics.mean(len(set(part)) / window for part in parts)


def pieces(text: str) -> list[str]:
    """A clean text cut at sentence ends into parts of about PIECE characters; a short rest is left out."""
    parts, part = [], ""
    for sentence in re.findall(r"[^。！？!?\n]*[。！？!?\n]+|[^。！？!?\n]+$", text):
        part += sentence
        if size(part) >= PIECE:
            parts.append(part)
            part = ""
    return parts + [part] if size(part) >= LEAST or not parts else parts


def features(text: str) -> dict[str, float]:
    """Counts per 1000 characters, and how even the lengths are, for one piece."""
    total = max(1, size(text))
    found = {name: len(re.findall(pattern, text)) / total * 1000 for name, pattern in COUNTED.items()}
    lengths = [size(part) for part in re.split(f"[{ENDS}\\n]", text) if size(part)]
    clauses = [size(part) for part in re.split(f"[{ENDS}，,：\\n]", text) if size(part)]
    found.update({"句子長短的變化": spread(lengths), "小句長短的變化": spread(clauses), "小句平均長度": statistics.mean(clauses) if clauses else 0.0, "用詞不重複": variety(text)})
    return found


def measure(text: str) -> list[dict[str, float]]:
    return [features(piece) for piece in pieces(clean(text))]


def half_width(text: str) -> list[str]:
    """English punctuation between two Chinese characters. A model does this through a whole story and no other number shows it (2026-12-25)."""
    return [text[max(0, hit.start() - 6):hit.end() + 6].replace("\n", " ") for hit in re.finditer(r"(?<=[\u4e00-\u9fff」』）》”’])[,;:?!](?=\s*[\u4e00-\u9fff「『（《“‘」』）》”’])", text)]


def places(text: str, names) -> list[dict]:
    """The sentences in which the named habits stand."""
    return [{"habit": name, "sentence": sentence[:80]} for sentence in sentences(text) for name in names if name in PLACES and re.search(PLACES[name], sentence)]

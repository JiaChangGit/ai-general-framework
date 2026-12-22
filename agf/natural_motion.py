"""What can be counted in an animation: when each move starts, how long it takes and how it speeds up. Standard library only.

A move is {"element", "property", "start", "duration", "easing": [x1, y1, x2, y2], "from", "to"}; times are seconds.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from .common import AgfError, read_json
from .natural_text import spread

LINEAR = (0.0, 0.0, 1.0, 1.0)
LEAST = 8
# How a move speeds up depends on the tool: the designers' files come from After Effects with its one-click "easy ease",
# models write the curves of CSS. These numbers are shown and never counted.
TOOL = ("同一條快慢曲線的比例", "快慢曲線的種類", "起步和停下一樣快的比例", "等速的比例")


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


def _top_share(values: list) -> float:
    return max(Counter(values).values()) / len(values) if values else 0.0


def checked(moves, name) -> list[dict]:
    try:
        moves = [{**move, "start": float(move["start"]), "duration": float(move["duration"]), "easing": [float(part) for part in move.get("easing") or LINEAR]} for move in moves or []]
        if any(len(move["easing"]) != 4 for move in moves):
            raise ValueError("an easing has four numbers")
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise AgfError(f"{name}: every move needs start and duration in seconds, and easing as the four numbers of a cubic Bezier curve ({exc})") from exc
    moves = [move for move in moves if move["duration"] > 0]
    if len(moves) < LEAST:
        raise AgfError(f"{name}: fewer than {LEAST} moves say nothing about habits")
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


def features(moves: list[dict]) -> dict[str, float]:
    curves = [tuple(round(float(part) * 10) / 10 for part in move["easing"]) for move in moves]
    lengths = [round(move["duration"], 2) for move in moves]
    starts = sorted({round(move["start"], 2) for move in moves})
    gaps = [round(b - a, 2) for a, b in zip(starts, starts[1:])]
    end = max(move["start"] + move["duration"] for move in moves)
    busy, reach = 0.0, 0.0
    for start, stop in sorted((move["start"], move["start"] + move["duration"]) for move in moves):
        busy, reach = busy + max(0.0, stop - max(start, reach)), max(reach, stop)
    even = sum(abs(a - (1 - c)) < 0.12 and abs(b - (1 - d)) < 0.12 and (a, b, c, d) != LINEAR for a, b, c, d in curves)
    return {"同一條快慢曲線的比例": _top_share(curves), "快慢曲線的種類": len(set(curves)) / len(moves) ** 0.5, "起步和停下一樣快的比例": even / len(moves), "等速的比例": curves.count(LINEAR) / len(moves),
            "同一種長度的比例": _top_share(lengths), "動作長短的變化": spread(lengths), "間隔一樣的比例": _top_share(gaps), "間隔長短的變化": spread(gaps),
            "同時開始的比例": 1 - len(starts) / len(moves), "停下來的時間": 1 - busy / end if end else 0.0}

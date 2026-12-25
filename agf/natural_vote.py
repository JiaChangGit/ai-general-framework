"""A blind vote: two works side by side, which one looks more machine-made? And what the answers are worth."""
from __future__ import annotations

import base64
import hashlib
import json
from math import comb
import mimetypes
from pathlib import Path
import random
import re

from .common import AgfError, json_text, read_json, write_text

PAGE = Path(__file__).resolve().parent.parent / "templates/natural/vote.html"
ASK = "哪一份比較像 AI 做的？"
LEAST = 12  # answers both gave, before one voter may stand in for another
AGREE = 0.75


def _side(side: dict, base: Path) -> dict:
    """What the page may show. File names stay out of it: they would give the answer away."""
    shown = {}
    for kind in ("text", "html", "audio", "image"):
        if kind in side:
            shown[kind] = side[kind]
            if kind in ("audio", "image"):
                path = base / side[kind]
                shown[kind] = f"data:{mimetypes.guess_type(path.name)[0] or 'application/octet-stream'};base64,{base64.b64encode(path.read_bytes()).decode()}"
    if not shown:
        raise AgfError("Every side needs text, html, audio or image")
    return shown


def make(args) -> dict:
    """Write the page and, next to it, the key that says which side is the machine's."""
    source, output = Path(args.pairs), Path(args.output)
    questions = read_json(source)
    if not isinstance(questions, list) or any(not isinstance(item, dict) or not {"id", "kind", "people", "machine"} <= set(item) for item in questions):
        raise AgfError('A list is needed; every question has "id", "kind", "people" and "machine"')
    shuffle, shown, key = random.Random(args.seed), [], []
    questions = shuffle.sample(questions, len(questions))
    places: dict = {}  # half of every kind on each side: always choosing the first one must not look like skill
    for item in questions:
        waiting = places.setdefault(item["kind"], [])
        if not waiting:
            waiting += shuffle.sample((0, 1), 2)
        machine = waiting.pop()
        sides = [item["people"], item["people"]]
        sides[machine] = item["machine"]
        shown.append({"ask": item.get("ask", ASK), "hint": item.get("hint", ""), "sides": [_side(side, source.parent) for side in sides]})
        key.append({"id": item["id"], "kind": item["kind"], "machine": machine + 1, "scores": [side.get("score") for side in sides]})
    name = hashlib.sha256(json.dumps(shown, ensure_ascii=False).encode()).hexdigest()[:4]
    data = json.dumps({"name": name, "questions": shown}, ensure_ascii=False).replace("<", "\\u003c")
    write_text(output, PAGE.read_text(encoding="utf-8").replace("/*DATA*/null", data), overwrite=args.overwrite)
    key_file = output.with_suffix(".key.json")
    write_text(key_file, json_text({"name": name, "questions": key}), overwrite=args.overwrite)
    return {"status": "DONE", "page": str(output), "key": str(key_file), "questions": len(key), "next_steps": [f"Give the page to the voter, keep {key_file.name} to yourself, then: agf make natural tally {key_file} --answers NAME={name}-..."]}


def _chance(hits: int, answered: int) -> float:
    """Probability of at least this many hits by guessing."""
    return float(f"{sum(comb(answered, k) for k in range(hits, answered + 1)) / 2 ** answered:.2g}") if answered else 1.0


def _against(key: list[dict], picks: list[int], names=None) -> dict:
    chosen = [(item, pick) for item, pick in zip(key, picks) if pick and (names is None or item["kind"] == names)]
    hits = sum(item["machine"] == pick for item, pick in chosen)
    return {"found_the_machine": hits, "answered": len(chosen), "by_guessing": _chance(hits, len(chosen))}


def tally(args) -> dict:
    """How often each voter found the machine, whether voters agree, and whether the score agrees with them."""
    data = read_json(args.key)
    key, voters = data["questions"], {}
    for given in args.answers:
        found = re.fullmatch(r"\s*([^=]+)=\s*([0-9a-f]{4})-([012\s]+)", given)
        if not found:
            raise AgfError(f"Answers look like NAME={data['name']}-2101...: {given}")
        picks = [int(mark) for mark in re.sub(r"\s", "", found[3])]
        if found[2] != data["name"] or len(picks) != len(key):
            raise AgfError(f"{found[1]}: these answers belong to another page, or some are missing ({len(picks)} of {len(key)})")
        voters[found[1]] = picks
    result = {name: {**_against(key, picks), "kinds": {kind: _against(key, picks, kind) for kind in dict.fromkeys(item["kind"] for item in key)}} for name, picks in voters.items()}
    first, lead = next(iter(voters.items()))
    for name, picks in list(voters.items())[1:]:
        both = [(one, two) for one, two in zip(lead, picks) if one and two]
        same = sum(one == two for one, two in both)
        result[name][f"agrees_with_{first}"] = {"same": same, "of": len(both), "counts": len(both) >= LEAST and same / len(both) >= AGREE}
    scored = [(item["scores"], pick) for item, pick in zip(key, lead) if pick and None not in item["scores"] and item["scores"][0] != item["scores"][1]]
    same = sum((scores[pick - 1] > scores[2 - pick]) for scores, pick in scored)
    return {"status": "DONE", "voters": result, "score_agrees_with": {first: {"same": same, "of": len(scored), "by_guessing": _chance(same, len(scored))}},
            "meaning": f"counts: another voter may stand in for {first} only with at least {LEAST} common answers and {AGREE:.0%} the same. by_guessing: how likely so many hits are by chance."}

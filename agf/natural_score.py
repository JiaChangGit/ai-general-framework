"""Turn measured habits into one number: of 100 works made by people, how many show these habits less than this one.

A work is a list of pieces of about the same length, each a dict of numbers. Nothing here knows about text, motion or
sound. The reference holds quantiles, never the works."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
import statistics

COUNTS = 0.25  # Cliff's delta below this is too small a difference to say anything
STEPS = 20
MANY = 3  # pieces from which on a work is compared with whole works; fewer are compared with single pieces


def delta(models: list[float], people: list[float]) -> float:
    """Cliff's delta: +1 when every model value is above every value of people, -1 the other way round, 0 when they mix."""
    if not models or not people:
        return 0.0
    ordered = sorted(people)
    return sum(bisect_left(ordered, value) - (len(ordered) - bisect_right(ordered, value)) for value in models) / (len(models) * len(ordered))


def quantiles(values: list[float]) -> list[float]:
    ordered = sorted(values)
    return [round(ordered[round(step / STEPS * (len(ordered) - 1))], 4) for step in range(STEPS + 1)]


def place(value: float, ladder: list[float]) -> float:
    """Where a value stands among people's, 0 to 1; ties count half, so a habit nobody has gives the middle."""
    return (bisect_left(ladder, value) + bisect_right(ladder, value)) / (2 * len(ladder))


def _towards(piece: dict, name: str, kept: dict) -> float:
    """0 to 1: how far this piece lies on the side of the models."""
    return place(piece[name], kept["people"]) if kept["delta"] > 0 else 1 - place(piece[name], kept["people"])


def combined(piece: dict, reference: dict) -> float:
    """Mean over the habits, those that separate better weighing more."""
    parts = [(abs(kept["delta"]), _towards(piece, name, kept)) for name, kept in reference["features"].items()]
    weights = sum(weight for weight, _ in parts)
    return sum(weight * value for weight, value in parts) / weights if weights else 0.5


def whole(work: list[dict], reference: dict) -> float:
    return statistics.mean(combined(piece, reference) for piece in work)


def learn(people: list[list[dict]], models: list[list[dict]], names: list[str]) -> dict:
    """How far the two lie apart on each named habit, and how the combined number spreads among people."""
    ours, theirs = ([piece for work in works for piece in work] for works in (people, models))
    kept = {name: {"delta": round(delta([item[name] for item in theirs], [item[name] for item in ours]), 2), "people": quantiles([item[name] for item in ours]),
                   "models_median": round(statistics.median(item[name] for item in theirs), 4)} for name in names}
    usual = {}
    for name in ours[0]:  # also for habits that do not count: where the middle half of people lies, and the middle of the models
        ladder = quantiles([item[name] for item in ours])
        usual[name] = [ladder[STEPS // 4], ladder[STEPS - STEPS // 4], round(statistics.median(item[name] for item in theirs), 4)]
    reference = {"features": kept, "usual": usual, "people": len(people), "models": len(models)}
    reference["pieces"] = quantiles([combined(piece, reference) for piece in ours])
    reference["works"] = quantiles([whole(work, reference) for work in people])
    return reference


def score(work: list[dict], reference: dict) -> int:
    if not reference["features"]:
        return 50
    return round(100 * place(whole(work, reference), reference["works" if len(work) >= MANY else "pieces"]))


def reasons(work: list[dict], reference: dict, least: float = 0.75) -> list[dict]:
    """The habits that lie on the side of the models in the work as a whole, the strongest first."""
    found = []
    for name, kept in reference["features"].items():
        if statistics.mean(_towards(piece, name, kept) for piece in work) >= least:
            found.append({"habit": name, "value": round(statistics.mean(piece[name] for piece in work), 2), "people_usually": [kept["people"][STEPS // 4], kept["people"][STEPS - STEPS // 4]],
                          "models_usually": kept["models_median"], "weight": abs(kept["delta"])})
    return sorted(found, key=lambda entry: -entry["weight"])


def separation(models: list[float], people: list[float]) -> float:
    """Chance that a model's work stands above a person's: 0.5 is guessing, 1.0 is always right."""
    return round((delta(models, people) + 1) / 2, 3)

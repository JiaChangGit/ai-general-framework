"""How machine-made does a text, an animation, a narration or a page look, next to works people made?

The numbers come from adapters/natural.json, which "agf make natural learn" measures. A high number is a reason to look again,
not proof of anything: it warns and never blocks. A misread word in a narration is a mistake and does block."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import random
import subprocess

from . import natural_motion, natural_score, natural_text, natural_voice, natural_vote
from .common import AgfError, json_text, read_json, write_text

ROOT = Path(__file__).resolve().parent.parent
REFERENCE = ROOT / "adapters/natural.json"
WARN = 90
LEAST = 10
TRUST = 0.75  # a reference that tells unseen works apart less often than this gives no score
MEANING = ("score: of 100 works of this kind made by people, how many show these habits less. 90 and more is worth a second look; "
           "it does not tell who made the work, and works of people reach it too (checked.people_at_90).")
IMAGE = "agf-impeccable:4.13.16"


def reference(what: str, kind: str, own: str | None = None) -> dict:
    """The numbers for one kind of work: from the framework, or from a file the user wrote with agf make natural learn."""
    kinds = read_json(Path(own)) if own else read_json(REFERENCE).get(what, {})
    if not isinstance(kinds, dict) or not all(isinstance(item, dict) and {"features", "usual", "checked"} <= set(item) for item in kinds.values()):
        raise AgfError(f"{own or REFERENCE.name} was not written by agf make natural learn")
    if kind not in kinds:
        raise AgfError(f"No kind {kind}; there are: {', '.join(kinds) or 'none'}")
    return kinds[kind]


def _measure(row: dict, base: Path) -> list[dict[str, float]]:
    if "text" in row:
        return natural_text.measure(row["text"])
    if "moves" in row:
        return [natural_motion.features(natural_motion.checked(row["moves"], row["pair"]))]
    path = base / row["file"]
    if path.suffix == ".wav":
        return natural_voice.pieces(natural_voice.read(path))
    return [natural_motion.features(natural_motion.read(path))]


def _learn(rows: list[dict], old: list[str]) -> dict:
    """One reference for every kind: only habits that separate the two there and are not contradicted elsewhere."""
    large, sides = natural_score.COUNTS, {}
    for kind in dict.fromkeys(row["kind"] for row in rows):
        both = [[row["found"] for row in rows if row["kind"] == kind and (row["by"] == "people") == own] for own in (True, False)]
        if min(map(len, both)) >= LEAST // 2:
            sides[kind] = both
    apart = {kind: {name: natural_score.delta([piece[name] for work in models for piece in work], [piece[name] for work in people for piece in work]) for name in people[0][0]}
             for kind, (people, models) in sides.items()}
    result = {}
    for kind, (people, models) in sides.items():
        # The works of people of one kind mostly come from one source and one time. A difference that turns round in another
        # kind, or that no second kind shows, may come from there; so may one that only kinds with old works show (--old).
        kept = []
        for name, value in apart[kind].items():
            same = [other for other in sides if abs(apart[other][name]) >= large and apart[other][name] * value > 0]
            turned = any(abs(apart[other][name]) >= large and apart[other][name] * value < 0 for other in sides)
            if (name not in natural_motion.TOOL + natural_voice.TOOL and (value if name in natural_text.ONLY_MORE else abs(value)) >= large and not turned
                    and len(same) >= min(2, len(sides)) and not set(same) <= set(old)):
                kept.append(name)
        result[kind] = natural_score.learn(people, models, kept)
        result[kind]["not_counted"] = {name: round(value, 2) for name, value in apart[kind].items() if name not in kept}
    return result


def _check(rows: list[dict], old: list[str]) -> dict:
    """Score works nothing was learned from: the other half of the subjects, and every model in turn.

    The habits are chosen anew each time. A person's work and the models' works on one subject stay on the same side."""
    subjects = sorted({row["pair"] for row in rows})
    random.Random(1).shuffle(subjects)
    half, marks, result = set(subjects[::2]), [], {}
    for side in (True, False):
        learned = _learn([row for row in rows if (row["pair"] in half) == side], old)
        marks += [(row["kind"], row["by"] == "people", natural_score.score(row["found"], learned[row["kind"]])) for row in rows if (row["pair"] in half) != side and row["kind"] in learned]
    for kind in dict.fromkeys(row["kind"] for row in rows):
        ours, theirs = [[mark for name, own, mark in marks if name == kind and own == people] for people in (True, False)]
        result[kind] = {"unseen_subjects": natural_score.separation(theirs, ours), "unseen_models": {},
                        **{key: round(sum(mark >= WARN for mark in side) / max(1, len(side)), 2) for key, side in (("people_at_90", ours), ("models_at_90", theirs))}}
    for name in sorted({row["by"] for row in rows} - {"people"}):
        learned = _learn([row for row in rows if row["by"] != name], old)
        for kind in learned:
            tested, people = [[natural_score.whole(row["found"], learned[kind]) for row in rows if row["kind"] == kind and row["by"] == by] for by in (name, "people")]
            if len(tested) >= 3:
                result[kind]["unseen_models"][name.split("/")[-1]] = natural_score.separation(tested, people)
    return result


def learn(args) -> dict:
    """Measure, kind by kind, which habits separate the works of people from those of models."""
    source, skipped = Path(args.works), Counter()
    try:
        rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, ValueError) as exc:
        raise AgfError(f"{source}: one JSON object a line is needed: {exc}") from exc
    if any(not isinstance(row, dict) or not {"kind", "by", "pair"} <= set(row) or not {"text", "moves", "file"} & set(row) for row in rows):
        raise AgfError('Every row needs "kind", "by" ("people" or the name of a model), "pair" (the subject) and one of "text", "moves", "file"')
    for row in rows:
        try:
            row["found"] = _measure(row, source.parent)
        except AgfError as exc:
            skipped[str(exc).split(": ", 1)[-1]] += 1
    rows = [row for row in rows if "found" in row]
    count = Counter((row["kind"], row["by"] == "people") for row in rows)
    few = {kind: [count[kind, True], count[kind, False]] for kind in dict.fromkeys(row["kind"] for row in rows) if min(count[kind, True], count[kind, False]) < LEAST}
    if few or not rows:
        raise AgfError(f"At least {LEAST} works of people and {LEAST} of models are needed for every kind; found {few or 'none'}; skipped {dict(skipped)}")
    result, tested = _learn(rows, args.old), _check(rows, args.old)
    for kind, item in result.items():
        item["checked"] = tested[kind]
        item["by"] = dict(Counter(row["by"].split("/")[-1] for row in rows if row["kind"] == kind and row["by"] != "people"))
    if args.output:
        write_text(args.output, json_text(result), overwrite=args.overwrite)
    alone = {"note": "Only one kind of work: no second kind shows whether a difference comes from people and models or from where the works were collected."} if len(result) == 1 else {}
    return {"status": "DONE", "skipped": dict(skipped), "output": args.output, **alone,
            "kinds": {kind: {"people": item["people"], "models": item["models"], "gives_a_score": item["checked"]["unseen_subjects"] >= TRUST, "checked": item["checked"],
                             "habits": {name: kept["delta"] for name, kept in item["features"].items()}} for kind, item in result.items()}}


def _judge(work: list[dict], learned: dict) -> dict:
    """The score and its reasons; no score where the reference itself could not tell unseen works apart."""
    apart = learned["checked"]["unseen_subjects"]
    if apart < TRUST:
        return {"score": None, "why": f"No score: this reference tells works it has not seen apart in {apart:.0%} of cases (50% is guessing, {TRUST:.0%} is needed). Compare the numbers under measured."}
    return {"score": natural_score.score(work, learned), "why": natural_score.reasons(work, learned)}


def _status(score: int | None) -> str:
    return "WARN" if score is not None and score >= WARN else "OK"


def text(args) -> dict:
    learned, results, warned = reference("text", args.kind, args.reference), {}, 0
    for name in args.files:
        body = natural_text.clean(Path(name).read_text(encoding="utf-8-sig"))
        marks = natural_text.half_width(body)
        wrong = {"half_width_marks": {"count": len(marks), "what": "半形標點夾在中文字中間，要改成全形（，；：？！）", "places": marks[:args.limit]}} if marks else {}
        warned += bool(marks)
        if natural_text.size(body) < natural_text.LEAST:
            results[name] = {"score": None, "why": f"Less than {natural_text.LEAST} Chinese characters: too short for a score", "places": natural_text.places(body, natural_text.PLACES)[:args.limit], **wrong}
            continue
        parts = natural_text.pieces(body)
        work = [natural_text.features(part) for part in parts]
        found = _judge(work, learned)
        habits = [name for name, kept in learned["features"].items() if name in natural_text.PLACES]
        ranked = sorted(((natural_score.score([piece], learned), part) for piece, part in zip(work, parts)), key=lambda entry: -entry[0])
        found["most_machine_like"] = [{"score": mark, "begins": " ".join(part.split())[:40]} for mark, part in ranked[:3] if len(parts) > 1 and mark >= WARN]
        found["places"] = natural_text.places(body, habits)[:args.limit]
        found["characters"] = natural_text.size(body)
        warned += _status(found["score"]) == "WARN"
        results[name] = {**found, **wrong}
    return {"status": "WARN" if warned else "OK", "kind": args.kind, "files": results, "checked": learned["checked"], "meaning": MEANING}


def motion(args) -> dict:
    learned, moves = reference("motion", args.kind, args.reference), natural_motion.read(args.file)
    found = natural_motion.features(moves)
    result = _judge([found], learned)
    return {"status": _status(result["score"]), "moves": len(moves), **result, "repeated": natural_motion.repeated(moves),
            "shown_only": {name: round(found[name], 2) for name in natural_motion.TOOL}, "checked": learned["checked"], "meaning": MEANING}


def voice(args) -> dict:
    learned, samples = reference("voice", args.kind, args.reference), natural_voice.read(args.file)
    script = Path(args.script).read_text(encoding="utf-8-sig") if args.script else ""
    heard = read_json(args.heard) if args.heard else {}
    wrong = natural_voice.misread(heard) if args.heard else []
    numbers = {"listen_yourself": heard["digits"], "listen_yourself_why": "Speech recognition writes these numbers the same way however they were read."} if heard.get("digits") else {}
    try:
        measured = natural_voice.measure(samples)
    except AgfError as exc:  # one short sentence, recorded again: too little to measure, but its words can be checked
        if not args.heard:
            raise
        return {"status": "MISREAD" if wrong else "OK", "misread": wrong, "words_checked": True, **numbers, "score": None, "note": str(exc), "_exit_code": 1 if wrong else 0}
    result = _judge(natural_voice.pieces(samples), learned)
    if script:
        result["characters_a_second"] = round(natural_text.size(script) / measured["talking"], 1)
    return {"status": "MISREAD" if wrong else _status(result["score"]), "misread": wrong, "words_checked": bool(args.heard), **numbers, **result,
            "seconds": measured["seconds"], "pauses": measured["pauses"][:args.limit], "measured": {
                name: {"value": round(value, 2), "people_usually": [round(end, 2) for end in learned["usual"][name][:2]], "models_usually": round(learned["usual"][name][2], 2)}
                for name, value in measured["features"].items() if name not in natural_voice.TOOL},
            "checked": learned["checked"], "meaning": MEANING, "_exit_code": 1 if wrong else 0}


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
    group = subparsers.add_parser("natural", help="Compare a text, an animation, a narration or a page with works people made")
    commands = group.add_subparsers(dest="natural_operation", required=True)
    item = commands.add_parser("text", help="Traditional Chinese text: a score from 0 to 100 and the sentences behind it")
    item.add_argument("files", nargs="+")
    item.add_argument("--kind", default="explain", help="news, explain, speech, essay or story (default: explain)")
    item.add_argument("--limit", type=int, default=12, help="How many sentences to show")
    item.set_defaults(func=text)
    item = commands.add_parser("motion", help="Timing of an animation: a Lottie file, or a JSON list of moves")
    item.add_argument("file")
    item.set_defaults(func=motion)
    item = commands.add_parser("voice", help="A narration as 16-bit WAV: pauses, speed, pitch and loudness")
    item.add_argument("file")
    item.add_argument("--script", help="The text that should be read, for the speed")
    item.add_argument("--heard", help="What speech recognition heard, from templates/voice/listen.py; a misread word exits with 1")
    item.add_argument("--limit", type=int, default=40, help="How many pauses to show")
    item.set_defaults(func=voice)
    for kind, name in (("motion", "vector"), ("voice", "narration")):
        commands.choices[kind].add_argument("--kind", default=name, help=f"A kind of your own --reference (default: {name})")
    for kind in ("text", "motion", "voice"):
        commands.choices[kind].add_argument("--reference", metavar="FILE", help="Compare with your own works instead: the --output of agf make natural learn")
    item = commands.add_parser("page", help="An HTML page, with Impeccable in a container without network")
    item.add_argument("file")
    item.set_defaults(func=page)
    item = commands.add_parser("vote", help="Write a blind vote as one HTML page that works offline, and its key")
    item.add_argument("pairs", help='JSON list of questions with "id", "kind", "people" and "machine"; a side holds text, html, audio or image, and may hold its score')
    item.add_argument("--output", required=True)
    item.add_argument("--seed", type=int, default=1, help="Another number shuffles the questions and sides another way")
    item.add_argument("--overwrite", action="store_true")
    item.set_defaults(func=natural_vote.make)
    item = commands.add_parser("tally", help="Read the answers of a blind vote against its key")
    item.add_argument("key")
    item.add_argument("--answers", nargs="+", required=True, metavar="NAME=CODE", help="The first voter is the one the others are compared with")
    item.set_defaults(func=natural_vote.tally)
    item = commands.add_parser("learn", help="Measure the reference from your own collection of works by people and by models")
    item.add_argument("works", help='JSON lines with "kind", "by", "pair" and "text", "moves" or "file"')
    item.add_argument("--old", nargs="*", default=[], metavar="KIND", help="Kinds whose works of people are all old: a habit counts there only when another kind shows it too")
    item.add_argument("--output")
    item.add_argument("--overwrite", action="store_true")
    item.set_defaults(func=learn)

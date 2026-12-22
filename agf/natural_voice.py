"""What can be counted in a recording of speech: pauses, speed, pitch and loudness. Reads 16-bit WAV with the standard library."""
from __future__ import annotations

from array import array
from difflib import SequenceMatcher
import math
from operator import mul
from pathlib import Path
import statistics
import sys
import wave

from .common import AgfError
from .natural_text import spread

RATE = 8000
STEP = 80  # 10 ms
MAX_SECONDS = 600
QUIET = 35  # decibels as counted here; speech lies between 60 and 75, silence and faint hiss below this
PIECE = 25  # seconds
TOOL = ("停頓裡的聲音", "音量的變化", "每句音量的變化")  # the room, the microphone and the mixing, not the way of reading


def read(path: str | Path) -> list[float]:
    """The recording as one channel of 8000 samples a second."""
    try:
        with wave.open(str(path), "rb") as source:
            if source.getsampwidth() != 2:
                raise AgfError(f"{path}: only 16-bit WAV can be read (ffmpeg -i IN -ac 1 -ar 16000 -sample_fmt s16 OUT.wav)")
            rate, channels = source.getframerate(), source.getnchannels()
            samples = array("h", source.readframes(min(source.getnframes(), rate * MAX_SECONDS)))
    except (wave.Error, EOFError) as exc:
        raise AgfError(f"{path}: not a WAV file ({exc}); convert it first: ffmpeg -i IN -ac 1 -ar 16000 -sample_fmt s16 OUT.wav") from exc
    if sys.byteorder == "big":
        samples.byteswap()
    if rate < RATE:
        raise AgfError(f"{path}: {rate} samples a second is too few; at least {RATE} are needed")
    width, count = rate / RATE * channels, int(len(samples) / channels / rate * RATE)
    return [sum(part) / len(part) for part in (samples[int(i * width):max(int(i * width) + 1, int((i + 1) * width))] for i in range(count))]


def _loudness(samples: list[float]) -> list[float]:
    """Decibels of every 10 ms."""
    return [10 * math.log10(sum(map(mul, part, part)) / STEP + 1e-3) for part in (samples[i:i + STEP] for i in range(0, len(samples) - STEP + 1, STEP))]


def _runs(speech: list[bool]) -> list[tuple[bool, int, int]]:
    runs, start = [], 0
    for index in range(1, len(speech) + 1):
        if index == len(speech) or speech[index] != speech[start]:
            runs.append((speech[start], start, index))
            start = index
    return runs


def _pitch(samples: list[float], at: int) -> float | None:
    """Pitch in semitones above 55 Hz around one sample, or None where the voice has none."""
    part = samples[at:at + 320]
    if len(part) < 320:
        return None
    mean = sum(part) / 320
    part = [value - mean for value in part]
    whole = sum(map(mul, part, part))
    if whole < 320 * 100:
        return None
    best, score, scores = 0, 0.0, {}
    for lag in range(18, 115):  # 440 to 70 Hz
        value = sum(map(mul, part, part[lag:])) / (320 - lag) * 320 / whole
        scores[lag] = value
        if value > score:
            best, score = lag, value
    if score < 0.6 or best in (18, 114):
        return None
    for shorter in (4, 3, 2):  # the same wave fits several periods as well: prefer the shortest
        lag = round(best / shorter)
        if lag >= 19 and max(scores[lag - 1], scores[lag], scores[min(114, lag + 1)]) > 0.9 * score:
            best = max((lag - 1, lag, min(113, lag + 1)), key=scores.get)
            break
    left, middle, right = scores.get(best - 1, 0.0), scores[best], scores.get(best + 1, 0.0)
    shift = (left - right) / (2 * (left - 2 * middle + right)) if left - 2 * middle + right else 0.0
    return 12 * math.log2(RATE / (best + max(-0.5, min(0.5, shift))) / 55)


def measure(samples: list[float]) -> dict:
    """Pauses with their times, and the numbers people and machines may differ in."""
    loud = _loudness(samples)
    if len(loud) < 300:
        raise AgfError("Less than three seconds of sound; there is nothing to measure")
    level = sorted(loud)[int(len(loud) * 0.9)]
    if level < QUIET:
        raise AgfError("No speech was found: the recording is silent or almost silent")
    speech = [value > level - 25 for value in loud]
    # A gap below 0.12 s belongs to a consonant; a sound below 0.06 s is a click or a breath.
    for wanted, least in ((False, 12), (True, 6)):
        for kind, start, stop in _runs(speech):
            if kind == wanted and stop - start < least and 0 < start and stop < len(speech):
                speech[start:stop] = [not wanted] * (stop - start)
    runs = _runs(speech)
    while runs and not runs[0][0]:
        runs.pop(0)
    while runs and not runs[-1][0]:
        runs.pop()
    if not runs:
        raise AgfError("No speech was found in the recording")
    pauses = [(start / 100, (stop - start) / 100) for kind, start, stop in runs if not kind]
    spoken = [(start, stop) for kind, start, stop in runs if kind]
    seconds, talk = (runs[-1][2] - runs[0][1]) / 100, sum(stop - start for start, stop in spoken) / 100
    phrases, contour = [], []
    for start, stop in spoken:
        tones = [tone for tone in (_pitch(samples, at * STEP) for at in range(start, stop, 2)) if tone is not None]
        contour += tones
        if len(tones) >= 15:
            phrases.append(tones)
    lengths = [length for _, length in pauses]

    result = {
        "停頓長短的變化": spread(lengths), "停頓的長度": statistics.median(lengths) if lengths else 0.0, "每分鐘停頓": len(pauses) / seconds * 60, "停頓占的時間": 1 - talk / seconds,
        "一口氣長短的變化": spread([(stop - start) / 100 for start, stop in spoken]),
        "音高的變化": statistics.pstdev(contour) if len(contour) > 20 else 0.0,
        "每句平均音高的變化": statistics.pstdev([statistics.mean(tones) for tones in phrases]) if len(phrases) > 2 else 0.0,
        "每句起伏大小的變化": spread([statistics.pstdev(tones) for tones in phrases]),
        "音量的變化": statistics.pstdev([value for value, on in zip(loud, speech) if on]),
        "每句音量的變化": statistics.pstdev([statistics.mean(loud[start:stop]) for start, stop in spoken if stop - start > 20] or [0.0]),
        "停頓裡的聲音": statistics.median([value - level for value, on in zip(loud[runs[0][1]:runs[-1][2]], speech[runs[0][1]:runs[-1][2]]) if not on] or [0.0]),
    }
    return {"seconds": round(seconds, 2), "talking": round(talk, 2), "pauses": [{"at": round(at, 2), "seconds": round(length, 2)} for at, length in pauses], "features": result}


def pieces(samples: list[float]) -> list[dict]:
    """The numbers of every PIECE seconds; a short rest is left out."""
    step = PIECE * RATE
    parts = [samples[at:at + step] for at in range(0, len(samples), step)]
    return [measure(part)["features"] for part in parts if len(part) >= 0.6 * step or len(parts) == 1]


def misread(data: dict) -> list[dict]:
    """Where the words heard sound different from the words written. Same sound with another character is the listener's spelling."""
    try:
        written, heard = data["script"], data["heard"]
        sounds = [[str(word["sound"]).rstrip("012345") for word in words] for words in (written, heard)]
    except (KeyError, TypeError) as exc:
        raise AgfError("--heard needs the file written by templates/voice/listen.py: script and heard, each a list of text and sound") from exc
    found = []
    for kind, a, b, c, d in SequenceMatcher(None, *sounds, autojunk=False).get_opcodes():
        pairs = [(word["text"], other["text"]) for word, other in zip(written[a:b], heard[c:d])] if b - a == d - c else []
        # The same character looked up in another phrase, or one of the three characters read "de", says nothing about the reader.
        if kind != "equal" and not (pairs and all(one == other or {one, other} <= set("的地得") for one, other in pairs)):
            around = heard[min(c, len(heard) - 1)] if heard else {}
            found.append({"written": "".join(word["text"] for word in written[a:b]), "heard": "".join(word["text"] for word in heard[c:d]),
                          "after": "".join(word["text"] for word in written[max(0, a - 6):a]), "at": around.get("at")})
    return found

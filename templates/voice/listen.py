"""listen.py SCRIPT.txt VOICE.wav HEARD.json [more threes] : write down what a listener hears, with the sound of every word.

Runs in the container of this folder, without network. `agf make natural voice VOICE.wav --script SCRIPT.txt --heard HEARD.json`
compares the sounds, so another character with the same sound is not a mistake."""
import json
import re
import sys

import librosa
import numpy
from faster_whisper import WhisperModel
from pypinyin import Style, lazy_pinyin

from plain import simplified

DIGITS = "零一二三四五六七八九"
CREDITS = ("请不吝点赞", "谢谢观看", "谢谢大家观看", "感谢观看", "字幕由", "字幕提供", "中文字幕")  # what this listener writes under music with no voice


def number(digits: str) -> str:
    """How a whole number below 10000 is read; longer ones digit by digit."""
    if len(digits) > 4 or digits.startswith("0"):
        return "".join(DIGITS[int(digit)] for digit in digits)
    read, gap = "", False
    for digit, unit in zip(digits, ("千", "百", "十", "")[-len(digits):]):
        if digit == "0":
            gap = True
        else:
            read += ("零" if gap and read else "") + DIGITS[int(digit)] + unit
            gap = False
    return (read[1:] if read.startswith("一十") else read) or "零"


def words(text: str, at=None, like: str = "") -> list[dict]:
    """Every Chinese character with its reading in this sentence, every other word as it is spelled.

    A year or a code is read digit by digit. The listener writes 1969 for both ways, so `like`, the script, decides."""
    def read(found):
        digit_by_digit = "".join(DIGITS[int(digit)] for digit in found[0])
        return digit_by_digit if digit_by_digit in like.replace("〇", "零") else number(found[0])

    text = re.sub(r"\d+", read, text.replace("〇", "零"))
    result = []
    for part in re.findall(r"[\u3400-\u9fff]+|[A-Za-z]+", text):
        if re.match(r"[A-Za-z]", part):
            result.append({"text": part, "sound": part.lower()})
        else:
            plain = simplified(part)  # one spelling for both sides: the readings are looked up by phrase
            sounds = lazy_pinyin(plain, style=Style.TONE3, neutral_tone_with_five=True)
            result += [{"text": sign, "sound": sound} for sign, sound in zip(part if len(part) == len(plain) else plain, sounds)]
    return [{**word, "at": at} for word in result] if at is not None else result


def without_credits(found: list[dict], script: str) -> tuple[list[dict], str]:
    """The words of the last piece without the closing credits the listener made up, and what was cut off."""
    signs, plain = [at for at, word in enumerate(found) for _ in word["text"]], simplified("".join(word["text"] for word in found))
    if len(plain) == len(signs):
        for credit in CREDITS:
            if credit in plain and credit not in simplified(script):
                cut = signs[plain.index(credit)]
                return found[:cut], "".join(word["text"] for word in found[cut:])
    return found, ""


def load():
    """The listener on the graphics card, or on the processor where there is none (slower)."""
    try:
        model = WhisperModel("/models/whisper", device="cuda", compute_type="float16", local_files_only=True)
        list(model.transcribe(numpy.zeros(16000, dtype="float32"), language="zh")[0])
        return model
    except (RuntimeError, ValueError):
        return WhisperModel("/models/whisper", device="cpu", compute_type="int8", local_files_only=True)


def main(model, script: str, voice: str, output: str) -> None:
    with open(script, encoding="utf-8-sig") as source:
        text = source.read()
    sound = librosa.load(voice, sr=16000, mono=True)[0]
    segments = list(model.transcribe(sound, language="zh", word_timestamps=True, vad_filter=True, condition_on_previous_text=False)[0])
    heard, invented, digits = [], "", []
    for segment in segments:
        times = [(word.word, round(word.start, 2)) for word in segment.words or []]
        found, position, spoken = words(segment.text, like=text), 0, "".join(word for word, _ in times)
        starts = [start for piece, start in times for _ in piece]
        # The listener writes 2024 for both ways of reading it, so nobody has checked which one was spoken.
        digits += [{"text": found_number[0], "at": starts[found_number.start()]} for found_number in re.finditer(r"\d{2,}", spoken)]
        for word in found:  # the time of the piece in which the word stands; numbers were written out, so search from the last place
            place = spoken.find(word["text"], position)
            here = place if place >= 0 else position
            if here < len(starts):
                word["at"] = starts[here]
            position = place + len(word["text"]) if place >= 0 else position
        if segment is segments[-1]:
            found, invented = without_credits(found, text)
        heard += found
    with open(output, "w", encoding="utf-8") as target:
        json.dump({"script": words(text), "heard": heard, "text": "".join(segment.text for segment in segments), "invented": invented, "digits": digits}, target, ensure_ascii=False)


if __name__ == "__main__":
    listener, names = load(), sys.argv[1:]
    for at in range(0, len(names) - 2, 3):
        main(listener, *names[at:at + 3])

"""One spelling for the voice model and for the listener: simplified characters, letter for letter, words unchanged."""
import re

import opencc

CONVERT = opencc.OpenCC("tw2s")
# OpenCC keeps 著 everywhere. It is read zhu in these words only; anywhere else it is the particle 着.
WORK = re.compile("(?<![显名原编巨论专合土卓昭遗译])著(?![名作者述称录])")


def simplified(text: str) -> str:
    # 坏 is already simplified (broken); OpenCC takes it for the old word for an unfired brick and writes 坯, which is read pi.
    return WORK.sub("着", "坏".join(CONVERT.convert(part) for part in text.split("坏")))

"""speak.py SCRIPT.txt OUT.wav "VOICE DESCRIPTION" [SEED] : read a script aloud with a voice nobody has.

Runs in the container of this folder, without network. The voice is made from the description (VoxCPM2 "voice design");
it is never made from a recording of a person. Every paragraph is read in one go, so that its melody holds together; the
first one gives the voice for the rest. A line such as [1.2] is a pause of that many seconds."""
import re
import sys

import numpy
import soundfile
import torch
from voxcpm import VoxCPM

from plain import simplified

PAUSE = 0.7  # seconds between paragraphs without a mark of their own


def quiet_ends(sound, rate):
    """Cut the silence before and after, so that only the pauses of the script count."""
    loud = numpy.flatnonzero(numpy.abs(sound) > 0.01 * numpy.abs(sound).max())  # a soft consonant may start before that
    return sound[max(0, loud[0] - rate // 12):loud[-1] + rate // 8]


def load():
    """The model, built in half precision on the graphics card: built the usual way it first fills 9 GB of memory."""
    if torch.cuda.is_available():
        for kind in (torch.nn.Linear, torch.nn.Embedding):
            def build(self, *args, first=kind.__init__, **options):
                first(self, *args, **{"dtype": torch.bfloat16, "device": "cuda", **options})
            kind.__init__ = build
    return VoxCPM.from_pretrained("/models/VoxCPM2", load_denoiser=False, optimize=False)


def main(script: str, output: str, voice: str, seed: str = "1", model=None) -> None:
    with open(script, encoding="utf-8-sig") as source:
        parts = [line.strip() for line in source if line.strip()]
    model = model or load()
    rate, sounds, first = model.tts_model.sample_rate, [], None
    for part in parts:
        mark = re.fullmatch(r"\[(\d+(?:\.\d+)?)\]", part)
        if mark:
            sounds.append(numpy.zeros(int(float(mark[1]) * rate), dtype="float32"))
            continue
        part = simplified(part)  # the model learned mostly from simplified characters and misreads some traditional ones
        torch.manual_seed(int(seed))
        if sounds and sounds[-1].any():
            sounds.append(numpy.zeros(int(PAUSE * rate), dtype="float32"))
        sound = quiet_ends(numpy.asarray(model.generate(text=f"({voice}){part}" if voice else part, reference_wav_path=first, cfg_value=2.0, inference_timesteps=10), dtype="float32"), rate)
        if first is None:
            first = "/tmp/voice.wav"
            soundfile.write(first, sound, rate)
        sounds.append(sound)
    soundfile.write(output, numpy.concatenate(sounds), rate, subtype="PCM_16")


if __name__ == "__main__":
    main(*sys.argv[1:5])

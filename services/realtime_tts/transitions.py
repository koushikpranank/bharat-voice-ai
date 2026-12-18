"""Keep a natural quiet boundary between completed phrases without overlapping words."""
import io

import numpy as np
import soundfile as sf

from services.audio import wav_bytes
from services.realtime_tts.engine import Audio
from services.standard_voice.delivery import edge_silence


def boundary_audio(audio, previous_quiet, gap=.18, *, smooth_edges=False):
    samples, rate = sf.read(io.BytesIO(audio.wav), dtype="float32")
    fade = min(round(rate * .004), len(samples) // 2) if smooth_edges else 0
    if fade > 1:
        # Meet silence at zero amplitude and zero envelope slope. Keep every
        # sample and avoid overlapping the last word with the next word.
        ramp = (.5 - .5 * np.cos(np.linspace(0, np.pi, fade))).astype(np.float32)
        samples[:fade] *= ramp
        samples[-fade:] *= ramp[::-1]
    head = edge_silence(samples, rate) / rate
    tail = edge_silence(samples, rate, True) / rate
    needed = max(0, gap - previous_quiet - head) if previous_quiet is not None else 0
    if not needed and not fade:
        return audio, tail
    count = round(needed * rate)
    return Audio(wav_bytes(np.pad(samples, (count, 0)), rate), len(samples) / rate + count / rate), tail

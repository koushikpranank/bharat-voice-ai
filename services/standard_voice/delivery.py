"""Audible delivery controls, without inferring emotion or changing spoken words."""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Delivery:
    length_scale: float
    noise_scale: float
    noise_w_scale: float
    volume: float
    leading_seconds: float = 0
    trailing_seconds: float = 0
    sentence_gap_seconds: float = 0
    fade_seconds: float = 0


DELIVERIES = {
    "natural": Delivery(1.0, .667, .8, 1.0),
    "calm": Delivery(1.10, .55, .65, .55, .12, .18, .32, .006),
    "warm": Delivery(1.04, .55, .65, .62, .10, .16, .26, .006),
    "empathetic": Delivery(1.16, .5, .6, .50, .14, .22, .40, .006),
}

# These checkpoints have different baseline speaking rates. The lower-register
# voice needs more duration to avoid making a calm request faster than normal speech.
CALM_LENGTH_SCALES = {"Venkatesh": 1.55, "Padmavathi": 1.10}


def edge_silence(samples, rate, reverse=False):
    """Approximate quiet edge in 10 ms RMS frames; not a speech/emotion detector."""
    samples = samples[::-1] if reverse else samples
    frame = max(1, round(rate * .01))
    threshold = max(.0001, float(np.max(np.abs(samples))) * .0158)
    for start in range(0, len(samples), frame):
        if np.sqrt(np.mean(samples[start:start+frame] ** 2)) > threshold:
            return start
    return len(samples)


def join_sentences(chunks, rate, delivery):
    """Keep existing quiet boundaries; add only the missing breathing space."""
    profile = DELIVERIES[delivery]
    pieces = []
    previous = None
    for chunk in chunks:
        current = np.asarray(chunk, dtype=np.float32).reshape(-1).copy()
        if not current.size:
            continue
        if not np.isfinite(current).all():
            raise ValueError("Invalid generated samples")
        fade = min(round(rate * profile.fade_seconds), len(current) // 2)
        if fade:
            ramp = np.linspace(0, 1, fade, dtype=np.float32)
            current[:fade] *= ramp
            current[-fade:] *= ramp[::-1]
        if previous is not None and profile.sentence_gap_seconds:
            quiet = edge_silence(previous, rate, True) + edge_silence(current, rate)
            needed = max(0, round(profile.sentence_gap_seconds * rate) - quiet)
            if needed:
                pieces.append(np.zeros(needed, dtype=np.float32))
        pieces.append(current)
        previous = current
    if not pieces:
        raise ValueError("No generated audio")
    samples = np.concatenate(pieces)
    if profile.leading_seconds or profile.trailing_seconds:
        before = max(0, round(profile.leading_seconds * rate) - edge_silence(samples, rate))
        after = max(0, round(profile.trailing_seconds * rate) - edge_silence(samples, rate, True))
        samples = np.pad(samples, (before, after))
    return samples

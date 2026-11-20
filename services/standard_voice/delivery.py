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
    "calm": Delivery(1.0, .50, .60, .70, .04, .08, .16, .006),
    "warm": Delivery(.97, .50, .60, .72, .04, .08, .14, .006),
    "empathetic": Delivery(1.04, .50, .60, .65, .06, .10, .22, .006),
}

# Duration is controlled independently of mood. Brisk is calibrated against the
# studio's short Telugu greeting, not by clipping words or changing playback rate.
CALM_LENGTH_SCALES = {"Venkatesh": 1.0, "Padmavathi": 1.10}
DEFAULT_PACE = 1.4


def deep_clear(samples, rate, *, soft=False):
    """A mild low-mid lift and presence lift; preserves pitch and duration."""
    # A short symmetric FIR avoids shifting formants, resampling or runtime DSP
    # dependencies. Windowed-sinc low passes provide smooth complementary bands.
    taps = min(129, 2 * ((len(samples) - 1) // 2) + 1)
    positions = np.arange(taps) - taps // 2
    def lowpass(hz):
        kernel = 2 * hz / rate * np.sinc(2 * hz / rate * positions) * np.hamming(taps)
        return kernel / kernel.sum()
    body = np.convolve(samples, lowpass(300), mode="same")
    rumble = np.convolve(samples, lowpass(65), mode="same")
    presence = np.convolve(samples, lowpass(3800) - lowpass(1700), mode="same")
    body_gain = .34 if soft else .26
    result = samples + body_gain * (body - rumble) + (.10 if soft else .12) * presence
    if soft:
        result -= .08 * (samples - np.convolve(samples, lowpass(5000), mode="same"))
    peak = float(np.max(np.abs(result)))
    if peak > .95:
        result *= .95 / peak
    return result.astype(np.float32)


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
    """Bound excess edge silence, retaining 60 ms around detected speech."""
    profile = DELIVERIES[delivery]
    pieces = []
    previous = None
    for chunk in chunks:
        current = np.asarray(chunk, dtype=np.float32).reshape(-1).copy()
        if not current.size:
            continue
        if not np.isfinite(current).all():
            raise ValueError("Invalid generated samples")
        if delivery != "natural":
            guard = round(.06 * rate)
            before = max(0, edge_silence(current, rate) - guard)
            after = max(0, edge_silence(current, rate, True) - guard)
            if before + after < len(current):
                current = current[before:len(current)-after if after else None]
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

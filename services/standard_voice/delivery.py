"""Piper timing, dynamics and tone controls that preserve the supplied words."""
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
    body_gain: float = 0
    presence_gain: float = 0
    active_rms: float = 0


DELIVERIES = {
    "natural": Delivery(1.0, .667, .8, 1.0),
    "calm": Delivery(1.0, .50, .60, .70, .04, .08, .16, .006),
    "warm": Delivery(.97, .50, .60, .72, .04, .08, .14, .006),
    "empathetic": Delivery(1.04, .50, .60, .65, .06, .10, .22, .006),
    "happy": Delivery(.98, .53, .63, .74, .04, .08, .15, .006,
                      body_gain=.02, presence_gain=.04, active_rms=.182),
    "excited": Delivery(.94, .56, .65, .76, .03, .08, .14, .006,
                        body_gain=0, presence_gain=.06, active_rms=.190),
    "sad": Delivery(1.08, .47, .56, .67, .05, .09, .20, .007,
                     body_gain=0, presence_gain=-.02, active_rms=.153),
    "angry": Delivery(.96, .53, .63, .76, .04, .08, .14, .006,
                      body_gain=.05, presence_gain=.04, active_rms=.192),
}

# Duration is controlled independently of mood. Brisk is calibrated against the
# studio's short Telugu greeting, not by clipping words or changing playback rate.
CALM_LENGTH_SCALES = {"Venkatesh": 1.0, "Padmavathi": 1.10}
DEFAULT_PACE = 1.4


def shape_tone(samples, rate, body_gain, presence_gain, *, soften=False):
    # Complementary FIR bands keep the original pitch and avoid adding sub-bass rumble.
    taps = min(129, 2 * ((len(samples) - 1) // 2) + 1)
    positions = np.arange(taps) - taps // 2

    def lowpass(hz):
        kernel = 2 * hz / rate * np.sinc(2 * hz / rate * positions) * np.hamming(taps)
        return kernel / kernel.sum()

    body = np.convolve(samples, lowpass(330) - lowpass(65), mode="same")
    presence = np.convolve(samples, lowpass(3800) - lowpass(1700), mode="same")
    result = samples + body_gain * body + presence_gain * presence
    if soften:
        result -= .08 * (samples - np.convolve(samples, lowpass(5000), mode="same"))
    return result


def deep_clear(samples, rate, *, soft=False):
    """Light presence shaping with minimal low-frequency lift."""
    result = shape_tone(samples, rate, .03, .10, soften=False)
    peak = float(np.max(np.abs(result)))
    if peak > .95:
        result *= .95 / peak
    return result.astype(np.float32)


def express_emotion(samples, rate, profile):
    if not profile.active_rms:
        return samples
    result = shape_tone(samples, rate, profile.body_gain, profile.presence_gain)
    peak = float(np.max(np.abs(result)))
    if peak < .0001:
        return samples
    active = result[np.abs(result) >= peak * .05]
    rms = float(np.sqrt(np.mean(active ** 2)))
    result *= float(np.clip(profile.active_rms / rms, .94, 1.06))
    # A soft knee preserves differences in loudness without output clipping.
    magnitude = np.abs(result)
    over = magnitude > .70
    result[over] = np.sign(result[over]) * (.70 + .25 * np.tanh((magnitude[over] - .70) / .25))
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


def smooth_delivery_boundaries(chunks, rate, deliveries):
    """Ease adjacent sentence levels and tone without overlapping speech."""
    chunks = [chunk.copy() for chunk in chunks]
    for index, (before, after) in enumerate(zip(deliveries, deliveries[1:])):
        if before == after:
            continue

        left, right = chunks[index:index + 2]
        end = len(left) - edge_silence(left, rate, reverse=True)
        start = edge_silence(right, rate)
        window = min(round(.24 * rate), end // 3, (len(right) - start) // 3)
        if window < 2:
            continue

        tail = left[end - window:end]
        head = right[start:start + window]
        levels = np.array([np.sqrt(np.mean(tail ** 2)), np.sqrt(np.mean(head ** 2))])
        if levels.min() < .0001:
            continue
        # Head and tail meet halfway in dB, with a bounded correction for natural emphasis.
        gain_db = float(np.clip(10 * np.log10(levels[1] / levels[0]), -3, 3))
        ramp = .5 - .5 * np.cos(np.linspace(0, np.pi, window))
        earlier, later = DELIVERIES[before], DELIVERIES[after]
        body = (later.body_gain - earlier.body_gain) / 2
        presence = (later.presence_gain - earlier.presence_gain) / 2
        for segment, curve, direction in ((tail, ramp, 1), (head, ramp[::-1], -1)):
            adjusted = shape_tone(segment, rate, direction * body, direction * presence)
            segment[:] = (segment + (adjusted - segment) * curve) * 10 ** (direction * gain_db * curve / 20)
        np.clip(left, -.98, .98, out=left)
        np.clip(right, -.98, .98, out=right)
    return chunks


def join_sentences(chunks, rate, delivery, *, pause_ms=None):
    """Bound excess edge silence, retaining 60 ms around detected speech."""
    profile = DELIVERIES[delivery]
    gap = profile.sentence_gap_seconds if pause_ms is None else pause_ms / 1000
    pieces = []
    previous = None
    for chunk in chunks:
        current = np.asarray(chunk, dtype=np.float32).reshape(-1).copy()
        if not current.size:
            continue
        if not np.isfinite(current).all():
            raise ValueError("Invalid generated samples")
        if delivery != "natural" or pause_ms is not None:
            guard = round(min(.06, gap / 2) * rate) if pause_ms is not None else round(.06 * rate)
            before = max(0, edge_silence(current, rate) - guard)
            after = max(0, edge_silence(current, rate, True) - guard)
            if before + after < len(current):
                current = current[before:len(current)-after if after else None]
        fade = min(round(rate * profile.fade_seconds), len(current) // 2)
        if fade:
            ramp = np.linspace(0, 1, fade, dtype=np.float32)
            current[:fade] *= ramp
            current[-fade:] *= ramp[::-1]
        if previous is not None and gap:
            quiet = edge_silence(previous, rate, True) + edge_silence(current, rate)
            needed = max(0, round(gap * rate) - quiet)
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

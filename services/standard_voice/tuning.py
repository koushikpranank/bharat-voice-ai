"""Optional Playground controls for generated Piper audio."""
import io
import re
import subprocess

import imageio_ffmpeg
import numpy as np
import soundfile as sf
from fastapi import HTTPException
from pydantic import BaseModel, Field

from services.audio import wav_bytes
from services.providers import Speech
from services.standard_voice.delivery import shape_tone


class SpeechTuning(BaseModel):
    target_wpm: int | None = Field(default=None, ge=95, le=195)
    pause_ms: int | None = Field(default=None, ge=60, le=500)
    gain_db: float = Field(default=0, ge=-12, le=6, allow_inf_nan=False)
    bass_db: float = Field(default=0, ge=-6, le=6, allow_inf_nan=False)
    clarity_db: float = Field(default=0, ge=-6, le=6, allow_inf_nan=False)
    fillers: int = Field(default=0, ge=0, le=2)


def count_words(text):
    return sum(any(char.isalnum() for char in word) for word in text.split())


def add_fillers(sentences, level):
    """Insert at most two short Telugu hesitations, preserving all original words."""
    spoken = list(sentences)
    if not level or count_words(" ".join(sentences)) < 5:
        return spoken, 0
    eligible = [i for i, sentence in enumerate(sentences)
                if count_words(sentence) >= 3 and sentence.lstrip()[0].isalnum()
                and not re.match(r"^(?:అం|హ్మ్|అంటే)[,\s]", sentence.lstrip())]
    if not eligible:
        return spoken, 0
    first = eligible[0]
    spoken[first] = "అం, " + spoken[first]
    if level == 2 and len(eligible) > 1 and count_words(" ".join(sentences)) >= 20:
        second = eligible[len(eligible) // 2]
        spoken[second] = "హ్మ్, " + spoken[second]
        return spoken, 2
    return spoken, 1


def tune_audio(speech, tuning, words):
    samples, rate = sf.read(io.BytesIO(speech.audio), dtype="float32")
    if tuning.target_wpm and words:
        actual_wpm = words * 60 * rate / len(samples)
        # Keep time stretching within a conservative range for intelligibility.
        factor = min(2.0, max(.5, tuning.target_wpm / actual_wpm))
        if abs(factor - 1) > .025:
            try:
                result = subprocess.run(
                    [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error",
                     "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "pipe:0",
                     "-af", f"atempo={factor:.6f}", "-f", "f32le", "pipe:1"],
                    input=samples.astype("<f4").tobytes(), capture_output=True, check=True, timeout=20,
                )
                adjusted = np.frombuffer(result.stdout, dtype="<f4")
                if adjusted.size and np.isfinite(adjusted).all():
                    samples = adjusted
            except (OSError, RuntimeError, subprocess.SubprocessError):
                raise HTTPException(503, "Local pacing adjustment failed") from None
    if tuning.bass_db or tuning.clarity_db:
        samples = shape_tone(samples, rate, 10 ** (tuning.bass_db / 20) - 1, 10 ** (tuning.clarity_db / 20) - 1)
    if tuning.gain_db:
        samples = samples * 10 ** (tuning.gain_db / 20)
    magnitude = np.abs(samples)
    over = magnitude > .82
    if over.any():
        samples = samples.copy()
        samples[over] = np.sign(samples[over]) * (.82 + .16 * np.tanh((magnitude[over] - .82) / .16))
    return Speech(wav_bytes(samples, rate), rate, speech.model_version)

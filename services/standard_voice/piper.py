import asyncio
import importlib.util
import io
import re
import wave
from pathlib import Path

import soundfile as sf
from fastapi import HTTPException

from services.providers import Speech
from services.standard_voice.delivery import (
    CALM_LENGTH_SCALES,
    DEFAULT_PACE,
    DELIVERIES,
    deep_clear,
    express_emotion,
    join_sentences,
)
from services.standard_voice.pronunciation import apply_pronunciations, spoken_spans


class StandardTeluguVoice:
    def __init__(self, settings):
        self.path = Path(settings.standard_voice_model_path) if settings.standard_voice_model_path else None
        self.voice_name = "Venkatesh" if self.path and "venkatesh" in self.path.name else "Padmavathi"
        self.label = f"{self.voice_name} · Telugu"
        self.voice = None
        self.lock = asyncio.Lock()

    @property
    def configured(self):
        return bool(self.path and self.path.is_file() and Path(str(self.path) + ".json").is_file()
                    and importlib.util.find_spec("piper"))

    async def synthesize(self, text, language, *, delivery="calm", pace=DEFAULT_PACE, tone="deep_clear", pause_ms=None, pronunciations=()):
        if language != "te-IN":
            raise HTTPException(422, "The standard voice supports Telugu. Select Telugu or use a configured cloned voice.")
        if not text.strip():
            raise HTTPException(422, "Enter Telugu text to speak")
        if delivery not in DELIVERIES:
            raise HTTPException(422, "Choose a supported delivery profile")
        if not .8 <= pace <= 1.5 or tone not in {"original", "deep_clear"}:
            raise HTTPException(422, "Choose a supported pace and tone")
        options = {"pause_ms": pause_ms} if pause_ms is not None else {}
        spoken = apply_pronunciations(text.strip(), pronunciations)
        async with self.lock:
            return await asyncio.to_thread(self._synthesize, spoken, delivery, pace, tone, **options)

    def _synthesize(self, text, delivery="calm", pace=DEFAULT_PACE, tone="deep_clear", *, pause_ms=None):
        if not self.configured:
            raise HTTPException(503, "Standard Telugu voice is not installed. Run scripts/setup_standard_voice.py, then restart the API.")
        try:
            from piper import PiperVoice, SynthesisConfig
            profile = DELIVERIES[delivery]
            soft = self.voice_name == "Padmavathi"
            length = (CALM_LENGTH_SCALES[self.voice_name]*profile.length_scale/DELIVERIES["calm"].length_scale
                      if delivery != "natural" else profile.length_scale) / pace
            soft_baseline = soft and delivery != "natural" and not profile.active_rms
            config = SynthesisConfig(length_scale=length,
                                     noise_scale=.45 if soft_baseline else profile.noise_scale,
                                     noise_w_scale=.55 if soft_baseline else profile.noise_w_scale,
                                     volume=profile.volume * (.94 if soft and delivery != "natural" else 1.))
            if self.voice is None:
                self.voice = PiperVoice.load(str(self.path), use_cuda=False)
            spans = spoken_spans(text)
            if any(language == "en" for language, _ in spans):
                samples, rate = self._read_mixed(text, config, delivery, pause_ms)
            else:
                chunks = list(self.voice.synthesize(text, syn_config=config))
                rates = {chunk.sample_rate for chunk in chunks}
                if len(rates) != 1:
                    raise ValueError("Inconsistent generated sample rates")
                rate = rates.pop()
                samples = join_sentences(
                    (chunk.audio_float_array for chunk in chunks), rate, delivery, pause_ms=pause_ms,
                )
            if tone == "deep_clear":
                samples = deep_clear(samples, rate, soft=soft)
            samples = express_emotion(samples, rate, profile)
            output = io.BytesIO()
            sf.write(output, samples, rate, format="WAV", subtype="PCM_16")
            raw = output.getvalue()
            with wave.open(io.BytesIO(raw), "rb") as audio:
                if audio.getnframes() == 0 or audio.getsampwidth() != 2:
                    raise ValueError("Empty or invalid generated audio")
                rate = audio.getframerate()
            if len(raw) > 32 * 1024 * 1024:
                raise ValueError("Generated audio exceeds output limit")
            model = f"piper/te_IN-{self.voice_name.lower()}-medium@7a6c333ec560f0e688371adc2fbb7bbe105028c6"
            return Speech(raw, rate, f"{model}/{delivery}/pace-{pace:g}/{tone}")
        except (ImportError, OSError, RuntimeError, ValueError, wave.Error):
            raise HTTPException(503, "Local Telugu speech failed. Check the installed Piper runtime and model files.") from None

    def _read_mixed(self, text, config, delivery, pause_ms):
        # Synthesize complete sentences with one checkpoint and one pace.
        # Splitting at each script change discards word context and causes
        # artificial pauses. English uses Piper's existing English phonemizer.
        rate = self.voice.config.sample_rate
        paragraphs = []
        for paragraph in re.split(r"\n\s*\n", text):
            chunks = list(self.voice.synthesize(paragraph.strip(), syn_config=config))
            if chunks:
                paragraphs.append(join_sentences(
                    (chunk.audio_float_array for chunk in chunks), rate, delivery, pause_ms=pause_ms,
                ))
        if len(paragraphs) == 1:
            return paragraphs[0], rate
        return join_sentences(paragraphs, rate, delivery, pause_ms=max(pause_ms or 0, 300)), rate

"""Pinned local CPU bilingual inference with a fixed speaker for every sentence."""
import asyncio
import hashlib
import importlib.util
from functools import lru_cache
from pathlib import Path

import numpy as np
from fastapi import HTTPException

from services.audio import wav_bytes
from services.speech_types import Speech
from services.standard_voice.delivery import DELIVERIES, express_emotion
from services.standard_voice.pronunciation import apply_pronunciations
from services.standard_voice.tuning import SpeechTuning, count_words, tune_audio

REVISION = "8fd92e3956163815892f6adcf7e3aae91e70272b"
SOURCE_SHA256 = "2a991b3a08cc1a3c797891948c117a6395c4cc1079eca56ab1a98cfffa166ba7"
REQUIRED = ("config.yaml", "tokenizer.model", "prefix.safetensors", "voices/voices.json",
            "voices/voices.safetensors", "onnx/voices/frame_int8.onnx", "onnx/voices/step_int8.onnx",
            "onnx/decoder_int8.onnx", "hima_onnx/__init__.py", "text/normalize.py", "text/indic_languages.py")


@lru_cache(maxsize=1)
def load_model(root):
    source = root / "hima_onnx/__init__.py"
    if hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise RuntimeError("Bilingual runtime differs from the reviewed source")
    spec = importlib.util.spec_from_file_location("bharat_hima_runtime", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.OnnxTTS(str(root), precision="int8", threads=4)


class BilingualVoice:
    def __init__(self, root, name):
        self.root = Path(root)
        self.voice_name = name
        self.label = f"{name} · Telugu + English"

    @property
    def configured(self):
        return all((self.root / file).is_file() for file in REQUIRED)

    async def synthesize(self, text, language, *, delivery="calm", pace=1.0, tone="original",
                         pause_ms=None, pronunciations=()):
        if language != "te-IN" or delivery not in DELIVERIES:
            raise HTTPException(422, "Select Telugu for bilingual Telugu and English speech")
        text = apply_pronunciations(text, pronunciations)
        return await asyncio.to_thread(self._synthesize, text, delivery, pace, pause_ms)

    def _synthesize(self, text, delivery, pace, pause_ms):
        try:
            model = load_model(self.root)
            samples = model.say(text, voice=self.voice_name, seed=1729,
                                pause=pause_ms / 1000 if pause_ms is not None else .18)
            if not samples.size or not np.isfinite(samples).all():
                raise ValueError("Invalid bilingual audio")
            # Retain the model's native spectral balance and speaker identity.
            samples = express_emotion(samples, 24000, DELIVERIES[delivery])
            speech = Speech(wav_bytes(samples, 24000), 24000,
                            f"hima-tts-nano-te-int8@{REVISION}/{self.voice_name}/{delivery}")
            if pace != 1.0:
                duration = len(samples) / 24000
                target = round(count_words(text) * 60 / duration * pace)
                speech = tune_audio(speech, SpeechTuning(target_wpm=min(195, max(95, target))), count_words(text))
            return speech
        except (ImportError, OSError, RuntimeError, ValueError) as error:
            raise HTTPException(503, "Bilingual voice failed. Check its local runtime and model files.") from error

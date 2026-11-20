"""Selectable local stock voices; each selection uses its own checkpoint and cache."""
import asyncio
from pathlib import Path
from types import SimpleNamespace

from fastapi import HTTPException

from services.standard_voice.piper import StandardTeluguVoice


class StandardVoiceLibrary:
    def __init__(self, settings):
        primary = StandardTeluguVoice(settings)
        self.default_voice = primary.voice_name.lower() if primary.path else "venkatesh"
        base = Path(__file__).resolve().parents[2]/"data/models/piper-te"
        paths = {
            "venkatesh": getattr(settings,"standard_male_voice_model_path",str(base/"te_IN-venkatesh-medium.onnx")),
            "padmavathi": getattr(settings,"standard_female_voice_model_path",str(base/"te_IN-padmavathi-medium.onnx")),
        }
        self.voices = {key: StandardTeluguVoice(SimpleNamespace(standard_voice_model_path=path))
                       for key,path in paths.items()}
        if primary.path:
            self.voices[self.default_voice] = primary
        self.label = self.voices[self.default_voice].label
        self.lock = asyncio.Lock()

    @property
    def configured(self):
        return any(voice.configured for voice in self.voices.values())

    @property
    def options(self):
        return [{"id": key, "label": voice.label, "name": voice.voice_name,
                 "presentation": "male" if key == "venkatesh" else "female",
                 "description": "Clear, lower-register delivery with a brisk pace." if key == "venkatesh"
                    else "Gentler delivery with warmth, clear words and concise pauses.",
                 "configured": voice.configured,"default_pace": 1.4 if key == "venkatesh" else 1.15,
                 "default_tone":"deep_clear"} for key,voice in self.voices.items()]

    async def synthesize(self, text, language, *, voice=None, delivery="calm", pace=None, tone="deep_clear"):
        key = voice or self.default_voice
        if key not in self.voices:
            raise HTTPException(422,"Choose Venkatesh or Padmavathi")
        selected = self.voices[key]
        if not selected.configured:
            raise HTTPException(503, f"{selected.voice_name} is not installed. Run scripts/setup_standard_voice.py --voice {key} --add-only, then restart the API.")
        selected_pace = pace if pace is not None else (1.4 if key == "venkatesh" else 1.15)
        async with self.lock:
            return await selected.synthesize(text,language,delivery=delivery,pace=selected_pace,tone=tone)

"""Selectable local stock voices; each selection uses its own checkpoint and cache."""
import asyncio
import io
from pathlib import Path
from types import SimpleNamespace

import soundfile as sf
from fastapi import HTTPException

from services.audio import wav_bytes
from services.bilingual_voice.model import BilingualVoice
from services.providers import Speech
from services.standard_voice.delivery import join_sentences, smooth_delivery_boundaries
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
        if getattr(settings, "piper_service_url", ""):
            from services.standard_voice.remote_piper import RemotePiperVoice
            self.voices = {key: RemotePiperVoice(settings, value) for key, value in self.voices.items()}
        self.bilingual = {}
        root = getattr(settings, "bilingual_voice_model_path", "")
        if getattr(settings, "realtime_tts_url", ""):
            from services.realtime_tts.client import RemoteBilingualVoice
            self.bilingual = {name.lower(): RemoteBilingualVoice(settings, name) for name in ("Srinivas", "Bhavana")}
            if root and (Path(root) / "custom/promotion-reference.json").is_file():
                self.bilingual["promotion_reference"] = RemoteBilingualVoice(settings, "Promotion Reference")
            self.voices.update(self.bilingual)
            self.default_voice = "srinivas"
        elif root:
            self.bilingual = {name.lower(): BilingualVoice(root, name) for name in ("Bhavana", "Srinivas")}
            self.voices.update(self.bilingual)
        self.label = self.voices[self.default_voice].label
        self.lock = asyncio.Lock()

    @property
    def configured(self):
        return any(voice.configured for voice in self.voices.values())

    @property
    def options(self):
        piper_options = [{"id": key, "label": voice.label, "name": voice.voice_name,
                 "presentation": "male" if key == "venkatesh" else "female",
                 "description": "Clear, lower-register delivery with a brisk pace." if key == "venkatesh"
                    else "Gentler delivery with warmth, clear words and concise pauses.",
                 "configured": voice.configured,"default_pace": 1.4 if key == "venkatesh" else 1.15,
                 "default_tone":"deep_clear"} for key,voice in self.voices.items() if key not in self.bilingual]
        bilingual_options = [
            {"id": key, "label": voice.label, "name": voice.voice_name,
             "presentation": "female" if key in {"bhavana", "promotion_reference"} else "male",
             "description": "Reference-conditioned promotional preview; accent needs listening review." if key == "promotion_reference" else "Bilingual Telugu and English in one speaker. Preview voice.",
             "configured": voice.configured, "default_pace": 1.0, "default_tone": "original"}
            for key, voice in self.bilingual.items()
        ]
        return piper_options + bilingual_options

    async def synthesize(self, text, language, *, voice=None, delivery="calm", pace=None, tone="deep_clear", pause_ms=None, pronunciations=(), phrase_mode="conversation", seed=None, phrase_pause_ms=None, sentence_gap_ms=None):
        key = voice or self.default_voice
        if key not in self.voices:
            raise HTTPException(422,"Choose an installed speaking voice")
        selected = self.voices[key]
        if not selected.configured:
            raise HTTPException(503, f"{selected.voice_name} is not installed. Run scripts/setup_standard_voice.py --voice {key} --add-only, then restart the API.")
        selected_pace = pace if pace is not None else next(option["default_pace"] for option in self.options if option["id"] == key)
        if key in self.bilingual and getattr(selected, "settings", None) is not None:
            return await selected.synthesize(text, language, delivery=delivery, pace=selected_pace,
                                             tone=tone, pause_ms=pause_ms, pronunciations=pronunciations,
                                             phrase_mode=phrase_mode, **({"seed": seed} if seed is not None else {}),
                                             **({"phrase_pause_ms": phrase_pause_ms} if phrase_pause_ms is not None else {}),
                                             **({"sentence_gap_ms": sentence_gap_ms} if sentence_gap_ms is not None else {}))
        if seed is not None:
            raise HTTPException(422, "This saved take requires the dedicated bilingual worker")
        if getattr(selected, "remote", False):
            return await selected.synthesize(text, language, delivery=delivery, pace=selected_pace, tone=tone,
                                             pause_ms=pause_ms, pronunciations=pronunciations)
        async with self.lock:
            return await selected.synthesize(
                text, language, delivery=delivery, pace=selected_pace, tone=tone,
                pause_ms=pause_ms, pronunciations=pronunciations,
            )


    async def synthesize_passage(self, sentences, deliveries, language, *, pause_ms=None, **options):
        speech = [await self.synthesize(sentence, language, delivery=profile, **options)
                  for sentence, profile in zip(sentences, deliveries, strict=True)]
        samples = [sf.read(io.BytesIO(part.audio), dtype="float32")[0] for part in speech]
        rate = speech[0].sample_rate
        samples = smooth_delivery_boundaries(samples, rate, deliveries)
        combined = join_sentences(samples, rate, "calm", pause_ms=pause_ms)
        version = speech[0].model_version.rsplit("/", 3)[0]
        return Speech(wav_bytes(combined, rate), rate, version + "/contextual")

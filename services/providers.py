"""Replaceable model interfaces. No fake providers exist in application runtime."""
import asyncio
import io
from dataclasses import dataclass
from math import ceil
from pathlib import Path
from typing import Protocol

import httpx
import soundfile as sf
from fastapi import HTTPException

from services.language import LANGUAGES
from services.speech_input import RecognitionIssue
from services.speech_types import Speech
from services.whisper_decoder import encoder_frame_limit, load_whisper


@dataclass
class Transcript:
    text: str
    language_code: str
    confidence: float


class STT(Protocol):
    async def transcribe(self, audio: bytes, language: str | None, *, spelling_hints: str | None = None) -> Transcript: ...


class LLM(Protocol):
    async def respond(self, text: str, language: str, history: list, tenant_id: str,
                      *, delivery_intent: str | None = None) -> str: ...


class TTS(Protocol):
    async def synthesize(self, text: str, language: str, reference: bytes, transcript: str,
                         *, reference_language: str | None = None) -> Speech: ...


class UnavailableSTT:
    async def transcribe(self, audio, language, *, spelling_hints=None, quick=False):
        raise HTTPException(503, "STT unavailable: configure a pinned faster-whisper snapshot")


class WhisperSTT:
    def __init__(self, settings):
        self.settings = settings
        self.model = None
        self.lock = asyncio.Lock()

    async def transcribe(self, audio, language, *, spelling_hints=None, quick=False):
        async with self.lock:
            return await asyncio.to_thread(self._transcribe, audio, language, spelling_hints, quick)

    def _transcribe(self, audio, language, spelling_hints=None, quick=False):
        try:
            if self.model is None:
                path = Path(self.settings.whisper_model_path)
                if not self.settings.whisper_model_path or not path.is_dir():
                    raise HTTPException(503, "ASR requires an existing pinned local checkpoint directory")
                self.model = load_whisper(
                    path, self.settings.whisper_device, self.settings.whisper_compute_type,
                    cpu_threads=getattr(self.settings, "whisper_cpu_threads", 0),
                )
            if not self.model.model.is_multilingual:
                raise HTTPException(503, "ASR requires a multilingual checkpoint; English-only checkpoints are not supported")
            # Keep the chosen source language: auto-detection can mistake an English
            # greeting for the language of the whole recording. Never ask for translation
            # or pass recognition through an LLM, transliterator or spelling replacement.
            duration = sf.info(io.BytesIO(audio)).duration if quick and language else 0
            short_turn = 0 < duration <= 8
            # Keep the full recording plus trailing context, trimming only the
            # remaining silence from Whisper's 30-second encoder input.
            minimum = round(getattr(self.settings, "whisper_min_encoder_seconds", 0) * 100)
            frame_limit = encoder_frame_limit.set(max(minimum, 2 * ceil((duration + 2.5) * 50)) if short_turn else None)
            options = {"max_new_tokens": 96, "no_repeat_ngram_size": 5} if short_turn else {}
            profile = getattr(self.settings, "whisper_spoken_profile", "legacy")
            beam = 1 if short_turn else 5
            if short_turn and profile in {"balanced", "accuracy"}:
                # Telugu byte/subword sequences can exceed 96 tokens in a short turn.
                # Text-only decoding avoids spending work on unused timestamp tokens.
                options.update(max_new_tokens=256, without_timestamps=True)
                beam = 3 if profile == "accuracy" else 1
            try:
                segments, info = self.model.transcribe(
                    io.BytesIO(audio), language=language[:2] if language else None,
                    task="transcribe", multilingual=False, vad_filter=True,
                    beam_size=beam, temperature=0.0,
                    condition_on_previous_text=False, chunk_length=15,
                    hotwords=spelling_hints.strip() if spelling_hints else None, **options,
                )
                text = " ".join(s.text.strip() for s in segments).strip()
            finally:
                encoder_frame_limit.reset(frame_limit)
            locale = next((key for key, value in LANGUAGES.items() if value["code"] == info.language), None)
            if not locale:
                raise HTTPException(422, "Detected language unsupported; choose a supported language manually")
            if not language and info.language_probability < .7:
                raise HTTPException(422, "Language detection uncertain; choose a language manually")
            if not text:
                raise RecognitionIssue("no_speech", "The recording contains no recognizable speech. Check the input meter, speak clearly, and try again.")
            return Transcript(text, language or locale, info.language_probability)
        except ImportError:
            raise HTTPException(503, "ASR extra is not installed") from None


class WorkerTTS:
    def __init__(self, settings):
        self.settings = settings

    async def synthesize(self, text, language, reference, transcript, *, reference_language=None, pace=None):
        if not self.settings.tts_worker_url or not self.settings.tts_worker_key:
            raise HTTPException(503, "TTS unavailable: configure a compatible reference-voice worker")
        try:
            async with httpx.AsyncClient(timeout=self.settings.model_timeout_seconds) as client:
                result = await client.post(self.settings.tts_worker_url.rstrip("/") + "/synthesize",
                    headers={"Authorization": "Bearer " + self.settings.tts_worker_key},
                    data={"text": text, "language_code": language, "reference_transcript": transcript,
                          **({"pace": str(pace)} if pace is not None else {}),
                          "reference_language_code": reference_language or language},
                    files={"reference": ("reference.wav", reference, "audio/wav")})
            if result.status_code == 422:
                detail = result.json().get("detail")
                if isinstance(detail, str) and len(detail) <= 300:
                    raise HTTPException(422, detail)
            if result.status_code != 200:
                raise HTTPException(503, "TTS worker rejected or failed synthesis; check private worker logs")
            if len(result.content) > 32 * 1024 * 1024:
                raise HTTPException(502, "TTS output exceeds audio limit")
            audio, rate = sf.read(io.BytesIO(result.content))
            if len(audio) == 0 or rate != 24000:
                raise HTTPException(502, "TTS worker returned invalid output audio metadata")
            return Speech(result.content, rate, result.headers.get("X-Model-Version", "unreported"))
        except (httpx.HTTPError, RuntimeError, ValueError):
            raise HTTPException(503, "TTS worker unavailable or returned invalid audio") from None


class Providers:
    def __init__(self, settings):
        from services.reasoning import OllamaLLM
        from services.sentiment import LocalSentiment
        from services.standard_voice.library import StandardVoiceLibrary
        self.stt = WhisperSTT(settings) if settings.stt_backend == "faster-whisper" else UnavailableSTT()
        if getattr(settings, "stt_service_url", ""):
            from services.realtime_tts.client import RemoteSTT
            self.stt = RemoteSTT(settings)
        self.tts = WorkerTTS(settings)
        self.standard_tts = StandardVoiceLibrary(settings)
        self.llm = OllamaLLM(settings)
        self.sentiment = LocalSentiment(settings)

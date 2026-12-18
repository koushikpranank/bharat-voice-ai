"""Async gateway adapters; no model is loaded in this process."""
import asyncio
import base64
import hashlib
import io
import json
from uuid import uuid4

import httpx
import numpy as np
import soundfile as sf
from fastapi import HTTPException

from services.audio import wav_bytes
from services.speech_input import RecognitionIssue
from services.speech_types import Speech


def worker_urls(settings):
    return list(dict.fromkeys(getattr(settings, "realtime_tts_urls", []) or [settings.realtime_tts_url]))


def worker_url(settings, call_id):
    urls = worker_urls(settings)
    index = int.from_bytes(hashlib.sha256(call_id.encode()).digest()[:8], "big") % len(urls)
    return urls[index].rstrip("/")


async def stream_events(settings, payload, *, client=None):
    if not settings.realtime_tts_url or not settings.realtime_tts_key:
        raise HTTPException(503, "Dedicated TTS service is not configured")
    try:
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def connection():
            if client is not None:
                yield client
            else:
                async with httpx.AsyncClient(timeout=httpx.Timeout(40, connect=3)) as owned:
                    yield owned

        async with connection() as active:
            async with active.stream("POST", worker_url(settings, payload["call_id"]) + "/stream",
                                     headers={"Authorization": "Bearer " + settings.realtime_tts_key},
                                     json=payload) as response:
                if response.status_code != 200:
                    raise HTTPException(response.status_code if response.status_code in (409, 422, 429) else 503,
                                        "TTS worker rejected the turn")
                async for raw in response.aiter_lines():
                    if len(raw) > 8 * 1024 * 1024:
                        raise HTTPException(502, "TTS phrase exceeds audio limit")
                    if raw:
                        yield json.loads(raw)
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, "Dedicated TTS service unavailable") from None


async def interrupt(settings, payload):
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            responses = await asyncio.gather(*(client.post(url.rstrip("/") + "/interrupt", json=payload,
                headers={"Authorization": "Bearer " + settings.realtime_tts_key}) for url in worker_urls(settings)),
                return_exceptions=True)
            for response in responses:
                if isinstance(response, Exception):
                    raise HTTPException(503, "A TTS worker did not acknowledge cancellation")
                response.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(503, "TTS interruption could not reach worker") from None


class RemoteBilingualVoice:
    configured = True

    def __init__(self, settings, name="Srinivas"):
        self.settings = settings
        self.voice_name = name
        self.voice_id = name.lower().replace(" ", "_")
        self.label = f"{name} · Telugu + English"

    async def synthesize(self, text, language, *, delivery="calm", pace=1.0, tone="original",
                         pause_ms=None, pronunciations=(), phrase_mode="conversation", seed=None,
                         phrase_pause_ms=None, sentence_gap_ms=None):
        if language != "te-IN":
            raise HTTPException(422, "Select Telugu for bilingual speech")
        from services.standard_voice.pronunciation import apply_pronunciations
        chunks = []
        payload = {"tenant_id": "studio", "call_id": uuid4().hex, "turn_id": 1,
                   "text": apply_pronunciations(text, pronunciations), "delivery": delivery,
                   "voice": self.voice_id}
        if phrase_mode != "conversation":
            payload["phrase_mode"] = phrase_mode
        if seed is not None:
            payload["seed"] = seed
        if phrase_pause_ms is not None:
            payload["pause_ms"] = phrase_pause_ms
        if sentence_gap_ms is not None:
            payload["sentence_gap_ms"] = sentence_gap_ms
        async for event in stream_events(self.settings, payload):
            if event["type"] == "error":
                raise HTTPException(429 if event["code"] in ("queue_full", "queue_deadline", "call_capacity") else 503,
                                    "TTS: " + event["code"])
            if event["type"] == "audio":
                raw = base64.b64decode(event["audio_base64"], validate=True)
                samples, _ = sf.read(io.BytesIO(raw), dtype="float32")
                chunks.append(samples)
        if not chunks:
            raise HTTPException(503, "No speech generated")
        from services.bilingual_voice.model import REVISION
        from services.standard_voice.delivery import join_sentences
        combined = join_sentences(chunks, 24000, "calm", pause_ms=pause_ms) if pause_ms is not None else np.concatenate(chunks)
        speech = Speech(wav_bytes(combined, 24000), 24000,
                        f"hima-tts-nano-te-int8@{REVISION}/{self.voice_name}/{delivery}")
        if pace != 1.0:
            import asyncio

            from services.standard_voice.tuning import SpeechTuning, count_words, tune_audio
            words = count_words(text)
            duration = sum(map(len, chunks)) / 24000
            tuning = SpeechTuning(target_wpm=min(195, max(95, round(words * 60 / duration * pace))))
            speech = await asyncio.to_thread(tune_audio, speech, tuning, words)
        return speech


class RemoteSTT:
    def __init__(self, settings):
        self.settings = settings

    async def transcribe(self, audio, language, *, spelling_hints=None, quick=False):
        from services.providers import Transcript
        try:
            async with httpx.AsyncClient(timeout=self.settings.model_timeout_seconds) as client:
                response = await client.post(self.settings.stt_service_url.rstrip("/") + "/transcribe",
                    headers={"Authorization": "Bearer " + self.settings.stt_service_key},
                    files={"file": ("turn.wav", audio, "audio/wav")},
                    data={"language": language or "", "spelling_hints": spelling_hints or "", "quick": str(quick).lower()})
                response.raise_for_status()
                value = response.json()
                if "issue" in value:
                    raise RecognitionIssue(value["issue"], value["message"])
                return Transcript(value["text"], value["language_code"], value["confidence"])
        except (httpx.HTTPError, ValueError, KeyError):
            raise HTTPException(503, "STT service unavailable or returned invalid output") from None

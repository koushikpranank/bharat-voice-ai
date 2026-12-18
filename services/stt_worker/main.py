"""Run the existing CPU Whisper decoder outside the API and TTS processes."""
import asyncio
import hmac
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile

from apps.api.settings import Settings
from services.providers import WhisperSTT
from services.speech_input import RecognitionIssue
from services.whisper_decoder import load_whisper


@asynccontextmanager
async def lifespan(app):
    if len(os.environ.get("STT_SERVICE_KEY", "")) < 32:
        raise RuntimeError("STT_SERVICE_KEY requires at least 32 characters")
    settings = Settings()
    settings.whisper_cpu_threads = settings.whisper_cpu_threads or 1
    minimum = settings.stt_min_encoder_seconds
    # The previous 5–10 second encoder crop produced garbled reference transcripts.
    # Retain full encoder context while allowing quick mode's cheaper beam search.
    settings.whisper_min_encoder_seconds = minimum
    settings.whisper_spoken_profile = settings.stt_decode_profile
    app.state.decoder = WhisperSTT(settings)
    if not settings.whisper_model_path or not Path(settings.whisper_model_path).is_dir():
        raise RuntimeError("STT requires an existing pinned local Whisper checkpoint")
    app.state.decoder.model = await asyncio.to_thread(
        load_whisper, Path(settings.whisper_model_path), settings.whisper_device,
        settings.whisper_compute_type, cpu_threads=settings.whisper_cpu_threads)
    if not app.state.decoder.model.model.is_multilingual:
        raise RuntimeError("STT requires a multilingual checkpoint")
    yield


app = FastAPI(title="Bharat CPU STT", lifespan=lifespan, docs_url=None, redoc_url=None)


def auth(authorization: str = Header(default="")):
    if not hmac.compare_digest(authorization, "Bearer " + os.environ.get("STT_SERVICE_KEY", "")):
        raise HTTPException(401, "Invalid worker credential")


@app.get("/healthz")
async def health():
    return {"ready": hasattr(app.state, "decoder"), "model_loaded": app.state.decoder.model is not None,
            "decode_profile": app.state.decoder.settings.whisper_spoken_profile}


@app.post("/transcribe", dependencies=[Depends(auth)])
async def transcribe(file: UploadFile = File(...), language: str = Form(default=""),
                     spelling_hints: str = Form(default=""), quick: bool = Form(default=False)):
    raw = await file.read(20 * 1024 * 1024 + 1)
    await file.close()
    if len(raw) > 20 * 1024 * 1024:
        raise HTTPException(413, "Audio exceeds input limit")
    if app.state.decoder.lock.locked():
        raise HTTPException(429, "STT worker busy; retry after capacity is available")
    try:
        result = await app.state.decoder.transcribe(raw, language or None,
                                                   spelling_hints=spelling_hints or None, quick=quick)
        return {"text": result.text, "language_code": result.language_code, "confidence": result.confidence}
    except RecognitionIssue as error:
        return {"issue": error.code, "message": error.detail}

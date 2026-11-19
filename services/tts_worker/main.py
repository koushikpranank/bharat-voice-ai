"""Isolated IndicF5 worker; install in the upstream-compatible Python 3.10 image."""
import hmac
import io
import os
import re
import tempfile
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import Response

MODEL = "ai4bharat/IndicF5"
REVISION = os.environ.get("INDICF5_REVISION", "")
TOKEN = os.environ.get("WORKER_API_KEY", "")
lock = threading.Lock()


@asynccontextmanager
async def lifespan(app):
    if not re.fullmatch(r"[a-f0-9]{40}", REVISION):
        raise RuntimeError("Pin INDICF5_REVISION to a reviewed 40-character checkpoint commit")
    if os.environ.get("ALLOW_REVIEWED_REMOTE_CODE") != "true" or len(TOKEN) < 32:
        raise RuntimeError("Review custom code, explicitly enable it, and configure a strong worker API key")
    from transformers import AutoModel
    app.state.model = AutoModel.from_pretrained(MODEL, revision=REVISION, code_revision=REVISION,
                                               trust_remote_code=True)
    yield


app = FastAPI(title="Bharat IndicF5 worker", lifespan=lifespan, docs_url=None, redoc_url=None)


def auth(value):
    if not hmac.compare_digest(value, "Bearer " + TOKEN):
        raise HTTPException(401, "Invalid worker credential")


@app.get("/healthz")
def health(authorization: str = Header(default="")):
    auth(authorization)
    return {"ready": hasattr(app.state, "model"), "revision": REVISION, "streaming": False}


def inference(raw, text, transcript):
    # Serialize a resident model. No private reference is retained after the request.
    if not lock.acquire(blocking=False):
        raise HTTPException(429, "Worker busy; retry after capacity is available")
    try:
        with tempfile.TemporaryDirectory(prefix="bharat-reference-") as temp:
            path = Path(temp) / "reference.wav"
            audio, rate = sf.read(io.BytesIO(raw))
            if rate < 8000 or len(audio) / rate > 30 or len(audio) == 0:
                raise HTTPException(422, "Invalid reference audio")
            sf.write(path, audio, rate)
            result = np.asarray(app.state.model(text, ref_audio_path=str(path), ref_text=transcript))
            if result.dtype == np.int16:
                result = result.astype(np.float32) / 32768
            if not np.isfinite(result).all() or result.size == 0:
                raise HTTPException(502, "Model returned invalid samples")
            output = io.BytesIO()
            sf.write(output, result.astype(np.float32), 24000, format="WAV", subtype="PCM_16")
            return output.getvalue()
    finally:
        lock.release()


@app.post("/synthesize")
async def synthesize(text: str = Form(..., min_length=1, max_length=1200),
                     language_code: str = Form(...), reference_transcript: str = Form(..., min_length=1, max_length=4000),
                     reference: UploadFile = File(...), authorization: str = Header(default="")):
    auth(authorization)
    if language_code not in {"hi-IN", "te-IN", "ta-IN", "kn-IN", "ml-IN"}:
        raise HTTPException(422, "Unsupported language")
    raw = await reference.read(20 * 1024 * 1024 + 1)
    await reference.close()
    if len(raw) > 20 * 1024 * 1024:
        raise HTTPException(413, "Reference too large")
    from starlette.concurrency import run_in_threadpool
    try:
        output = await run_in_threadpool(inference, raw, text, reference_transcript)
    except (ValueError, RuntimeError):
        raise HTTPException(502, "Reference decode or model inference failed") from None
    return Response(output, media_type="audio/wav", headers={"X-Model-Version": f"{MODEL}@{REVISION}",
                                                              "Cache-Control": "no-store"})

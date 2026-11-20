"""Optional Linux GPU cross-language comparison worker. This is a pretrained model."""
import hmac
import io
import json
import os
import tempfile
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import Response

MODEL_REVISION = "87a83efdd6551e038246b6b37836a6264713eec3"
lock = threading.Lock()
LANGUAGES = {"te-IN": "te", "kn-IN": "kn", "ml-IN": "ml", "hi-IN": "hi", "ta-IN": "ta"}


@asynccontextmanager
async def lifespan(app):
    import torch
    key = os.environ.get("WORKER_API_KEY", "")
    if len(key) < 32:
        raise RuntimeError("Configure a private worker key of at least 32 characters")
    if not torch.cuda.is_available() or torch.cuda.get_device_properties(0).total_memory < 12*1024**3:
        raise RuntimeError("Use a Linux CUDA worker with at least 12 GB GPU RAM; this laptop is not supported")
    from maya3 import Maya3TTS
    path = os.environ.get("MAYA_CHECKPOINT_PATH", "")
    if not path or not Path(path).is_dir():
        raise RuntimeError("Download the pinned checkpoint locally and set MAYA_CHECKPOINT_PATH")
    receipt = Path(path)/"bharat-source.json"
    if not receipt.exists() or json.loads(receipt.read_text())["revision"] != MODEL_REVISION:
        raise RuntimeError("Checkpoint receipt does not match the reviewed model revision")
    app.state.key = key
    app.state.model = Maya3TTS.from_pretrained(path, max_seats=1)
    yield


app = FastAPI(title="Bharat optional Maya comparison worker", lifespan=lifespan, docs_url=None)


def authenticate(value):
    if not hmac.compare_digest(value, "Bearer "+app.state.key):
        raise HTTPException(401, "Invalid worker credential")


@app.get("/healthz")
def health(authorization: str = Header(default="")):
    authenticate(authorization)
    return {"ready": True, "model_revision": MODEL_REVISION, "identity_quality_validated": False,
            "pretrained_comparison_model": True}


def generate(raw, text, transcript, source, target):
    if not lock.acquire(blocking=False):
        raise HTTPException(429, "Worker busy")
    try:
        audio, rate = sf.read(io.BytesIO(raw), dtype="float32", always_2d=True)
        if not 3 <= len(audio)/rate <= 10 or not np.isfinite(audio).all():
            raise HTTPException(422, "Use a clean 3–10 second reference for this comparison worker")
        with tempfile.TemporaryDirectory(prefix="bharat-maya-") as temporary:
            path = Path(temporary)/"reference.wav"
            sf.write(path, audio.mean(1), rate)
            result = np.asarray(app.state.model.generate(text, lang=LANGUAGES[target], ref_audio=str(path),
                                ref_text=transcript, ref_lang=LANGUAGES[source], normalize=False), dtype=np.float32)
        if not result.size or not np.isfinite(result).all():
            raise HTTPException(502, "Worker returned invalid samples")
        output = io.BytesIO()
        sf.write(output, result, 24000, format="WAV", subtype="PCM_16")
        return output.getvalue()
    finally:
        lock.release()


@app.post("/synthesize")
async def synthesize(text: str = Form(..., min_length=1, max_length=1200), language_code: str = Form(...),
                     reference_language_code: str = Form(...), reference_transcript: str = Form(..., min_length=1, max_length=4000),
                     reference: UploadFile = File(...), authorization: str = Header(default="")):
    authenticate(authorization)
    if language_code not in LANGUAGES or reference_language_code not in LANGUAGES:
        raise HTTPException(422, "Unsupported language")
    raw = await reference.read(20*1024*1024+1)
    await reference.close()
    if len(raw) > 20*1024*1024:
        raise HTTPException(413, "Reference too large")
    from starlette.concurrency import run_in_threadpool
    result = await run_in_threadpool(generate, raw, text, reference_transcript, reference_language_code, language_code)
    return Response(result, media_type="audio/wav", headers={"X-Model-Version": f"maya2-native@{MODEL_REVISION}",
                                                             "Cache-Control": "no-store"})

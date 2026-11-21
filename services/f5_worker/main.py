"""Private, serialized Telugu-only reference-voice worker for the local GPU."""
import hmac
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from services.f5_worker.model import MODEL, REVISION, TeluguReferenceVoice

lock = threading.Lock()


@asynccontextmanager
async def lifespan(app):
    key = os.environ.get("WORKER_API_KEY", "")
    if len(key) < 32:
        raise RuntimeError("Configure the private local worker key")
    app.state.key = key
    app.state.model = TeluguReferenceVoice()
    yield


app = FastAPI(title="Bharat local Telugu reference voice", lifespan=lifespan, docs_url=None, redoc_url=None)


def authenticate(value):
    if not hmac.compare_digest(value, "Bearer " + app.state.key):
        raise HTTPException(401, "Invalid worker credential")


@app.get("/healthz")
def health(authorization: str = Header(default="")):
    authenticate(authorization)
    return {"ready":True,"model":MODEL,"revision":REVISION,"languages":["te-IN"],
            "device":getattr(app.state.model,"device","unreported"),
            "pretrained":True,"identity_quality_validated":False}


def generate(raw, transcript, text, pace):
    if not lock.acquire(blocking=False):
        raise HTTPException(429, "Local voice worker is busy; retry after it finishes")
    try:
        return app.state.model.synthesize(raw, transcript, text, pace)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    except RuntimeError:
        raise HTTPException(503, "Local reference-voice generation failed; check the private worker log") from None
    finally:
        lock.release()


@app.post("/synthesize")
async def synthesize(text: str = Form(..., min_length=1, max_length=300), language_code: str = Form(...),
                     reference_language_code: str = Form(...), reference_transcript: str = Form(..., min_length=1, max_length=2000),
                     pace: float = Form(default=1.35, ge=.8, le=1.5), reference: UploadFile = File(...),
                     authorization: str = Header(default="")):
    authenticate(authorization)
    if language_code != "te-IN" or reference_language_code != "te-IN":
        raise HTTPException(422, "This local reference-voice model supports Telugu only")
    raw = await reference.read(20*1024*1024+1)
    await reference.close()
    if len(raw) > 20*1024*1024:
        raise HTTPException(413, "Reference too large")
    output = await run_in_threadpool(generate, raw, reference_transcript, text, pace)
    return Response(output, media_type="audio/wav", headers={"X-Model-Version":f"{MODEL}@{REVISION}",
                    "Cache-Control":"no-store", "X-Identity-Quality-Validated":"false"})

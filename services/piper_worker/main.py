import asyncio
import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from apps.api.settings import Settings
from services.standard_voice.piper import StandardTeluguVoice


class PiperRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=1200)
    voice: Literal["venkatesh", "padmavathi"]
    delivery: Literal["natural", "calm", "warm", "empathetic", "happy", "excited", "sad", "angry"] = "natural"
    pace: float = Field(default=1, ge=.8, le=1.5, allow_inf_nan=False)
    tone: Literal["original", "deep_clear"] = "original"
    pause_ms: int | None = Field(default=None, ge=60, le=500)


def activate_voice(voices, identity, maximum):
    import onnxruntime as ort
    from piper import PiperVoice
    from piper.config import PiperConfig
    from piper.voice import ESPEAK_DATA_DIR

    voice = voices[identity]
    if voice.voice is not None:
        return voice
    resident = [item for key, item in voices.items() if key != identity and item.voice is not None]
    while len(resident) >= maximum:
        resident.pop(0).voice = None
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    options.enable_cpu_mem_arena = False
    voice.voice = PiperVoice(config=PiperConfig.from_dict(json.loads(Path(str(voice.path) + ".json").read_text())),
        session=ort.InferenceSession(str(voice.path), options, providers=["CPUExecutionProvider"]),
        espeak_data_dir=Path(ESPEAK_DATA_DIR), download_dir=Path.cwd())
    return voice


def warm_voices(settings):
    voices = {}
    for name, path in [("venkatesh", settings.standard_male_voice_model_path),
                       ("padmavathi", settings.standard_female_voice_model_path)]:
        voice = StandardTeluguVoice(SimpleNamespace(standard_voice_model_path=path))
        if not voice.configured:
            continue
        voices[name] = voice
        activate_voice(voices, name, settings.piper_max_resident_voices)._synthesize("నమస్కారం.", "natural", 1, "original")
    return voices


def create_app(settings=None, factory=None):
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app):
        if len(settings.piper_service_key) < 32:
            raise RuntimeError("PIPER_SERVICE_KEY requires at least 32 characters")
        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="piper-inference")
        app.state.executor = executor
        app.state.voices = await asyncio.get_running_loop().run_in_executor(executor, factory or (lambda: warm_voices(settings)))
        app.state.busy = False
        try:
            yield
        finally:
            executor.shutdown(wait=True, cancel_futures=True)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)

    def auth(authorization: str = Header(default="")):
        if not hmac.compare_digest(authorization, "Bearer " + settings.piper_service_key):
            raise HTTPException(401, "Invalid worker credential")

    @app.get("/healthz")
    def health():
        return {"ready": hasattr(app.state, "voices"), "voices": list(app.state.voices)}

    @app.get("/stats", dependencies=[Depends(auth)])
    def stats():
        import psutil
        process = psutil.Process()
        cpu = process.cpu_times()
        return {"inference_threads": 1, "busy": app.state.busy,
                "rss_mib": process.memory_info().rss / 1048576, "cpu_seconds": cpu.user + cpu.system,
                "resident_voices": [key for key, voice in app.state.voices.items() if getattr(voice, "voice", None) is not None]}

    @app.post("/synthesize", dependencies=[Depends(auth)])
    async def synthesize(body: PiperRequest):
        if app.state.busy:
            raise HTTPException(429, "Piper is busy", headers={"Retry-After": "1"})
        if body.voice not in app.state.voices:
            raise HTTPException(503, "Requested Piper voice is unavailable")
        app.state.busy = True
        def render():
            voice = app.state.voices[body.voice]
            if isinstance(voice, StandardTeluguVoice):
                voice = activate_voice(app.state.voices, body.voice, settings.piper_max_resident_voices)
            return voice._synthesize(body.text, body.delivery, body.pace, body.tone, pause_ms=body.pause_ms)
        future = asyncio.get_running_loop().run_in_executor(app.state.executor, render)
        try:
            speech = await asyncio.shield(future)
            return Response(speech.audio, media_type="audio/wav", headers={"X-Sample-Rate": str(speech.sample_rate),
                            "X-Model-Version": speech.model_version})
        except asyncio.CancelledError:
            await asyncio.shield(future)
            raise
        finally:
            app.state.busy = False

    return app


app = create_app()

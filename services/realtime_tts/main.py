"""Authenticated, warm CPU TTS: progressive WAV phrases over NDJSON."""
import asyncio
import base64
import hmac
import json
import os
import re
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import StreamingResponse

from services.realtime_tts.contracts import InterruptRequest, TurnRequest
from services.realtime_tts.engine import VoiceEngine
from services.realtime_tts.phrases import split_phrases
from services.realtime_tts.scheduler import Rejected, Scheduler
from services.realtime_tts.transitions import boundary_audio
from services.standard_voice.delivery import DELIVERIES
from services.standard_voice.promotion import ReadingPhrase, reading_plan


def line(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"


def create_app(*, engine_factory=None, token=None, max_wait=None):
    credential = token if token is not None else os.environ.get("REALTIME_TTS_KEY", "")

    def auth(authorization: str = Header(default="")):
        if not hmac.compare_digest(authorization, "Bearer " + credential):
            raise HTTPException(401, "Invalid worker credential")

    @asynccontextmanager
    async def lifespan(app):
        if len(credential) < 32:
            raise RuntimeError("REALTIME_TTS_KEY requires at least 32 characters")
        factory = engine_factory or (lambda: VoiceEngine(
            os.environ.get("BILINGUAL_VOICE_MODEL_PATH", "data/models/hima-bilingual"),
            os.environ.get("VOICE_LOCK_PATH", "configs/bilingual-voice-lock.json")))
        engine = await asyncio.to_thread(factory)
        scheduler = Scheduler(engine, max_pending=int(os.environ.get("TTS_MAX_PENDING", "32")),
                              max_wait=max_wait if max_wait is not None else float(os.environ.get("TTS_MAX_WAIT_SECONDS", ".5")),
                              max_calls=int(os.environ.get("TTS_MAX_CALLS", "64")))
        app.state.scheduler = scheduler
        app.state.engine = engine
        app.state.profiles = getattr(engine, "profiles", {"srinivas": engine.profile})
        app.state.cache = {}
        approved = Path(os.environ.get("TTS_CACHE_PATH", "configs/tts-approved-cache.json"))
        phrases = json.loads(approved.read_text()) if approved.is_file() else []
        total = 0
        for phrase in phrases[:16]:
            for voice in app.state.profiles:
                if app.state.profiles[voice].get("voice_file"):

                    continue
                for delivery in ("calm", "warm"):
                    audio = await asyncio.to_thread(engine.render, phrase, delivery, threading.Event(), None, voice)
                    total += len(audio.wav)
                    if total <= 8 * 1024 * 1024:
                        app.state.cache[(voice, phrase, delivery)] = audio
        reference_seed = os.environ.get("TTS_WARM_REFERENCE_SEED", "")
        if reference_seed and "promotion_reference" in app.state.profiles:
            seed = int(reference_seed)
            if not 0 <= seed <= 2**32 - 1:
                raise RuntimeError("Invalid reference warm-up seed")
            greeting = "నమస్కారం, మీకు ఎలా సహాయం చేయగలను?"
            audio = await asyncio.to_thread(engine.render, greeting, "natural", threading.Event(),
                                             None, "promotion_reference", seed)
            if total + len(audio.wav) <= 8 * 1024 * 1024:
                app.state.cache[("promotion_reference", greeting, "natural", seed)] = audio
        await scheduler.start()
        try:
            yield
        finally:
            await scheduler.close()

    app = FastAPI(title="Bharat CPU bilingual TTS", lifespan=lifespan, docs_url=None, redoc_url=None)

    @app.get("/livez")
    async def live():
        return {"status": "alive"}

    @app.get("/healthz")
    async def health():
        return {"ready": hasattr(app.state, "scheduler"), "voice_profile": app.state.engine.profile["profile"],
                "voices": {voice: profile["profile"] for voice, profile in app.state.profiles.items()}}

    @app.get("/stats", dependencies=[Depends(auth)])
    async def stats():
        import psutil
        s = app.state.scheduler
        proc = psutil.Process()
        cpu = proc.cpu_times()
        return {"voice_profile": app.state.engine.profile["profile"], "inference_threads": 1,
                "voices": {voice: profile["profile"] for voice, profile in app.state.profiles.items()},
                "rss_mib": proc.memory_info().rss / 1048576, "cpu_seconds": cpu.user + cpu.system,
                "pending": len(s.pending), "active": s.active is not None, "tracked_calls": len(s.turns),
                "active_call": s.active.turn.key[1] if s.active else None,
                "counters": dict(s.counts), "queue_ms": s.queue_ms, "render_ms": s.render_ms,
                "cache_entries": len(app.state.cache), "pid": proc.pid}

    @app.post("/interrupt", dependencies=[Depends(auth)])
    async def interrupt(body: InterruptRequest):
        try:
            app.state.scheduler.interrupt((body.tenant_id, body.call_id), body.turn_id)
        except Rejected as error:
            raise HTTPException(429, error.code) from None
        return {"cancelled_through_turn": body.turn_id}

    @app.post("/stream", dependencies=[Depends(auth)])
    async def stream(body: TurnRequest, request: Request):
        try:
            if body.voice not in app.state.profiles:
                raise HTTPException(422, "Requested bilingual voice is not installed")
            planned = (reading_plan(body.text) if body.phrase_mode == "reading" else
                       [ReadingPhrase(text, .18) for text in split_phrases(body.text)])
            turn = app.state.scheduler.begin((body.tenant_id, body.call_id), body.turn_id, body.voice, body.seed)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        except Rejected as error:
            raise HTTPException(409 if error.code == "stale_turn" else 429, error.code) from None
        delivery = body.delivery if body.delivery in DELIVERIES else "calm"
        scheduler = app.state.scheduler

        async def watch_disconnect():
            while True:
                if await request.is_disconnected():
                    scheduler.stop(turn)
                    return
                await asyncio.sleep(.025)

        async def events():
            watcher = asyncio.create_task(watch_disconnect())
            start, duration = time.monotonic(), 0
            previous_quiet = body.previous_quiet_seconds
            try:
                yield line({"type": "start", "call_id": body.call_id, "turn_id": body.turn_id,
                            "voice_profile": app.state.profiles[body.voice]["profile"], "voice": body.voice,
                            "sample_rate": 24000})
                for sequence, planned_phrase in enumerate(planned):
                    phrase = planned_phrase.text

                    ahead = duration - (time.monotonic() - start) - 2
                    while ahead > 0 and not turn.cancel.is_set():
                        await asyncio.sleep(min(.05, ahead))
                        ahead = duration - (time.monotonic() - start) - 2
                    if turn.cancel.is_set():
                        raise Rejected("cancelled")
                    cache_key = (body.voice, phrase, delivery)
                    if body.seed is not None:
                        cache_key += (body.seed,)
                    cached = app.state.cache.get(cache_key)
                    scheduler.counts["cache_lookups"] += 1
                    scheduler.counts["cache_lookups_" + delivery] += 1
                    previous_delivery = scheduler.last_delivery.get(turn.key)
                    same_expression = (previous_delivery in (None, delivery) or
                        (not DELIVERIES[previous_delivery].active_rms and not DELIVERIES[delivery].active_rms))
                    if cached and same_expression:
                        audio, queue_ms, render_ms = cached, 0, 0
                        scheduler.last_delivery[turn.key] = delivery
                        scheduler.counts["cache_hits"] += 1
                        scheduler.counts["cache_hits_" + delivery] += 1
                        scheduler.counts["cache_audio_ms"] += round(audio.duration * 1000)
                        scheduler.counts["cache_bytes_served"] += len(audio.wav)
                    else:
                        scheduler.counts["cache_misses"] += 1
                        scheduler.counts["cache_transition_bypass" if cached else "cache_absent"] += 1
                        audio, queue_ms, render_ms = await scheduler.submit(turn, phrase, delivery)
                    if turn.cancel.is_set():
                        raise Rejected("cancelled")
                    gap = planned_phrase.gap_before
                    if sequence and gap != .36:
                        terminal = bool(re.search(r'[.!?।][”"\u2019\u0027)]*$', planned[sequence - 1].text))
                        requested = body.sentence_gap_ms if terminal else body.pause_ms
                        if requested is not None:
                            gap = requested / 1000
                    audio, previous_quiet = boundary_audio(audio, previous_quiet, gap=gap,
                                                          smooth_edges=body.phrase_mode == "reading")
                    duration += audio.duration
                    yield line({"type": "audio", "turn_id": body.turn_id, "sequence": sequence,
                                "voice": body.voice, "voice_profile": app.state.profiles[body.voice]["profile"],
                                "text": phrase, "duration_seconds": audio.duration, "delivery": delivery,
                                "phrase_mode": body.phrase_mode, "planned_gap_seconds": gap,
                                "queue_ms": queue_ms, "render_ms": render_ms, "cached": bool(cached and render_ms == 0),
                                "trailing_quiet_seconds": previous_quiet,
                                "audio_base64": base64.b64encode(audio.wav).decode("ascii")})
                scheduler.counts["completed_turns"] += 1
                yield line({"type": "done", "turn_id": body.turn_id, "audio_seconds": duration})
            except Rejected as error:
                yield line({"type": "error", "code": error.code, "turn_id": body.turn_id})
            finally:
                watcher.cancel()
                await asyncio.gather(watcher, return_exceptions=True)
                scheduler.stop(turn, count=False)
                scheduler.finish(turn)

        return StreamingResponse(events(), media_type="application/x-ndjson",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    return app


app = create_app()

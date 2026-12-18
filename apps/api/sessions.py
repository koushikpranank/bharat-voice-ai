import asyncio
import secrets
import time
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from sqlalchemy import delete, func, select, update

from apps.api.contracts import SessionCreate, SynthesisRequest, TextTurn
from apps.api.db import Conversation, Ticket, tenant_write_lock
from apps.api.enrollment import audit, check_consent, get_voice
from apps.api.security import Principal, authenticate, digest, require_role
from apps.api.synthesis import generate
from packages.telemetry import timed
from services.audio import decode, wav_bytes
from services.language import Locale
from services.sentiment import Mood, choose_mood
from services.speech_input import RecognitionIssue

router = APIRouter(prefix="/v1")


def get_session(db, session_id, p):
    session = db.scalar(select(Conversation).where(Conversation.id == session_id,
                                                  Conversation.tenant_id == p.tenant_id))
    if not session:
        raise HTTPException(404, "Session not found")
    if session.status != "active" or session.expires_at < time.time():
        raise HTTPException(410, "Session ended or expired")
    check_consent(db, get_voice(db, session.voice_id, p, active=True))
    return session


def interrupt_session(request, session_id, p):
    with request.app.state.db() as db:
        get_session(db, session_id, p)
        db.execute(update(Conversation).where(Conversation.id == session_id)
                   .values(generation=Conversation.generation + 1))
        db.commit()
    return {"event": "interrupted", "session_id": session_id}


async def transcribe_audio(request, audio, language, spelling_hints=None, *, quick=False):
    from starlette.concurrency import run_in_threadpool
    decoded, rate = await run_in_threadpool(decode, audio)
    if abs(decoded).max() < 0.00001:
        raise RecognitionIssue("no_audio", "No microphone sound was captured. Choose a physical microphone, check that it is unmuted, and record again.")
    clean = wav_bytes(decoded.mean(axis=1), rate)
    try:
        options = {"spelling_hints": spelling_hints} if spelling_hints else {}
        if quick:
            options["quick"] = True
        return await asyncio.wait_for(request.app.state.providers.stt.transcribe(clean, language, **options),
                                       request.app.state.settings.model_timeout_seconds)
    except TimeoutError:
        raise HTTPException(504, "STT timed out") from None


async def run_turn(request, session_id, p, text=None, language=None, audio=None, mood_mode="off"):
    start, timings = time.perf_counter(), {}
    with request.app.state.db() as db:
        session = get_session(db, session_id, p)
        db.execute(update(Conversation).where(Conversation.id == session_id)
                   .values(generation=Conversation.generation + 1))
        db.commit()
        db.refresh(session)
        generation = session.generation
        input_language, output_language = session.input_language, session.output_language
        history, voice_id = list(session.history), session.voice_id
    detected = language or input_language
    if audio is not None:
        with timed("stt", timings):
            transcript = await transcribe_audio(request, audio, detected)
        text, detected = transcript.text, transcript.language_code
    if not text or not detected:
        raise HTTPException(422, "A transcript and supported language are required")
    target = output_language or detected
    with timed("sentiment", timings):
        mood = await choose_mood(getattr(request.app.state.providers, "sentiment", None), text, detected, mood_mode)
    tone_options = {"delivery_intent":mood["selected_mood"]} if mood_mode != "off" else {}
    with timed("llm", timings):
        try:
            reply = await asyncio.wait_for(request.app.state.providers.llm.respond(text, target, history,
                                                                                  p.tenant_id, **tone_options),
                                           request.app.state.settings.model_timeout_seconds)
        except TimeoutError:
            raise HTTPException(504, "LLM timed out") from None
    with request.app.state.db() as db:
        if get_session(db, session_id, p).generation != generation:
            raise HTTPException(409, "Turn cancelled")
    result = await generate(request, p, SynthesisRequest(voice_id=voice_id, text=reply,
                                                        language_code=target, mood=mood["selected_mood"]),
                            session_id=session_id, generation=generation)
    with request.app.state.db() as db:
        session = get_session(db, session_id, p)
        if session.generation != generation:
            raise HTTPException(409, "Turn cancelled")
        session.history = [*history[-10:], {"role": "user", "content": text},
                           {"role": "assistant", "content": reply}]
        audit(db, request, p, "session.turn_completed", session.id)
        db.commit()
    timings.update(result["timings_ms"])
    timings["end_to_response_ready"] = round((time.perf_counter() - start) * 1000, 2)
    return {**result, "event": "turn_completed", "transcript": text, "reply": reply,
            "input_sentiment": mood,
            "detected_input_language": detected, "requested_output_language": output_language,
            "timings_ms": timings, "request_id": request.state.request_id,
            "streaming_audio": False}


@router.get("/capabilities")
def capabilities(request: Request, p=Depends(authenticate)):
    settings = request.app.state.settings
    standard = getattr(request.app.state.providers, "standard_tts", None)
    return {"workflow_mode": settings.workflow_mode,
            "stt": {"configured": settings.stt_backend == "faster-whisper", "backend": settings.stt_backend},
            "llm": {"configured": bool(settings.ollama_model), "backend": "ollama", "model": settings.ollama_model},
            "tts": {"configured": bool(settings.tts_worker_url and settings.tts_worker_key), "backend": settings.tts_worker_backend,
                    "languages": ["te-IN"] if settings.tts_worker_backend == "f5_openbible_telugu" else ["te-IN", "hi-IN", "ta-IN", "kn-IN", "ml-IN"],
                    "experimental_cross_language": settings.enable_experimental_cross_language and settings.tts_worker_backend == "maya2_native",
                    "audio_streaming": False}, "analysis": settings.analysis_backend,
            "standard_tts": {"configured": bool(standard and standard.configured), "backend": "piper",
                             "progressive": bool(settings.realtime_tts_url),
                             "voices": getattr(standard,"options",[]), "default_voice": getattr(standard,"default_voice",None),
                             "languages": ["te-IN"], "label": getattr(standard, "label", "Standard Telugu voice"),
                             "delivery_profiles": ["calm", "natural", "warm", "empathetic", "happy", "excited", "sad", "angry"], "default_delivery": "calm",
                             "default_pace": 1.4, "default_tone": "deep_clear", "voice_cloning": False},
            "sentiment": {"configured": bool(settings.ollama_model), "backend": "local_ollama_text_polarity",
                          "quality_validated": False, "moods": ["off", "auto", "calm", "warm", "empathetic"]},
            "release_status": "unvalidated", "transport": "push_to_talk_websocket_prototype"}


@router.get("/evaluations/pack/{language_code}")
def evaluation_pack(language_code: Locale, p=Depends(authenticate)):
    import json
    from pathlib import Path
    packs = json.loads((Path(__file__).resolve().parents[2] / "evaluations/packs.json").read_text(encoding="utf-8"))
    return {"language_code": language_code, "review_status": packs["review_status"], "sentences": packs[language_code]}


@router.post("/stt/transcribe")
async def transcribe(request: Request, language_code: Locale | None = Form(None), file: UploadFile = File(...),
                     spelling_hints: str | None = Form(None, max_length=500),
                     quick: bool = Form(False), p=Depends(authenticate)):
    require_role(p, "admin", "operator", "enroller")
    raw = await file.read(request.app.state.settings.max_upload_bytes + 1)
    await file.close()
    if len(raw) > request.app.state.settings.max_upload_bytes:
        raise HTTPException(413, "Audio exceeds upload limit")
    timings = {}
    with timed("stt", timings):
        try:
            transcript = await transcribe_audio(request, raw, language_code, spelling_hints, quick=quick)
        except RecognitionIssue as issue:
            return {"text": "", "language_code": language_code, "language_confidence": 0,
                    "partial": False, "status": issue.code, "message": issue.detail, "timings_ms": timings}
    return {"text": transcript.text, "language_code": transcript.language_code,
            "language_confidence": transcript.confidence, "partial": False, "status": "transcribed", "timings_ms": timings}


@router.post("/sessions", status_code=201)
def create_session(body: SessionCreate, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    with request.app.state.db() as db:
        tenant_write_lock(db, p.tenant_id)
        check_consent(db, get_voice(db, body.voice_id, p, active=True))
        count = db.scalar(select(func.count()).select_from(Conversation).where(
            Conversation.tenant_id == p.tenant_id, Conversation.status == "active",
            Conversation.expires_at > time.time()))
        if count >= request.app.state.settings.max_sessions_per_tenant:
            raise HTTPException(429, "Concurrent session quota reached")
        session = Conversation(tenant_id=p.tenant_id, voice_id=body.voice_id, input_language=body.input_language,
            output_language=body.output_language, expires_at=time.time() + request.app.state.settings.session_ttl_seconds)
        db.add(session)
        db.flush()
        audit(db, request, p, "session.created", session.id)
        db.commit()
        return {"id": session.id, "expires_at": session.expires_at, "transport": "websocket_prototype"}


@router.post("/llm/respond")
async def text_preview(body: TextTurn, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator", "enroller")
    timings = {}
    isolated = bool(body.spoken_reply and request.app.state.settings.realtime_tts_url)
    with timed("sentiment", timings):
        mood = await choose_mood(getattr(request.app.state.providers, "sentiment", None),
                                  body.text, body.language_code, "calm" if isolated and body.mood == "auto" else body.mood,
                                  context="reply" if body.spoken_reply else None)
    tone_options = {"delivery_intent":mood["selected_mood"]} if body.mood != "off" else {}
    if body.spoken_reply:
        tone_options["spoken_reply"] = True
    if isolated:
        tone_options["structured_delivery"] = True
    with timed("llm", timings):
        try:
            reply = await asyncio.wait_for(request.app.state.providers.llm.respond(
                body.text, body.language_code, [], p.tenant_id, **tone_options), request.app.state.settings.model_timeout_seconds)
        except TimeoutError:
            raise HTTPException(504, "LLM timed out") from None
    if isinstance(reply, dict):
        delivery = reply.get("delivery", "calm") if body.mood == "auto" else mood["selected_mood"]
        mood = {**mood, "selected_mood": delivery, "status": "reply_metadata" if body.mood == "auto" else mood["status"]}
        reply = reply["reply"]
    return {"reply": reply, "language_code": body.language_code, "timings_ms": timings,
            "synthetic_voice_generated": False, "input_sentiment": mood}


@router.post("/sessions/{session_id}/turn")
async def text_turn(session_id: str, body: TextTurn, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    return await run_turn(request, session_id, p, text=body.text, language=body.language_code, mood_mode=body.mood)


@router.post("/sessions/{session_id}/audio")
async def audio_turn(session_id: str, request: Request, file: UploadFile = File(...),
                     language_code: Locale | None = Form(None), mood: Mood = Form("off"), p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    raw = await file.read(request.app.state.settings.max_upload_bytes + 1)
    await file.close()
    if len(raw) > request.app.state.settings.max_upload_bytes:
        raise HTTPException(413, "Audio exceeds upload limit")
    return await run_turn(request, session_id, p, audio=raw, language=language_code, mood_mode=mood)


@router.post("/sessions/{session_id}/interrupt")
def interrupt(session_id: str, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    return interrupt_session(request, session_id, p)


@router.delete("/sessions/{session_id}")
def close_session(session_id: str, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    with request.app.state.db() as db:
        session = get_session(db, session_id, p)
        session.status, session.history = "closed", []
        session.generation += 1
        db.execute(delete(Ticket).where(Ticket.session_id == session_id))
        audit(db, request, p, "session.closed", session.id)
        db.commit()
    return {"status": "closed"}


@router.post("/sessions/{session_id}/ticket")
def issue_ticket(session_id: str, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    token = secrets.token_urlsafe(32)
    with request.app.state.db() as db:
        get_session(db, session_id, p)
        db.execute(delete(Ticket).where(Ticket.expires_at < time.time()))
        db.add(Ticket(token_hash=digest(token), session_id=session_id, actor_id=p.actor_id,
                      expires_at=time.time() + 30))
        db.commit()
    return {"ticket": token, "expires_in_seconds": 30}


@router.websocket("/sessions/{session_id}/events")
async def events(ws: WebSocket, session_id: str, ticket: str):
    if ws.headers.get("origin") not in ws.app.state.settings.cors_origins:
        await ws.close(4403)
        return
    with ws.app.state.db() as db:
        consumed = db.execute(delete(Ticket).where(Ticket.token_hash == digest(ticket),
            Ticket.session_id == session_id, Ticket.expires_at > time.time()).returning(Ticket.actor_id)).first()
        db.commit()
        session = db.get(Conversation, session_id)
        if not consumed or not session:
            await ws.close(4401)
            return
        p = Principal(session.tenant_id, consumed[0], "operator")
        try:
            get_session(db, session_id, p)
        except HTTPException:
            await ws.close(4403)
            return
    await ws.accept()
    ws.state.request_id = uuid4().hex
    await ws.send_json({"event": "ready", "streaming_audio": False})
    task = None

    async def process(payload):
        try:
            if isinstance(payload, bytes):
                result = await run_turn(ws, session_id, p, audio=payload)
            else:
                body = TextTurn.model_validate(payload)
                result = await run_turn(ws, session_id, p, text=body.text, language=body.language_code)
            await ws.send_json(result)
        except HTTPException as exc:
            await ws.send_json({"event": "error", "status": exc.status_code, "detail": exc.detail})
        except asyncio.CancelledError:
            pass
        except Exception:
            await ws.send_json({"event": "error", "detail": "Turn failed or event format invalid"})

    try:
        while True:
            message = await ws.receive()
            if message["type"] == "websocket.disconnect":
                break
            if not ws.app.state.limiter.allowed(f"ws:{p.tenant_id}:{p.actor_id}"):
                await ws.close(4429)
                break
            with ws.app.state.db() as db:
                get_session(db, session_id, p)
            if message.get("bytes") is not None:
                raw = message["bytes"]
                if len(raw) > ws.app.state.settings.max_upload_bytes:
                    await ws.send_json({"event": "error", "detail": "Audio exceeds upload limit"})
                    continue
                payload = raw
            else:
                import json
                try:
                    if len(message.get("text", "")) > 10000:
                        raise ValueError()
                    payload = json.loads(message.get("text", "{}"))
                    if not isinstance(payload, dict):
                        raise ValueError()
                except ValueError:
                    await ws.send_json({"event": "error", "detail": "Invalid event JSON"})
                    continue
            if task and not task.done():
                task.cancel()
                await task
            interrupt_session(ws, session_id, p)
            if isinstance(payload, dict) and payload.get("event") == "interrupt":
                await ws.send_json({"event": "interrupted"})
            else:
                await ws.send_json({"event": "processing"})
                task = asyncio.create_task(process(payload))
    except (WebSocketDisconnect, HTTPException):
        pass
    finally:
        if task and not task.done():
            task.cancel()
            await task
        try:
            interrupt_session(ws, session_id, p)
            with ws.app.state.db() as db:
                session = db.get(Conversation, session_id)
                if session:
                    session.status, session.history = "closed", []
                    db.execute(delete(Ticket).where(Ticket.session_id == session_id))
                    db.commit()
        except HTTPException:
            pass

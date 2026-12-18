import hashlib
import io
import time
from uuid import uuid4

import soundfile as sf
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from apps.api.contracts import StandardSpeechRequest, SynthesisRequest, TrialReview
from apps.api.db import Media, Recording, Trial
from apps.api.enrollment import audit, check_consent, get_voice, profile
from apps.api.security import authenticate, authenticate_voice, require_role
from packages.telemetry import timed
from services.prosody import plan
from services.sentiment import EMOTION_POLARITY, READING_MOODS, choose_mood, split_sentences
from services.standard_voice.tuning import add_fillers, count_words, tune_audio

router = APIRouter(prefix="/v1")


async def generate(request, p, body, trial=False, session_id=None, generation=None):
    timings = {}
    settings = request.app.state.settings
    if settings.tts_worker_backend == "f5_openbible_telugu" and body.language_code != "te-IN":
        raise HTTPException(422, "The local reference-voice model supports Telugu only; choose Telugu")
    cross_language = bool(body.reference_language and body.reference_language != body.language_code)
    if cross_language and not (body.experimental_cross_language and settings.enable_experimental_cross_language
                               and settings.tts_worker_backend == "maya2_native"):
        raise HTTPException(409, "Configure the experimental cross-language GPU worker before using a different reference language")
    with request.app.state.db() as db:
        voice = get_voice(db, body.voice_id, p, active=not trial)
        check_consent(db, voice)
    with timed("sentiment", timings):
        mood = await choose_mood(getattr(request.app.state.providers, "sentiment", None),
                                  body.text, body.language_code, body.mood)
    selected_style = {"warm": "friendly", "empathetic": "empathetic", "calm": "calm"}.get(
        mood["selected_mood"], body.style)
    with request.app.state.db() as db:
        voice = get_voice(db, body.voice_id, p, active=not trial)
        check_consent(db, voice)
        reference, prosody = plan(db, voice.id, body.language_code, selected_style, body.text,
                                  body.reference_language, cross_language)
        mood.update(delivery_method="reference_selection", delivery_applied=(body.mood != "off" and
                    reference.style == selected_style), learned_emotion_control=False)
        version, reference_id = voice.version, reference.id
        audio = request.app.state.storage.get(reference.reference_key)
        transcript = reference.transcript
        if trial and prosody["text"] == transcript.strip():
            raise HTTPException(422, "Trial text must be held out from the reference transcript")
    with timed("tts", timings):
        options = {"reference_language": prosody["reference_language"]} if cross_language else {}
        if settings.tts_worker_backend == "f5_openbible_telugu":
            options["pace"] = body.pace
        speech = await request.app.state.providers.tts.synthesize(prosody["text"], body.language_code,
                                                                 audio, transcript, **options)
    media_id = uuid4().hex
    key = f"{p.tenant_id}/{body.voice_id}/{media_id}.generated"
    with request.app.state.db() as db:
        voice = get_voice(db, body.voice_id, p, active=not trial)
        check_consent(db, voice)
        if voice.version != version:
            raise HTTPException(409, "Voice changed during generation; discarded output")
        if session_id:
            from apps.api.sessions import get_session
            session = get_session(db, session_id, p)
            if session.generation != generation:
                raise HTTPException(409, "Turn cancelled; discarded output")
        request.app.state.storage.put(key, speech.audio)
        db.add(Media(id=media_id, voice_id=voice.id, object_key=key, language_code=body.language_code,
                      model_version=speech.model_version,
                      expires_at=time.time() + request.app.state.settings.media_ttl_seconds))
        if trial:
            db.add(Trial(voice_id=voice.id, recording_id=reference_id, media_id=media_id,
                         text_encrypted=request.app.state.storage.cipher.encrypt(prosody["text"].encode()).decode(),
                         language_code=body.language_code, text_hash=hashlib.sha256(
                             prosody["text"].encode()).hexdigest()))
        audit(db, request, p, "voice.trial_generated" if trial else "voice.synthesized", voice.id)
        db.commit()
    return {"media_id": media_id, "audio_url": f"/v1/media/{media_id}", "sample_rate": speech.sample_rate,
            "model_version": speech.model_version, "language_code": body.language_code,
            "reference_language": prosody["reference_language"], "speaker_id": voice.speaker_id,
            "prosody": prosody, "timings_ms": timings, "experimental_cross_language": cross_language,
            "identity_quality_validated": False, "mood": mood}


@router.post("/tts/synthesize")
async def synthesize(body: SynthesisRequest, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    return await generate(request, p, body)


@router.post("/tts/standard")
async def standard_speech(body: StandardSpeechRequest, request: Request, p=Depends(authenticate_voice)):
    if body.profile_id:
        require_role(p, "admin", "operator", "tts")
        from services.speech_platform.synthesis import synthesize_profile
        return await synthesize_profile(body, request, p)
    require_role(p, "admin", "operator")
    if body.overrides or body.stream or body.phone_preview or body.profile_version is not None:
        raise HTTPException(422, "Profile version, overrides and streaming require profile_id")
    seed = body.seed
    if body.preset_id:
        from services.standard_voice.saved_presets import current_speaker_hash, load_preset
        try:
            saved = load_preset(request.app.state.settings, p.tenant_id, body.preset_id)
        except (FileNotFoundError, ValueError):
            raise HTTPException(404, "Saved voice is unavailable") from None
        if current_speaker_hash(request.app.state.settings) != saved.speaker_sha256:
            raise HTTPException(409, "The saved speaker is not loaded; its original preview is still available")
        seed = saved.parameters.seed
        body = body.model_copy(update=saved.parameters.model_dump(exclude={"seed"}))
        body.tuning = saved.parameters.tuning
    provider = getattr(request.app.state.providers, "standard_tts", None)
    if provider is None:
        raise HTTPException(503, "Standard Telugu voice is not installed")
    classifier = getattr(request.app.state.providers, "sentiment", None)
    tuning = body.tuning
    sentences = split_sentences(body.text) if body.mood == "auto" or tuning else []
    spoken, filler_count = add_fillers(sentences, tuning.fillers) if tuning else (sentences, 0)
    script = " ".join(spoken) if filler_count else body.text
    emotions = None
    if body.mood == "auto" and len(sentences) > 1 and hasattr(classifier, "interpret_sentences") and hasattr(provider, "synthesize_passage"):
        emotions = await classifier.interpret_sentences(sentences, body.language_code)
    selected_voice = body.voice or getattr(provider,"default_voice",None)
    selected = next((option for option in getattr(provider,"options",[]) if option["id"] == selected_voice),None)
    pace = body.pace if body.pace is not None else (selected["default_pace"] if selected else 1.4)
    options = {"pace": pace, "tone": body.tone}
    if seed is not None:
        options["seed"] = seed
    if body.reading_mode == "promotional":
        options["phrase_mode"] = "reading"
    if body.pronunciations:
        options["pronunciations"] = body.pronunciations
    if body.voice:
        options["voice"] = body.voice
    if tuning and tuning.pause_ms is not None:
        options["pause_ms"] = tuning.pause_ms
    deliveries = []
    if emotions:
        deliveries = [READING_MOODS.get(emotion, "calm") for emotion in emotions]
        emotion = emotions[0] if len(set(emotions)) == 1 else "mixed"
        mood = {"emotion": emotion, "sentiment": EMOTION_POLARITY.get(emotion, "uncertain"),
                "status": "uncertain" if emotion == "uncertain" else "classified"}
        if len(set(deliveries)) > 1:
            delivery = "varied"
            speech = await provider.synthesize_passage(spoken, deliveries, body.language_code, **options)
        else:
            delivery = deliveries[0]
            speech = await provider.synthesize(script, body.language_code, delivery=delivery, **options)
    else:
        mood = await choose_mood(classifier, body.text, body.language_code, body.mood, context="reading")
        delivery = body.delivery if body.mood == "off" else mood["selected_mood"]
        speech = await provider.synthesize(script, body.language_code, delivery=delivery, **options)
    words = count_words(script)
    if tuning:
        speech = await run_in_threadpool(tune_audio, speech, tuning, words)
        if body.reading_mode == "promotional":
            from services.realtime_tts.engine import Audio
            from services.realtime_tts.transitions import boundary_audio
            from services.speech_types import Speech
            smoothed, _ = await run_in_threadpool(boundary_audio, Audio(speech.audio, 0), None,
                                                  gap=0, smooth_edges=True)
            speech = Speech(smoothed.wav, speech.sample_rate, speech.model_version)
    duration = sf.info(io.BytesIO(speech.audio)).duration
    return Response(speech.audio, media_type="audio/wav", headers={
        "X-Voice-Mode": "standard", "X-Model-Version": speech.model_version,
        "X-Delivery-Profile": delivery, "X-Text-Sentiment": mood["sentiment"],
        "X-Text-Emotion": mood.get("emotion", ""),
        "X-Sentence-Delivery": ", ".join(deliveries),
        "X-Speech-Pace": str(pace), "X-Speech-Tone": body.tone,
        "X-Standard-Voice": selected_voice or "standard",
        "X-Synthesis-Seed": str(seed) if seed is not None else "frozen",
        "X-Audio-Duration-Seconds": f"{duration:.3f}",
        "X-Audio-WPM": str(round(words * 60 / duration)) if duration else "",
        "X-Filler-Count": str(filler_count),
        "X-Sentiment-Status": mood["status"], "X-Mood-Method": "pace_volume_pause_controls",
        "Content-Disposition": 'inline; filename="standard-telugu.wav"',
    })


@router.post("/voices/{voice_id}/trials")
async def create_trial(voice_id: str, body: SynthesisRequest, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "enroller", "reviewer")
    if voice_id != body.voice_id:
        raise HTTPException(422, "Path and body voice IDs must agree")
    return await generate(request, p, body, trial=True)


@router.get("/voices/{voice_id}/trials")
def trials(voice_id: str, request: Request, p=Depends(authenticate)):
    with request.app.state.db() as db:
        get_voice(db, voice_id, p)
        return [{"id": t.id, "language_code": t.language_code, "media_id": t.media_id,
                 "text": request.app.state.storage.cipher.decrypt(t.text_encrypted.encode()).decode()
                 if t.text_encrypted else None,
                 "recording_id": t.recording_id, "naturalness": t.naturalness,
                 "identity_approved": t.identity_approved, "pronunciation_approved": t.pronunciation_approved,
                 "reviewer": t.reviewer} for t in db.scalars(select(Trial).where(Trial.voice_id == voice_id))]


@router.post("/voices/{voice_id}/trials/{trial_id}/review")
def review_trial(voice_id: str, trial_id: str, body: TrialReview, request: Request, p=Depends(authenticate)):
    require_role(p, "reviewer")
    with request.app.state.db() as db:
        voice = get_voice(db, voice_id, p)
        check_consent(db, voice)
        trial = db.scalar(select(Trial).where(Trial.id == trial_id, Trial.voice_id == voice_id))
        if not trial:
            raise HTTPException(404, "Trial not found")
        trial.naturalness = body.naturalness
        trial.identity_approved, trial.pronunciation_approved = body.identity_approved, body.pronunciation_approved
        trial.reviewer = p.actor_id
        audit(db, request, p, "trial.reviewed", trial.id)
        db.commit()
        return {"id": trial.id, "reviewed": True}


@router.post("/voices/{voice_id}/approve")
def approve(voice_id: str, request: Request, p=Depends(authenticate)):
    internal = request.app.state.settings.workflow_mode == "internal"
    require_role(p, *(["admin", "enroller"] if internal else ["reviewer"]))
    with request.app.state.db() as db:
        voice = get_voice(db, voice_id, p)
        check_consent(db, voice)
        records = db.scalars(select(Recording).where(Recording.voice_id == voice_id,
                                                     Recording.qc_status == "approved")).all()
        languages = {r.language_code for r in records}
        if not languages:
            raise HTTPException(409, "No approved references")
        if internal:
            voice.status, voice.version = "active", voice.version + 1
            audit(db, request, p, "voice.enabled_for_internal_use", voice.id)
            db.commit()
            return profile(db, voice)
        for language, style in {(r.language_code, r.style) for r in records}:
            chosen, _ = plan(db, voice_id, language, style, "Reference selection validation")
            approved_trials = db.scalars(select(Trial).where(Trial.voice_id == voice_id,
                Trial.language_code == language, Trial.recording_id == chosen.id, Trial.naturalness >= 4.3,
                Trial.identity_approved.is_(True), Trial.pronunciation_approved.is_(True),
                Trial.reviewer.is_not(None))).all()
            if len({t.text_hash for t in approved_trials}) < 10:
                raise HTTPException(409, f"{language}/{style}: ten distinct reviewed trials for the selected reference (naturalness ≥4.3) required")
        voice.status = "active"
        voice.version += 1
        audit(db, request, p, "voice.activated", voice.id)
        db.commit()
        return profile(db, voice)


@router.get("/media/{media_id}")
def playback(media_id: str, request: Request, p=Depends(authenticate)):
    with request.app.state.db() as db:
        media = db.get(Media, media_id)
        if not media:
            raise HTTPException(404, "Audio not found")
        voice = get_voice(db, media.voice_id, p)
        check_consent(db, voice)
        if media.expires_at < time.time():
            raise HTTPException(410, "Generated audio expired")
        return Response(request.app.state.storage.get(media.object_key), media_type="audio/wav")

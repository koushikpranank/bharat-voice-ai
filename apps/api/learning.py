import base64
import binascii
import io
import json

import soundfile as sf
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select

from apps.api.db import SpeechRecord, tenant_write_lock
from apps.api.security import authenticate, require_role
from services.speech_platform.learning import engagement_groups
from services.speech_platform.schema import CallIngest, LearningApply, VoiceProfile, merge_controls
from services.speech_platform.store import (
    create_profile,
    fingerprint,
    get_profile,
    put,
    queue_job,
    record,
    update_profile,
)

router = APIRouter(prefix="/v1/learning", tags=["Reviewed speech learning"])


def provider(request):
    return request.app.state.providers.standard_tts


@router.post("/ingest", status_code=202)
def ingest(body: CallIngest, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    settings = request.app.state.settings
    identity = fingerprint({"call_id": body.call_id})
    payload = body.model_dump()
    digest = fingerprint(payload)
    try:
        audio = base64.b64decode(body.audio_base64, validate=True) if body.audio_base64 else None
    except (ValueError, binascii.Error):
        raise HTTPException(422, "Invalid audio_base64") from None
    if audio:
        if len(audio) > settings.max_upload_bytes:
            raise HTTPException(413, "Call audio exceeds the upload limit")
        try:
            info = sf.info(io.BytesIO(audio))
            if info.duration > 7200 or info.channels not in (1, 2) or info.duration <= 0:
                raise ValueError()
        except (RuntimeError, ValueError):
            raise HTTPException(422, "Use valid mono/stereo call audio up to two hours") from None
    with request.app.state.db() as db:
        tenant_write_lock(db, p.tenant_id)
        existing = record(db, p.tenant_id, "call", identity)
        if existing:
            if existing.data["digest"] != digest:
                raise HTTPException(409, "Call ID already contains different artifacts")
            return {"id": identity, "status": existing.state, "idempotent": True}
        profile = get_profile(db, settings, provider(request), p.tenant_id, body.profile_id, body.profile_version)
        if body.effective_overrides:
            profile = VoiceProfile.model_validate(merge_controls(profile.model_dump(),
                body.effective_overrides.model_dump(exclude_unset=True)))
        payload["audio_base64"] = None
        payload["controls"] = profile.model_dump()
        payload_key = f"{p.tenant_id}/learning/{identity}.json"
        audio_key = f"{p.tenant_id}/learning/{identity}.audio" if audio else None
        if audio:
            request.app.state.storage.put(audio_key, audio)
        request.app.state.storage.put(payload_key, json.dumps(payload, ensure_ascii=False).encode())
        put(db, p.tenant_id, "call", identity, {"digest": digest, "payload_key": payload_key, "audio_key": audio_key,
            "profile_id": profile.id, "profile_version": profile.version, "metrics": {}}, state="queued")
        job = queue_job(db, p.tenant_id, "learning", identity)
        db.commit()
    return {"id": identity, "job_id": job, "status": "queued", "idempotent": False}


@router.get("/calls/{call_id}")
def call_status(call_id: str, request: Request, p=Depends(authenticate)):
    with request.app.state.db() as db:
        item = record(db, p.tenant_id, "call", call_id)
        if not item:
            raise HTTPException(404, "Call not found")
        return {"id": call_id, "status": item.state, "metrics": item.data["metrics"],
                "profile_id": item.data["profile_id"], "profile_version": item.data["profile_version"]}


@router.get("/suggestions")
def suggestions(request: Request, profile_id: str | None = None, state: str = "pending",
                limit: int = 50, p=Depends(authenticate)):
    if state not in {"pending", "approved", "rejected", "rolled_back"} or not 1 <= limit <= 100:
        raise HTTPException(422, "Use a valid state and a limit between 1 and 100")
    with request.app.state.db() as db:
        rows = db.scalars(select(SpeechRecord).where(SpeechRecord.tenant_id == p.tenant_id,
                          SpeechRecord.kind == "suggestion", SpeechRecord.state == state)
                          .order_by(SpeechRecord.created_at.desc()).limit(1000)).all()
        return [{"id": row.id.split(":", 1)[1], "status": row.state, **row.data} for row in rows
                if profile_id is None or row.data["profile_id"] == profile_id][:limit]


@router.get("/engagement")
def engagement(profile_id: str, request: Request, p=Depends(authenticate)):
    with request.app.state.db() as db:
        get_profile(db, request.app.state.settings, provider(request), p.tenant_id, profile_id)
        rows = db.scalars(select(SpeechRecord).where(SpeechRecord.tenant_id == p.tenant_id,
                          SpeechRecord.kind == "call", SpeechRecord.state == "completed").limit(2000)).all()
        return engagement_groups([row.data["metrics"] for row in rows if row.data["profile_id"] == profile_id])


@router.post("/apply")
def apply(body: LearningApply, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "reviewer")
    settings = request.app.state.settings
    with request.app.state.db() as db:
        tenant_write_lock(db, p.tenant_id)
        suggestion = record(db, p.tenant_id, "suggestion", body.suggestion_id)
        if not suggestion:
            raise HTTPException(404, "Suggestion not found")
        data = dict(suggestion.data)
        identity = data.get("applied_profile_id", data["profile_id"])
        profile = get_profile(db, settings, provider(request), p.tenant_id, identity)
        if profile.version != body.expected_version:
            raise HTTPException(409, "Profile changed; review its current version")
        if body.action == "rollback":
            if suggestion.state != "approved" or data["applied_version"] != profile.version:
                raise HTTPException(409, "Only the latest approved change can be rolled back")
            prior = record(db, p.tenant_id, "version", f"{profile.id}:{profile.version - 1}")
            updated = update_profile(db, p.tenant_id, profile, prior.data["profile"], p.actor_id, "learning.rollback")
            suggestion.state = "rolled_back"
        else:
            if suggestion.state != "pending" or data["base_version"] != profile.version:
                raise HTTPException(409, "Suggestion is stale or already reviewed")
            if body.action == "reject":
                suggestion.state = "rejected"
                updated = profile
            else:
                if not data["patch"]:
                    raise HTTPException(422, "This transcript disagreement needs verification; no safe pronunciation change is proposed")
                if "vocabulary_overrides" in data["patch"]:
                    data["patch"] = {**data["patch"], "vocabulary_overrides": {
                        **profile.vocabulary_overrides, **data["patch"]["vocabulary_overrides"]}}
                try:
                    VoiceProfile.model_validate(merge_controls(profile.model_dump(), data["patch"]))
                except ValueError:
                    raise HTTPException(422, "Proposal cannot be applied safely; correct its pronunciation rule in a custom profile") from None
                if not profile.is_custom:
                    profile = create_profile(db, p.tenant_id, profile,
                        {"name": profile.name + " reviewed", "display_name": profile.display_name + " · Reviewed"}, p.actor_id)
                    db.flush()
                updated = update_profile(db, p.tenant_id, profile, data["patch"], p.actor_id, "learning.approved")
                data.update(applied_profile_id=updated.id, applied_version=updated.version)
                suggestion.state = "approved"
        data["reviewer"] = p.actor_id
        suggestion.data = data
        db.commit()
        return {"status": suggestion.state, "profile": updated, "default_changed": False}

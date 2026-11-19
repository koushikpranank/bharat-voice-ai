import io
import json
import time
import zipfile
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import delete, func, select

from apps.api.contracts import ConsentCreate, ConsentReview, InternalPermission, VoiceCreate, VoiceUpdate
from apps.api.db import (
    Audit,
    Consent,
    Conversation,
    Media,
    Recording,
    Ticket,
    Trial,
    Voice,
    tenant_write_lock,
)
from apps.api.security import authenticate, require_role
from services.audio import analyze, decode, wav_bytes
from services.language import Locale, Style

router = APIRouter(prefix="/v1")


def get_voice(db, voice_id, principal, active=False):
    voice = db.scalar(select(Voice).where(Voice.id == voice_id, Voice.tenant_id == principal.tenant_id).with_for_update())
    if not voice or voice.status == "deleted":
        raise HTTPException(404, "Voice not found")
    if active and voice.status != "active":
        raise HTTPException(409, "Voice must pass trial review and activation")
    return voice


def check_consent(db, voice):
    consent = db.scalar(select(Consent).where(Consent.voice_id == voice.id))
    if voice.status in {"revoked", "deleted"} or not consent or not consent.verified_at or consent.revoked_at:
        raise HTTPException(403, "Verified, current speaker consent is required")
    return consent


def audit(db, request, principal, action, target):
    db.add(Audit(tenant_id=principal.tenant_id, actor_id=principal.actor_id, action=action,
                 target_id=target, request_id=getattr(request.state, "request_id", uuid4().hex)))


def recording_view(recording):
    return {"id": recording.id, "language_code": recording.language_code, "style": recording.style,
            "transcript": recording.transcript, "transcript_verified": recording.transcript_verified,
            "duration_ms": recording.duration_ms, "sample_rate": recording.sample_rate,
            "qc_status": recording.qc_status, "features": recording.features}


def profile(db, voice):
    consent = db.scalar(select(Consent).where(Consent.voice_id == voice.id))
    recordings = db.scalars(select(Recording).where(Recording.voice_id == voice.id)).all()
    return {"id": voice.id, "name": voice.name, "speaker_id": voice.speaker_id, "status": voice.status,
            "version": voice.version, "created_at": voice.created_at,
            "consent": {"status": "revoked" if consent and consent.revoked_at else
                        "verified" if consent and consent.verified_at else "pending" if consent else "missing",
                        "version": consent.version if consent else None,
                        "verified_by": consent.verified_by if consent else None},
            "supported_reference_languages": sorted({r.language_code for r in recordings if r.qc_status == "approved"}),
            "recordings": [recording_view(r) for r in recordings]}


@router.get("/voices")
def list_voices(request: Request, p=Depends(authenticate)):
    with request.app.state.db() as db:
        return [profile(db, v) for v in db.scalars(select(Voice).where(
            Voice.tenant_id == p.tenant_id, Voice.status != "deleted").order_by(Voice.created_at.desc())).all()]


@router.post("/voices", status_code=201)
def create_voice(body: VoiceCreate, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "enroller")
    with request.app.state.db() as db:
        tenant_write_lock(db, p.tenant_id)
        count = db.scalar(select(func.count()).select_from(Voice).where(
            Voice.tenant_id == p.tenant_id, Voice.status != "deleted"))
        if count >= request.app.state.settings.max_voices_per_tenant:
            raise HTTPException(429, "Voice quota reached")
        voice = Voice(tenant_id=p.tenant_id, name=body.name.strip(), speaker_id=body.speaker_id)
        db.add(voice)
        db.flush()
        audit(db, request, p, "voice.created", voice.id)
        db.commit()
        return profile(db, voice)


@router.get("/voices/{voice_id}")
def read_voice(voice_id: str, request: Request, p=Depends(authenticate)):
    with request.app.state.db() as db:
        return profile(db, get_voice(db, voice_id, p))


@router.post("/voices/{voice_id}/profile")
def update_voice(voice_id: str, body: VoiceUpdate, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "enroller")
    with request.app.state.db() as db:
        voice = get_voice(db, voice_id, p)
        voice.name = body.name.strip()
        voice.version += 1
        audit(db, request, p, "voice.updated", voice.id)
        db.commit()
        return profile(db, voice)


@router.post("/voices/{voice_id}/consent")
def consent(voice_id: str, body: ConsentCreate, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "enroller")
    if not body.speaker_attested:
        raise HTTPException(422, "Speaker must explicitly attest permission")
    with request.app.state.db() as db:
        voice = get_voice(db, voice_id, p)
        if voice.status in {"revoked", "deleted"}:
            raise HTTPException(409, "Create a new enrollment after revocation")
        if db.scalar(select(Consent).where(Consent.voice_id == voice.id)):
            raise HTTPException(409, "Consent already recorded; revoke and re-enroll to change scope")
        # Evidence text is encrypted at rest independently of public profile metadata.
        encrypted = request.app.state.storage.cipher.encrypt(body.evidence.encode()).decode()
        db.add(Consent(voice_id=voice.id, version=body.version, scope=body.scope,
                       evidence=encrypted, attested_by=p.actor_id))
        audit(db, request, p, "consent.attested", voice.id)
        db.commit()
        return profile(db, voice)


@router.post("/voices/{voice_id}/consent/verify")
def verify(voice_id: str, body: ConsentReview, request: Request, p=Depends(authenticate)):
    require_role(p, "reviewer")
    with request.app.state.db() as db:
        voice = get_voice(db, voice_id, p)
        consent = db.scalar(select(Consent).where(Consent.voice_id == voice.id))
        if not consent or consent.revoked_at or voice.status == "revoked":
            raise HTTPException(409, "No current consent to verify")
        if consent.verified_at:
            raise HTTPException(409, "Consent is already verified")
        if consent.attested_by == p.actor_id:
            raise HTTPException(403, "A different reviewer must verify speaker permission")
        consent.verified_by = p.actor_id
        consent.verified_at = time.time()
        evidence = request.app.state.storage.cipher.decrypt(consent.evidence.encode()).decode()
        consent.evidence = request.app.state.storage.cipher.encrypt(
            (evidence + "\nReviewer: " + body.verification_note).encode()).decode()
        voice.status = "enrolling"
        audit(db, request, p, "consent.verified", voice.id)
        db.commit()
        return profile(db, voice)


@router.get("/voices/{voice_id}/consent")
def consent_evidence(voice_id: str, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "enroller", "reviewer")
    with request.app.state.db() as db:
        get_voice(db, voice_id, p)
        consent = db.scalar(select(Consent).where(Consent.voice_id == voice_id))
        if not consent:
            raise HTTPException(404, "Consent evidence not found")
        result = {"version": consent.version, "scope": consent.scope,
                  "evidence": request.app.state.storage.cipher.decrypt(consent.evidence.encode()).decode(),
                  "attested_by": consent.attested_by, "verified_by": consent.verified_by,
                  "granted_at": consent.granted_at, "revoked_at": consent.revoked_at}
        audit(db, request, p, "consent.evidence_viewed", voice_id)
        db.commit()
        return result


@router.post("/voices/{voice_id}/permission")
def internal_permission(voice_id: str, body: InternalPermission, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "enroller")
    if request.app.state.settings.workflow_mode != "internal":
        raise HTTPException(409, "This workspace uses the reviewed enrollment workflow")
    if not body.speaker_authorized:
        raise HTTPException(422, "Confirm that the speaker authorized internal voice use")
    with request.app.state.db() as db:
        voice = get_voice(db, voice_id, p)
        consent = db.scalar(select(Consent).where(Consent.voice_id == voice_id))
        if voice.status == "revoked" or (consent and consent.revoked_at):
            raise HTTPException(409, "Create a new voice after permission has been withdrawn")
        if consent and consent.verified_at:
            return profile(db, voice)
        now = time.time()
        if not consent:
            consent = Consent(voice_id=voice_id, version="internal-v1",
                scope="Internal team voice generation until permission is withdrawn.",
                evidence=request.app.state.storage.cipher.encrypt(
                    b"Authenticated team member confirmed speaker authorization for internal use.").decode(),
                attested_by=p.actor_id)
            db.add(consent)
        consent.version, consent.verified_by, consent.verified_at = "internal-v1", p.actor_id, now
        voice.status, voice.version = "enrolling", voice.version + 1
        audit(db, request, p, "voice.internal_permission_confirmed", voice_id)
        db.commit()
        return profile(db, voice)


@router.post("/voices/{voice_id}/recordings", status_code=201)
async def upload(voice_id: str, request: Request, language_code: Locale = Form(...),
                 style: Style = Form("neutral"), transcript: str = Form(..., min_length=1, max_length=4000),
                 transcript_verified: bool = Form(...), file: UploadFile = File(...), p=Depends(authenticate)):
    require_role(p, "admin", "enroller")
    if not transcript_verified:
        raise HTTPException(422, "Confirm the exact transcript before uploading")
    with request.app.state.db() as db:
        voice = get_voice(db, voice_id, p)
        check_consent(db, voice)
    raw = await file.read(request.app.state.settings.max_upload_bytes + 1)
    await file.close()
    if len(raw) > request.app.state.settings.max_upload_bytes:
        raise HTTPException(413, "Audio exceeds the upload limit")
    from starlette.concurrency import run_in_threadpool
    audio, rate = await run_in_threadpool(decode, raw)
    master = wav_bytes(audio, rate)
    reference = wav_bytes(audio.mean(axis=1), rate)
    recording_id = uuid4().hex
    master_key, ref_key = f"{p.tenant_id}/{voice_id}/{recording_id}.master", f"{p.tenant_id}/{voice_id}/{recording_id}.reference"
    with request.app.state.db() as db:
        tenant_write_lock(db, p.tenant_id)
        voice = get_voice(db, voice_id, p)
        check_consent(db, voice)
        if voice.status == "active" and request.app.state.settings.workflow_mode != "internal":
            raise HTTPException(409, "Deactivate the voice before changing its references")
        if db.scalar(select(func.count()).select_from(Recording).where(Recording.voice_id == voice_id)) >= 100:
            raise HTTPException(429, "Recording quota reached")
        request.app.state.storage.put(master_key, master)
        request.app.state.storage.put(ref_key, reference)
        record = Recording(id=recording_id, voice_id=voice_id, language_code=language_code, style=style,
                           transcript=transcript, transcript_verified=True, master_key=master_key,
                           reference_key=ref_key, sample_rate=rate, duration_ms=round(len(audio) / rate * 1000))
        db.add(record)
        if request.app.state.settings.workflow_mode == "internal":
            voice.status = "enrolling"
        voice.version += 1
        audit(db, request, p, "recording.created", recording_id)
        db.commit()
        return recording_view(record)


@router.post("/voices/{voice_id}/analyze")
def analyze_voice(voice_id: str, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "enroller")
    with request.app.state.db() as db:
        voice = get_voice(db, voice_id, p)
        check_consent(db, voice)
        if voice.status == "active" and request.app.state.settings.workflow_mode != "internal":
            raise HTTPException(409, "Deactivate before reanalysis")
        records = db.scalars(select(Recording).where(Recording.voice_id == voice.id)).all()
        if not records:
            raise HTTPException(409, "Upload reference recordings first")
        for record in records:
            audio, rate = decode(request.app.state.storage.get(record.master_key))
            record.features = analyze(audio, rate, request.app.state.settings.analysis_backend)
            record.qc_status = "rejected" if record.features["rejection_reasons"] else "approved"
        voice.version += 1
        if request.app.state.settings.workflow_mode == "internal":
            voice.status = "active" if any(r.qc_status == "approved" for r in records) else "enrolling"
        audit(db, request, p, "voice.analyzed", voice.id)
        db.commit()
        return profile(db, voice)


@router.get("/voices/{voice_id}/recordings/{recording_id}/audio")
def recording_audio(voice_id: str, recording_id: str, request: Request, p=Depends(authenticate)):
    with request.app.state.db() as db:
        voice = get_voice(db, voice_id, p)
        check_consent(db, voice)
        record = db.scalar(select(Recording).where(Recording.id == recording_id, Recording.voice_id == voice.id))
        if not record:
            raise HTTPException(404, "Recording not found")
        return Response(request.app.state.storage.get(record.master_key), media_type="audio/wav")


@router.get("/voices/{voice_id}/export")
def export_voice(voice_id: str, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "enroller")
    with request.app.state.db() as db:
        voice = get_voice(db, voice_id, p)
        if request.app.state.settings.workflow_mode != "internal":
            check_consent(db, voice)
        consent = db.scalar(select(Consent).where(Consent.voice_id == voice.id))
        result = io.BytesIO()
        with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("profile.json", json.dumps(profile(db, voice), ensure_ascii=False, indent=2))
            if consent:
                archive.writestr("consent.json", json.dumps({"version": consent.version, "scope": consent.scope,
                "evidence": request.app.state.storage.cipher.decrypt(consent.evidence.encode()).decode(),
                "granted_at": consent.granted_at, "verified_at": consent.verified_at}, indent=2))
            for record in db.scalars(select(Recording).where(Recording.voice_id == voice.id)):
                archive.writestr(f"recordings/{record.id}.wav", request.app.state.storage.get(record.master_key))
        audit(db, request, p, "voice.exported", voice.id)
        db.commit()
        return Response(result.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": 'attachment; filename="voice-export.zip"'})


def purge_voice(request, db, voice):
    for record in db.scalars(select(Recording).where(Recording.voice_id == voice.id)).all():
        request.app.state.storage.delete(record.master_key)
        request.app.state.storage.delete(record.reference_key)
        db.delete(record)
    for media in db.scalars(select(Media).where(Media.voice_id == voice.id)).all():
        request.app.state.storage.delete(media.object_key)
        db.delete(media)
    db.execute(delete(Trial).where(Trial.voice_id == voice.id))
    sessions = db.scalars(select(Conversation).where(Conversation.voice_id == voice.id)).all()
    for session in sessions:
        session.status, session.history = "closed", []
        session.generation += 1
        db.execute(delete(Ticket).where(Ticket.session_id == session.id))


def revoke_or_delete(voice_id, request, p, status):
    require_role(p, "admin", "enroller")
    with request.app.state.db() as db:
        voice = get_voice(db, voice_id, p)
        voice.status = status
        voice.version += 1
        consent = db.scalar(select(Consent).where(Consent.voice_id == voice.id))
        if consent:
            consent.revoked_at = time.time()
        audit(db, request, p, f"voice.{status}", voice.id)
        # Commit denial before deletion: even partial storage failure must block synthesis.
        db.commit()
        purge_voice(request, db, voice)
        if status == "deleted":
            voice.name, voice.speaker_id = "Deleted voice", "deleted"
            if consent:
                db.delete(consent)
        db.commit()
        return {"id": voice_id, "status": status, "assets_purged": True}


@router.post("/voices/{voice_id}/revoke")
def revoke(voice_id: str, request: Request, p=Depends(authenticate)):
    return revoke_or_delete(voice_id, request, p, "revoked")


@router.delete("/voices/{voice_id}")
def delete_voice(voice_id: str, request: Request, p=Depends(authenticate)):
    return revoke_or_delete(voice_id, request, p, "deleted")


@router.post("/voices/{voice_id}/deactivate")
def deactivate(voice_id: str, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "enroller")
    with request.app.state.db() as db:
        voice = get_voice(db, voice_id, p)
        check_consent(db, voice)
        voice.status = "enrolling"
        voice.version += 1
        audit(db, request, p, "voice.deactivated", voice.id)
        db.commit()
        return profile(db, voice)


@router.get("/audit")
def audit_log(request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "reviewer")
    with request.app.state.db() as db:
        return [{"id": a.id, "action": a.action, "actor_id": a.actor_id, "target_id": a.target_id,
                 "request_id": a.request_id, "timestamp": a.timestamp}
                for a in db.scalars(select(Audit).where(Audit.tenant_id == p.tenant_id)
                                    .order_by(Audit.timestamp.desc()).limit(200))]

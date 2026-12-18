import asyncio
import hashlib

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import select

from apps.api.db import SpeechRecord, tenant_write_lock
from apps.api.security import authenticate, authenticate_voice, require_role
from services.speech_platform.schema import ProfileCreate, ProfileUpdate, VoiceProfile
from services.speech_platform.store import (
    create_profile,
    decorate,
    default_id,
    get_profile,
    lock_profile,
    profiles,
    put,
    queue_job,
    record,
    sample_id,
    update_profile,
)
from services.standard_voice.saved_presets import load_preset, preview_audio

router = APIRouter(prefix="/v1/profiles", tags=["Voice profiles"])


def context(request):
    return request.app.state.settings, request.app.state.providers.standard_tts


@router.get("", response_model=list[VoiceProfile])
def catalog(request: Request, p=Depends(authenticate_voice)):
    settings, provider = context(request)
    with request.app.state.db() as db:
        return profiles(db, settings, provider, p.tenant_id)


@router.post("", status_code=201, response_model=VoiceProfile)
def create(body: ProfileCreate, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    settings, provider = context(request)
    with request.app.state.db() as db:
        tenant_write_lock(db, p.tenant_id)
        source = get_profile(db, settings, provider, p.tenant_id, body.source_profile_id)
        changes = body.model_dump(exclude_unset=True, exclude={"source_profile_id"}, exclude_none=True)
        created = create_profile(db, p.tenant_id, source, changes, p.actor_id)
        db.commit()
        return decorate(db, settings, p.tenant_id, created)


@router.get("/{profile_id}", response_model=VoiceProfile)
def detail(profile_id: str, request: Request, version: int | None = None, p=Depends(authenticate_voice)):
    with request.app.state.db() as db:
        return get_profile(db, *context(request), p.tenant_id, profile_id, version)


@router.put("/{profile_id}", response_model=VoiceProfile)
def update(profile_id: str, body: ProfileUpdate, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    settings, provider = context(request)
    with request.app.state.db() as db:
        profile = lock_profile(db, settings, provider, p.tenant_id, profile_id, body.expected_version)
        changes = body.model_dump(exclude_unset=True, exclude_none=True, exclude={"expected_version"})
        updated = update_profile(db, p.tenant_id, profile, changes, p.actor_id)
        db.commit()
        return decorate(db, settings, p.tenant_id, updated)


@router.delete("/{profile_id}", status_code=204)
def delete(profile_id: str, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    settings, provider = context(request)
    with request.app.state.db() as db:
        tenant_write_lock(db, p.tenant_id)
        profile = get_profile(db, settings, provider, p.tenant_id, profile_id)
        if not profile.is_custom or default_id(db, settings, p.tenant_id) == profile_id:
            raise HTTPException(409, "Preserve stock/default profiles; select another default before deleting a custom profile")
        record(db, p.tenant_id, "profile", profile_id).state = "deleted"
        db.commit()
    return Response(status_code=204)


@router.put("/{profile_id}/default", response_model=VoiceProfile)
def make_default(profile_id: str, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    settings, provider = context(request)
    with request.app.state.db() as db:
        tenant_write_lock(db, p.tenant_id)
        profile = get_profile(db, settings, provider, p.tenant_id, profile_id)
        if not profile.available:
            raise HTTPException(409, "The default speaker is unavailable")
        preference = record(db, p.tenant_id, "preference", "default")
        if preference:
            preference.data = {"profile_id": profile_id}
        else:
            put(db, p.tenant_id, "preference", "default", {"profile_id": profile_id})
        db.commit()
        return decorate(db, settings, p.tenant_id, profile)


@router.get("/{profile_id}/sample")
def sample(profile_id: str, request: Request, version: int | None = None, p=Depends(authenticate_voice)):
    settings, provider = context(request)
    with request.app.state.db() as db:
        profile = get_profile(db, settings, provider, p.tenant_id, profile_id, version)
        kind = "call_demo" if profile.call_demo_seconds else "sample"
        cached = record(db, p.tenant_id, kind, sample_id(profile))
    if not profile.is_custom and profile.source_preset_id:
        preset = load_preset(settings, p.tenant_id, profile.source_preset_id)
        raw = preview_audio(request.app.state.storage, p.tenant_id, preset)
    elif cached:
        try:
            raw = request.app.state.storage.get(cached.data["key"])
            if kind == "call_demo" and hashlib.sha256(raw).hexdigest() != cached.data["sha256"]:
                raise HTTPException(409, "Saved call demo failed its integrity check")
        except FileNotFoundError:
            raise HTTPException(404, "Sample storage is unavailable; rebuild the sample") from None
    else:
        raise HTTPException(404, "Sample is being prepared; request sample preparation and retry")
    return Response(raw, media_type="audio/wav", headers={"X-Profile-Version": str(profile.version),
                    "Content-Disposition": f'inline; filename="{profile.id}-sample.wav"'})


@router.post("/{profile_id}/sample", status_code=202)
def prepare_sample(profile_id: str, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    with request.app.state.db() as db:
        tenant_write_lock(db, p.tenant_id)
        profile = get_profile(db, *context(request), p.tenant_id, profile_id)
        if not profile.available:
            raise HTTPException(409, "The profile's speaker is unavailable")
        job = queue_job(db, p.tenant_id, "sample", profile_id)
        db.commit()
    return {"job_id": job, "status": "queued", "sample_audio_url": profile.sample_audio_url}


@router.get("/{profile_id}/versions")
def versions(profile_id: str, request: Request, p=Depends(authenticate)):
    with request.app.state.db() as db:
        get_profile(db, *context(request), p.tenant_id, profile_id)
        rows = db.scalars(select(SpeechRecord).where(SpeechRecord.tenant_id == p.tenant_id,
                          SpeechRecord.kind == "version", SpeechRecord.id.startswith(f"version:{profile_id}:"))
                          .order_by(SpeechRecord.created_at.desc()).limit(100)).all()
        return [row.data for row in rows]


@router.get("/runtime/stats")
async def runtime_stats(request: Request, p=Depends(authenticate)):
    require_role(p, "admin")
    settings = request.app.state.settings
    cache = request.app.state.profile_runtime
    from services.realtime_tts.client import worker_urls
    targets = [(url, settings.realtime_tts_key) for url in worker_urls(settings) if url]
    if settings.piper_service_url:
        targets.append((settings.piper_service_url, settings.piper_service_key))
    async with httpx.AsyncClient(timeout=1) as client:
        responses = await asyncio.gather(*(client.get(url.rstrip("/") + "/stats",
            headers={"Authorization": "Bearer " + key}) for url, key in targets), return_exceptions=True)
    workers = []
    for response in responses:
        if isinstance(response, Exception) or response.status_code != 200:
            workers.append({"available": False})
            continue
        values = response.json()
        workers.append({key: values[key] for key in ("rss_mib", "cpu_seconds", "inference_threads",
                        "pending", "active", "busy", "counters", "cache_entries", "resident_voices") if key in values})
    return {"cache_bytes": cache.bytes, "cache_limit_bytes": cache.max_bytes,
            "cache_entries": len(cache.items), "cache_hits": cache.hits, "cache_misses": cache.misses,
            "active": cache.active, "max_active": cache.max_active, "workers": workers}

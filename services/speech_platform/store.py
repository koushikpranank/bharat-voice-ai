import hashlib
import json
import time
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select

from apps.api.db import SpeechRecord, tenant_write_lock
from services.bilingual_voice.model import REVISION
from services.speech_platform.schema import VoiceProfile, merge_controls
from services.standard_voice.saved_presets import current_speaker_hash, default_preset_id, list_presets

SAMPLE_TEXT = "నమస్కారం! మీకు ఎలా సహాయం చేయగలను? Hello, how can I help you?"
CALL_VOICES = {
    "bhavana": {"volume": 1.25, "warmth": 1.25, "emphasis": 2.75, "brightness": 3.5},
    "promotion_reference": {"volume": 2.5, "warmth": 1.5, "emphasis": 1.5, "brightness": 1.25},
}


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def record(db, tenant, kind, identity):
    item = db.get(SpeechRecord, (tenant, f"{kind}:{identity}"))
    return item if item and item.kind == kind else None


def put(db, tenant, kind, identity, data, **options):
    item = SpeechRecord(tenant_id=tenant, id=f"{kind}:{identity}", kind=kind, data=data, **options)
    db.add(item)
    return item


@lru_cache(maxsize=32)
def file_hash(path, modified, size):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def model_version(settings, voice):
    if voice in {"venkatesh", "padmavathi"}:
        path = Path(getattr(settings, f"standard_{'male' if voice == 'venkatesh' else 'female'}_voice_model_path"))
        if not path.is_file():
            return f"piper/{voice}/unavailable"
        stat = path.stat()
        return f"piper/{voice}/{file_hash(str(path), stat.st_mtime_ns, stat.st_size)}"
    suffix = current_speaker_hash(settings) if voice == "promotion_reference" else voice
    return f"hima-int8@{REVISION}/{suffix or 'unavailable'}"


def stock_profiles(settings, provider, tenant, version=None):
    options = getattr(provider, "options", [])
    result = []
    for item in options:
        identity = item["id"]
        tuning = CALL_VOICES.get(identity) if version != 1 else None
        faster = identity == "bhavana" and version in (None, 3)
        style = {"tone": item["default_tone"]}
        if tuning:
            style = {"tone": "sweet_call", **{key: tuning[key] for key in ("warmth", "emphasis", "brightness")}}
        result.append(VoiceProfile(id=identity, name=identity, display_name=item["label"],
                                  engine="piper" if identity in {"venkatesh", "padmavathi"} else "hima",
                                  model_version=model_version(settings, identity), source_voice=identity,
                                  available=item["configured"], use_case="call_agent",
                                  version=3 if faster else 2 if tuning else 1, style=style,
                                  audio={"sample_rate": 8000 if tuning else 24000},
                                  prosody={"pace": 1.05 if faster else item["default_pace"],
                                           "volume": tuning["volume"] if tuning else 0},
                                  speaker_sha256=current_speaker_hash(settings) if identity == "promotion_reference" else None))
    for item in list_presets(settings, tenant):
        parameters = item.parameters
        tuning = parameters.tuning
        result.append(VoiceProfile(id=item.id, name=item.id, display_name=item.label, engine="hima",
                                  model_version=model_version(settings, "promotion_reference"),
                                  source_voice="promotion_reference", source_preset_id=item.id,
                                  speaker_sha256=item.speaker_sha256, seed=parameters.seed,
                                  available=current_speaker_hash(settings) == item.speaker_sha256,
                                  use_case="promotional", prosody={"pace": parameters.pace, "volume": tuning.gain_db},
                                  style={"tone": parameters.tone, "warmth": tuning.body_db,
                                         "emphasis": tuning.clarity_db, "brightness": tuning.air_db,
                                         "compression": tuning.compression},
                                  pacing={"pause_ms": tuning.pause_ms, "breath_fillers": tuning.fillers}))
    return result


def default_id(db, settings, tenant):
    preference = record(db, tenant, "preference", "default")
    return preference.data["profile_id"] if preference else default_preset_id(settings, tenant)


def sample_id(profile):
    return fingerprint({"profile": profile.model_dump(exclude={"sample_ready", "is_default", "available", "call_demo_seconds"}),
                        "text": SAMPLE_TEXT})


def decorate(db, settings, tenant, profile):
    profile.sample_audio_url = f"/v1/profiles/{profile.id}/sample?version={profile.version}"
    profile.is_default = default_id(db, settings, tenant) == profile.id
    profile.available = profile.available and model_version(settings, profile.source_voice) == profile.model_version
    if profile.speaker_sha256:
        profile.available = profile.available and current_speaker_hash(settings) == profile.speaker_sha256
    identity = sample_id(profile)
    demo = record(db, tenant, "call_demo", identity)
    profile.call_demo_seconds = demo.data["seconds"] if demo else None
    profile.sample_ready = bool(demo or (profile.source_preset_id and not profile.is_custom)
                                or record(db, tenant, "sample", identity))
    return profile


def get_profile(db, settings, provider, tenant, identity, version=None):
    row = record(db, tenant, "profile", identity)
    if row and row.state != "deleted":
        if version is not None and version != row.version:
            archived = record(db, tenant, "version", f"{identity}:{version}")
            if not archived:
                raise HTTPException(404, "Profile version not found")
            profile = VoiceProfile.model_validate(archived.data["profile"])
        else:
            profile = VoiceProfile.model_validate(row.data)
        return decorate(db, settings, tenant, profile)
    for profile in stock_profiles(settings, provider, tenant, version):
        if profile.id == identity and version in (None, profile.version):
            return decorate(db, settings, tenant, profile)
    raise HTTPException(404, "Voice profile not found")


def profiles(db, settings, provider, tenant):
    custom = db.scalars(select(SpeechRecord).where(SpeechRecord.tenant_id == tenant,
                        SpeechRecord.kind == "profile", SpeechRecord.state != "deleted").limit(200)).all()
    result = stock_profiles(settings, provider, tenant) + [VoiceProfile.model_validate(row.data) for row in custom]
    return sorted([decorate(db, settings, tenant, p) for p in result],
                  key=lambda p: (not p.is_default, not p.call_demo_seconds, p.display_name.casefold()))


def snapshot(db, tenant, profile, actor, action):
    put(db, tenant, "version", f"{profile.id}:{profile.version}",
        {"profile": profile.model_dump(), "actor": actor, "action": action, "created_at": time.time()})


def queue_job(db, tenant, kind, target):
    pending = db.scalars(select(SpeechRecord).where(SpeechRecord.tenant_id == tenant,
                        SpeechRecord.kind == "job", SpeechRecord.state.in_(["queued", "running"])).limit(257)).all()
    for item in pending:
        if item.data.get("type") == kind and item.data.get("target") == target:
            return item.id.split(":", 1)[1]
    if len(pending) >= 256:
        raise HTTPException(429, "Background job queue is full")
    identity = uuid4().hex
    put(db, tenant, "job", identity, {"type": kind, "target": target}, state="queued")
    return identity


def create_profile(db, tenant, source, changes, actor):
    count = db.scalar(select(func.count()).select_from(SpeechRecord).where(
        SpeechRecord.tenant_id == tenant, SpeechRecord.kind == "profile", SpeechRecord.state != "deleted"))
    if count >= 200:
        raise HTTPException(429, "Custom profile quota reached")
    values = merge_controls(source.model_dump(), changes)
    values.update(id="custom-" + uuid4().hex, is_custom=True, version=1, sample_ready=False, is_default=False)
    if not changes.get("display_name"):
        values["display_name"] = changes.get("name", source.display_name)
    profile = VoiceProfile.model_validate(values)
    put(db, tenant, "profile", profile.id, profile.model_dump())
    snapshot(db, tenant, profile, actor, "created")
    queue_job(db, tenant, "sample", profile.id)
    return profile


def update_profile(db, tenant, profile, changes, actor, action="updated"):
    if not profile.is_custom:
        raise HTTPException(409, "Stock and approved profiles are immutable; save a custom copy")
    updated = VoiceProfile.model_validate(merge_controls(profile.model_dump(), changes))
    updated.version = profile.version + 1
    updated.sample_ready = False
    row = record(db, tenant, "profile", profile.id)
    if row.version != profile.version:
        raise HTTPException(409, "Profile changed; reload its latest version")
    row.data = updated.model_dump()
    row.version = updated.version
    snapshot(db, tenant, updated, actor, action)
    queue_job(db, tenant, "sample", profile.id)
    return updated


def lock_profile(db, settings, provider, tenant, identity, expected_version):
    tenant_write_lock(db, tenant)
    profile = get_profile(db, settings, provider, tenant, identity)
    if profile.version != expected_version:
        raise HTTPException(409, "Profile version changed; review the latest version")
    return profile

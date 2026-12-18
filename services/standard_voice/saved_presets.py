"""Tenant-scoped, persistent neutral voice presets with encrypted preview audio."""
import hashlib
import io
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

import soundfile as sf
from pydantic import BaseModel, ConfigDict, Field

from services.standard_voice.tuning import SpeechTuning

ID_PATTERN = r"^[a-z0-9][a-z0-9_-]{0,63}$"


class NeutralParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    voice: Literal["promotion_reference"] = "promotion_reference"
    mood: Literal["off"] = "off"
    delivery: Literal["natural"] = "natural"
    reading_mode: Literal["promotional"] = "promotional"
    pace: Literal[1.0] = 1.0
    tone: Literal["original"] = "original"
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1, strict=True)
    tuning: SpeechTuning = Field(default_factory=SpeechTuning)


class SavedPreset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=ID_PATTERN)
    label: str = Field(min_length=1, max_length=80)
    created_at: str
    parameters: NeutralParameters
    speaker_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    audio_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    duration_seconds: float = Field(gt=0, le=600)
    sample_rate: int = 24000


def folder(settings, tenant):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", tenant):
        raise ValueError("Invalid tenant")
    return Path(settings.media_root).parent / "voice-presets" / tenant


def load_preset(settings, tenant, preset_id):
    if not re.fullmatch(ID_PATTERN, preset_id):
        raise ValueError("Invalid preset identifier")
    preset = SavedPreset.model_validate_json((folder(settings, tenant) / (preset_id + ".json")).read_text())
    if preset.id != preset_id:
        raise ValueError("Preset identifier mismatch")
    return preset


def current_speaker_hash(settings):
    root = getattr(settings, "bilingual_voice_model_path", "")
    path = Path(root) / "custom/promotion-reference.safetensors" if root else None
    return hashlib.sha256(path.read_bytes()).hexdigest() if path and path.is_file() else None


def default_preset_id(settings, tenant):
    try:
        value = (folder(settings, tenant) / "default-preset.txt").read_text().strip()
    except FileNotFoundError:
        return None
    return value if re.fullmatch(ID_PATTERN, value) else None


def set_default_preset(settings, tenant, preset_id):
    preset = load_preset(settings, tenant, preset_id)
    if current_speaker_hash(settings) != preset.speaker_sha256:
        raise ValueError("The saved default speaker is unavailable")
    target = folder(settings, tenant) / "default-preset.txt"
    temporary = target.with_name(f"default-preset-{uuid4().hex}.tmp")
    try:
        temporary.write_text(preset.id + "\n")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return preset


def list_presets(settings, tenant):
    result = []
    for path in sorted(folder(settings, tenant).glob("*.json")):
        result.append(load_preset(settings, tenant, path.stem))
    return result


def audio_key(tenant, preset):
    return f"{tenant}/saved-neutral/{preset.id}-{preset.audio_sha256}.wav"


def preview_audio(storage, tenant, preset):
    audio = storage.get(audio_key(tenant, preset))
    if hashlib.sha256(audio).hexdigest() != preset.audio_sha256:
        raise ValueError("Saved audio checksum mismatch")
    return audio


def save_preset(settings, storage, tenant, preset_id, label, audio, speaker, parameters):
    info = sf.info(io.BytesIO(audio))
    if info.samplerate != 24000 or info.channels != 1 or info.format != "WAV":
        raise ValueError("Use a mono 24 kHz WAV preview")
    preset = SavedPreset(id=preset_id, label=label, created_at=datetime.now(timezone.utc).isoformat(),
                         parameters=parameters, speaker_sha256=hashlib.sha256(speaker).hexdigest(),
                         audio_sha256=hashlib.sha256(audio).hexdigest(), duration_seconds=info.duration)
    target = folder(settings, tenant)
    target.mkdir(parents=True, exist_ok=True)
    manifest = target / (preset.id + ".json")
    if manifest.exists():
        existing = load_preset(settings, tenant, preset.id)
        if (existing.audio_sha256 != preset.audio_sha256 or existing.speaker_sha256 != preset.speaker_sha256 or
                existing.parameters != preset.parameters):
            raise ValueError("Saved preset is immutable; choose a new identifier")
        return existing
    storage.put(audio_key(tenant, preset), audio)
    # A private immutable speaker snapshot accompanies the saved configuration.
    storage.put(f"{tenant}/saved-neutral/{preset.id}-speaker.safetensors", speaker)
    with manifest.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(preset.model_dump(mode="json"), indent=2) + "\n")
    return preset

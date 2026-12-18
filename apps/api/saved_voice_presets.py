"""Browse saved neutral voices and their private, lossless previews."""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response

from apps.api.security import authenticate, require_role
from services.standard_voice.saved_presets import (
    current_speaker_hash,
    default_preset_id,
    list_presets,
    load_preset,
    preview_audio,
)

router = APIRouter(prefix="/v1/tts/presets")


@router.get("")
def catalog(request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator", "reviewer")
    settings = request.app.state.settings
    current = current_speaker_hash(settings)
    preferred = default_preset_id(settings, p.tenant_id)
    return [{"id": item.id, "label": item.label, "parameters": item.parameters.model_dump(),
             "is_default": item.id == preferred,
             "duration_seconds": item.duration_seconds, "sample_rate": item.sample_rate,
             "speaker_available": current == item.speaker_sha256,
             "preview_url": f"/v1/tts/presets/{item.id}/audio"}
            for item in list_presets(settings, p.tenant_id)]


@router.get("/{preset_id}/audio")
def preview(preset_id: str, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator", "reviewer")
    try:
        item = load_preset(request.app.state.settings, p.tenant_id, preset_id)
        audio = preview_audio(request.app.state.storage, p.tenant_id, item)
    except (FileNotFoundError, ValueError):
        raise HTTPException(404, "Saved voice preview is unavailable") from None
    return Response(audio, media_type="audio/wav", headers={
        "Content-Disposition": f'inline; filename="{item.id}.wav"', "Cache-Control": "no-store"})

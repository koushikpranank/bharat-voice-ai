from fastapi import HTTPException
from sqlalchemy import select

from apps.api.db import Recording
from services.language import normalize


def plan(db, voice_id, language, style, text, reference_language=None, allow_cross_language=False):
    source = reference_language or language
    if source != language and not allow_cross_language:
        raise HTTPException(409, "Cross-language reference requires an explicitly configured experimental worker")
    records = db.scalars(select(Recording).where(Recording.voice_id == voice_id,
        Recording.language_code == source, Recording.qc_status == "approved",
        Recording.transcript_verified.is_(True))).all()
    if not records:
        raise HTTPException(409, "No approved same-language reference; cross-language cloning is experimental")
    candidates = [r for r in records if r.style == style] or [r for r in records if r.style == "neutral"]
    if not candidates:
        raise HTTPException(409, "Requested style has no reference; add a neutral or matching reference")
    chosen = max(candidates, key=lambda r: r.features.get("quality_score", 0))
    return chosen, {"text": normalize(text, language), "requested_style": style, "reference_style": chosen.style,
                    "reference_language": chosen.language_code, "recording_id": chosen.id,
                    "strategy": "v1_reference_guided", "native_style_control": False}

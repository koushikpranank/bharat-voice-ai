from fastapi import APIRouter, Depends

from apps.api.contracts import PronunciationPreviewRequest
from apps.api.security import authenticate, require_role

router = APIRouter(prefix="/v1/tts/pronunciations")


@router.post("/preview")
def preview(body: PronunciationPreviewRequest, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    return {"pronunciations": [{"word": item.word, "say_as": item.say_as, "phonetic_hint": item.phonetic_hint}
                               for item in body.pronunciations]}

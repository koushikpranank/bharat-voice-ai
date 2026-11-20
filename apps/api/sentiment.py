from fastapi import APIRouter, Depends, Request

from apps.api.contracts import SentimentRequest
from apps.api.security import authenticate, require_role
from services.sentiment import choose_mood

router = APIRouter(prefix="/v1/sentiment")


@router.post("/analyze")
async def analyze(body: SentimentRequest, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator", "enroller")
    return await choose_mood(getattr(request.app.state.providers, "sentiment", None),
                             body.text, body.language_code, "auto")

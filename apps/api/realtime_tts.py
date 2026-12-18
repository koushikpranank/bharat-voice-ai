"""Authenticated tenant-scoped bridge to the independent CPU voice worker."""
import asyncio
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from apps.api.security import authenticate, require_role
from services.realtime_tts.client import interrupt, stream_events

router = APIRouter(prefix="/v1/tts/realtime")


class Turn(BaseModel):
    call_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    turn_id: int = Field(ge=1, le=2**53-1)
    text: str = Field(min_length=1, max_length=4000)
    delivery: str = Field(default="calm", max_length=30)
    voice: Literal["srinivas", "bhavana", "promotion_reference"] = "srinivas"
    phrase_mode: Literal["conversation", "reading"] = "conversation"


class Stop(BaseModel):
    call_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    turn_id: int = Field(ge=1, le=2**53-1)


@router.post("/stream")
async def stream(body: Turn, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    settings = request.app.state.settings
    if not settings.realtime_tts_url:
        raise HTTPException(503, "Dedicated TTS worker is not configured")
    # Include actor identity in the worker namespace, never trust a caller-supplied tenant.
    import hashlib
    namespace = hashlib.sha256(f"{p.tenant_id}:{p.actor_id}".encode()).hexdigest()
    payload = {**body.model_dump(), "tenant_id": namespace}

    async def events():
        try:
            async for event in stream_events(settings, payload):
                yield json.dumps(event, ensure_ascii=False) + "\n"
        except HTTPException as error:
            code = {429: "overloaded", 409: "stale_turn", 422: "invalid_text"}.get(error.status_code, "worker_unavailable")
            yield json.dumps({"type": "error", "code": code, "turn_id": body.turn_id}) + "\n"
        finally:
            try:
                await asyncio.shield(interrupt(settings, {k: payload[k] for k in ("tenant_id", "call_id", "turn_id")}))
            except (HTTPException, asyncio.CancelledError):
                pass

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.post("/interrupt")
async def stop(body: Stop, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    import hashlib
    namespace = hashlib.sha256(f"{p.tenant_id}:{p.actor_id}".encode()).hexdigest()
    from services.spoken_pipeline import MAX_TURN, cancel_worker
    operations = [interrupt(request.app.state.settings, {**body.model_dump(), "tenant_id": namespace})]
    if body.turn_id <= MAX_TURN:
        request.app.state.assistant_turns.stop((namespace, body.call_id), body.turn_id)
        operations.append(cancel_worker(request.app.state.settings, namespace, body.call_id, body.turn_id))
    results = await asyncio.gather(*operations, return_exceptions=True)
    if any(isinstance(result, Exception) for result in results):
        raise HTTPException(503, "A voice worker did not acknowledge interruption")
    return {"cancelled_through_turn": body.turn_id}

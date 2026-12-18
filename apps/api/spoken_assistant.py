"""One response stream from reply-model clauses to voice audio."""
import asyncio
import hashlib
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from apps.api.security import authenticate, require_role
from services.sentiment import Mood
from services.spoken_pipeline import MAX_TURN, cancel_worker, pipeline_events

router = APIRouter(prefix="/v1/assistant")


class SpokenTurn(BaseModel):
    call_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    turn_id: int = Field(ge=1, le=MAX_TURN)
    text: str = Field(min_length=1, max_length=1200)
    language_code: str = Field(pattern=r"^te-IN$")
    mood: Mood = "auto"
    voice: Literal["srinivas", "bhavana", "promotion_reference"] = "srinivas"


@router.post("/stream")
async def stream(body: SpokenTurn, request: Request, p=Depends(authenticate)):
    require_role(p, "admin", "operator")
    settings = request.app.state.settings
    if not settings.realtime_tts_url:
        raise HTTPException(503, "Dedicated voice service is not configured")
    llm = request.app.state.providers.llm
    if not hasattr(llm, "stream_spoken"):
        raise HTTPException(503, "Reply model does not support clause streaming")
    namespace = hashlib.sha256(f"{p.tenant_id}:{p.actor_id}".encode()).hexdigest()
    registry = request.app.state.assistant_turns
    lease = registry.begin((namespace, body.call_id), body.turn_id)

    async def events():
        output = asyncio.Queue(maxsize=2)

        async def forward():
            try:
                async for event in pipeline_events(llm, settings, body.text, body.language_code, p.tenant_id,
                                                   namespace, body.call_id, body.turn_id, body.mood, body.voice):
                    await output.put(event)
            except HTTPException as error:
                code = {429: "overloaded", 409: "stale_turn"}.get(error.status_code, "reply_failed")
                await output.put({"type": "error", "code": code, "turn_id": body.turn_id})
            except Exception:
                await output.put({"type": "error", "code": "reply_failed", "turn_id": body.turn_id})
            await output.put(None)

        async def disconnected():
            while not lease.cancel.is_set():
                if await request.is_disconnected():
                    lease.cancel.set()
                    return
                await asyncio.sleep(.025)

        runner = asyncio.create_task(forward())
        watcher = asyncio.create_task(disconnected())
        stopped = asyncio.create_task(lease.cancel.wait())
        pending = None
        try:
            while not lease.cancel.is_set():
                pending = asyncio.create_task(output.get())
                ready, _ = await asyncio.wait((pending, stopped), return_when=asyncio.FIRST_COMPLETED)
                if stopped in ready or lease.cancel.is_set():
                    break
                event = pending.result()
                pending = None
                if event is None:
                    return
                yield json.dumps(event, ensure_ascii=False) + "\n"
            yield json.dumps({"type": "error", "code": "cancelled", "turn_id": body.turn_id}) + "\n"
        finally:
            for task in (pending, runner, watcher, stopped):
                if task:
                    task.cancel()
            await asyncio.gather(*(task for task in (pending, runner, watcher, stopped) if task), return_exceptions=True)
            registry.finish(lease)
            try:
                await asyncio.shield(cancel_worker(settings, namespace, body.call_id, body.turn_id))
            except (HTTPException, asyncio.CancelledError):
                pass

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

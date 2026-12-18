"""Bounded LLM-clause to TTS pipeline, with actor-scoped turn cancellation."""
import asyncio
import hashlib
import time
from dataclasses import dataclass, field

import httpx
from fastapi import HTTPException

from services.realtime_tts.client import interrupt, stream_events

MAX_TURN = 2**45 - 1


def worker_call(call_id):
    return hashlib.sha256(("assistant:" + call_id).encode()).hexdigest()


def cancel_payload(namespace, call_id, number):
    return {"tenant_id": namespace, "call_id": worker_call(call_id), "turn_id": (number + 1) * 128 - 1}


@dataclass
class Lease:
    number: int
    cancel: asyncio.Event = field(default_factory=asyncio.Event)
    active: bool = True
    touched: float = field(default_factory=time.monotonic)


class AssistantTurns:
    def __init__(self, capacity=256, ttl=120):
        self.entries = {}
        self.capacity, self.ttl = capacity, ttl

    def begin(self, key, number):
        now = time.monotonic()
        for old_key, entry in list(self.entries.items()):
            if not entry.active and now - entry.touched > self.ttl:
                self.entries.pop(old_key)
        old = self.entries.get(key)
        if old and number <= old.number:
            raise HTTPException(409, "Turn is stale")
        if not old and len(self.entries) >= self.capacity:
            raise HTTPException(429, "Assistant capacity reached")
        if old:
            old.cancel.set()
        lease = Lease(number)
        self.entries[key] = lease
        return lease

    def stop(self, key, number):
        old = self.entries.get(key)
        if old and old.number <= number:
            old.cancel.set()
            old.number = number
        elif old is None:
            lease = self.begin(key, number)
            lease.cancel.set()
            lease.active = False

    def finish(self, lease):
        lease.active = False
        lease.touched = time.monotonic()


async def pipeline_events(llm, settings, text, language, tenant, namespace, call_id, number, mood, voice="srinivas"):
    clauses = asyncio.Queue(maxsize=2)
    started = time.monotonic()

    async def read_llm():
        try:
            async for event in llm.stream_spoken(text, language, tenant, delivery=mood):
                event = {**event, "received_ms": (time.monotonic() - started) * 1000}
                await clauses.put(event)
        except HTTPException as error:
            await clauses.put(error)
        except Exception:
            await clauses.put(HTTPException(503, "Reply model stream failed"))
        await clauses.put(None)

    producer = asyncio.create_task(read_llm())
    first_clause, first_audio, llm_done, model_metrics = None, None, None, None
    spoken, duration, sequence, previous_quiet = [], 0, 0, None
    try:
        yield {"type": "start", "turn_id": number, "voice": voice, "voice_profile": voice + "-bilingual-v1"}
        async with httpx.AsyncClient(timeout=httpx.Timeout(40, connect=3)) as client:
            index = 0
            while True:
                event = await clauses.get()
                if event is None:
                    break
                if isinstance(event, HTTPException):
                    raise event
                if event["type"] == "llm_done":
                    llm_done = event["received_ms"]
                    model_metrics = event.get("metrics")
                    continue
                if event["type"] != "clause":
                    continue
                if index >= 32:
                    raise HTTPException(502, "Too many spoken clauses")
                first_clause = first_clause if first_clause is not None else (time.monotonic() - started) * 1000
                delivery = event.get("delivery", "calm") if mood == "auto" else "natural" if mood == "off" else mood
                spoken.append(event["text"])
                yield {"type": "text", "text": event["text"], "delivery": delivery, "turn_id": number}
                # Preserve two seconds of generated lookahead across separate clauses.
                ahead = duration - (time.monotonic() - started) - 2
                if ahead > 0:
                    await asyncio.sleep(ahead)
                payload = {"tenant_id": namespace, "call_id": worker_call(call_id),
                           "turn_id": number * 128 + index + 1, "text": event["text"],
                           "voice": voice,
                           "delivery": delivery, "previous_quiet_seconds": previous_quiet}
                async for audio in stream_events(settings, payload, client=client):
                    if audio["type"] == "error":
                        yield {**audio, "turn_id": number}
                        return
                    if audio["type"] != "audio":
                        continue
                    first_audio = first_audio if first_audio is not None else (time.monotonic() - started) * 1000
                    duration += audio["duration_seconds"]
                    previous_quiet = audio.get("trailing_quiet_seconds")
                    yield {**audio, "turn_id": number, "sequence": sequence}
                    sequence += 1
                index += 1
        if not spoken or llm_done is None:
            raise HTTPException(502, "Reply did not complete")
        yield {"type": "done", "turn_id": number, "reply": " ".join(spoken), "audio_seconds": duration,
               "timings_ms": {"first_clause": first_clause, "first_audio": first_audio, "llm_complete": llm_done,
                              "total": (time.monotonic() - started) * 1000}, "llm_metrics": model_metrics}
    finally:
        producer.cancel()
        await asyncio.gather(producer, return_exceptions=True)


async def cancel_worker(settings, namespace, call_id, number):
    if number <= MAX_TURN:
        await interrupt(settings, cancel_payload(namespace, call_id, number))

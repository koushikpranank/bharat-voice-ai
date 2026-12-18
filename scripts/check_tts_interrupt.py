"""Measure real inference release after interrupting active graph generation."""
import asyncio
import json
import os
import time
from pathlib import Path
from uuid import uuid4

import httpx


async def main():
    headers = {"Authorization": "Bearer " + os.environ["REALTIME_TTS_KEY"]}
    rows = []
    async with httpx.AsyncClient(base_url=os.environ.get("REALTIME_TTS_URL", "http://127.0.0.1:8002"),
                                 headers=headers, timeout=10) as client:
        for _ in range(10):
            call = uuid4().hex
            events = []

            async def consume():
                async with client.stream("POST", "/stream", json={"tenant_id": "interrupttest", "call_id": call,
                                         "turn_id": 1, "text": "మీ payment receipt చూసి వెంటనే తెలియజేస్తాను.",
                                         "delivery": "calm"}) as response:
                    response.raise_for_status()
                    async for raw in response.aiter_lines():
                        events.append(json.loads(raw))

            task = asyncio.create_task(consume())
            deadline = time.perf_counter() + 3
            while True:
                stats = (await client.get("/stats")).json()
                if stats.get("active_call") == call:
                    break
                if time.perf_counter() > deadline:
                    await task
                    raise RuntimeError("Could not observe active inference; cancellation measurement invalid")
                await asyncio.sleep(.005)
            start = time.perf_counter()
            response = await client.post("/interrupt", json={"tenant_id": "interrupttest", "call_id": call, "turn_id": 1})
            response.raise_for_status()
            while (await client.get("/stats")).json().get("active_call") == call:
                await asyncio.sleep(.002)
                if time.perf_counter() - start > 2:
                    raise RuntimeError("Inference did not release within two seconds")
            released = time.perf_counter() - start
            await task
            rows.append({"compute_release_seconds": released, "audio_events": sum(e['type'] == 'audio' for e in events),
                         "cancelled": any(e.get("code") == "cancelled" for e in events)})
    path = Path('.local/tts-pilot/interrupt-results.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, indent=2)+'\n')
    print(json.dumps(rows))


if __name__ == '__main__':
    asyncio.run(main())

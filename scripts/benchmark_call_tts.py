"""Measure a real worker over HTTP, including errors, first audio, CPU and RSS.

Set REALTIME_TTS_KEY in the environment (never pass secrets in command arguments).
The soak mode models one 2.88-second reply every 7.2 seconds per call, staggered.
"""
import argparse
import asyncio
import base64
import json
import os
import statistics
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx

from services.realtime_tts.client import worker_url


def summary(values):
    ordered = sorted(values)
    if not ordered:
        return None
    return {"p50": statistics.median(values), "p95": ordered[max(0, __import__("math").ceil(.95 * len(ordered)) - 1)],
            "max": max(values)}


async def main(args):
    headers = {"Authorization": "Bearer " + os.environ["REALTIME_TTS_KEY"]}
    timeout = httpx.Timeout(60, connect=5)
    urls = [url.rstrip("/") for url in (args.urls.split(",") if args.urls else [args.url])]
    routing = SimpleNamespace(realtime_tts_url=urls[0], realtime_tts_urls=urls)
    async with httpx.AsyncClient(headers=headers, timeout=timeout,
                                 limits=httpx.Limits(max_connections=128)) as client:
        async def stats():
            responses = await asyncio.gather(*(client.get(url + "/stats") for url in urls))
            workers = []
            for response in responses:
                response.raise_for_status()
                workers.append(response.json())
            counters = Counter()
            for worker in workers:
                counters.update(worker["counters"])
            return {"workers": workers, "rss_mib": sum(w["rss_mib"] for w in workers),
                    "cpu_seconds": sum(w["cpu_seconds"] for w in workers), "counters": dict(counters)}

        async def turn(call, number=1, text=None, save=False, delivery="calm"):
            start, first, audio_seconds, events, error = time.perf_counter(), None, 0, [], None
            audio_events, cached_events = 0, 0
            text = text or "మీ payment receipt చూసి వెంటనే తెలియజేస్తాను."
            try:
                async with client.stream("POST", worker_url(routing, call) + "/stream", json={"tenant_id": "loadtest", "call_id": call,
                                         "turn_id": number, "text": text, "delivery": delivery, "voice": args.voice}) as response:
                    if response.status_code != 200:
                        return {"error": "http_" + str(response.status_code)}
                    done = False
                    async for raw in response.aiter_lines():
                        event = json.loads(raw)
                        if event["type"] == "audio":
                            audio_events += 1
                            cached_events += bool(event.get("cached"))
                            first = first if first is not None else time.perf_counter() - start
                            audio_seconds += event["duration_seconds"]
                            if save:
                                events.append({"text": event["text"], "wav": event["audio_base64"]})
                        if event["type"] == "error":
                            error = event["code"]
                        if event["type"] == "done":
                            done = True
                    if not done and not error:
                        error = "incomplete_stream"
            except httpx.HTTPError as exc:
                error = type(exc).__name__
            result = {"first_audio_seconds": first, "wall_seconds": time.perf_counter() - start,
                      "audio_seconds": audio_seconds, "error": error}
            result.update(audio_events=audio_events, cached_audio_events=cached_events)
            if save:
                target = args.output.parent / "paragraph-phrases"
                target.mkdir(parents=True, exist_ok=True)
                for i, event in enumerate(events):
                    (target / f"{i:03d}.wav").write_bytes(base64.b64decode(event["wav"]))
                (target / "phrases.json").write_text(json.dumps([e["text"] for e in events], ensure_ascii=False, indent=2))
            return result

        before = await stats()
        peak = before["rss_mib"]
        stop = asyncio.Event()

        async def sample():
            nonlocal peak
            while not stop.is_set():
                snapshot = await stats()
                peak = max(peak, snapshot["rss_mib"])
                await asyncio.sleep(.2)

        monitor = asyncio.create_task(sample())
        report = {"host": "local" if all("127.0.0.1" in url for url in urls) else "remote",
                  "worker_count": len(urls), "voice": args.voice, "before": before, "scenarios": []}
        started = time.perf_counter()
        try:
            if args.cache_workload:
                workload = json.loads(args.cache_workload.read_text())
                prefix = uuid4().hex
                results = []
                for row in workload["turns"]:
                    result = await turn(prefix + row["call_id"], row["turn_id"], row["text"], delivery=row["delivery"])
                    results.append({"workload_id": row["id"], **result})
                report["scenarios"].append({"name": "illustrative_cache_mix", "scope": workload["scope"], "results": results})
            elif args.soak_seconds:
                results = []

                async def caller(index):
                    call = f"soak-{uuid4().hex}"
                    await asyncio.sleep(index * 7.2 / args.calls)
                    number = 0
                    while time.perf_counter() - started < args.soak_seconds:
                        at = time.perf_counter()
                        number += 1
                        results.append(await turn(call, number))
                        await asyncio.sleep(max(0, 7.2 - (time.perf_counter() - at)))

                await asyncio.gather(*(caller(i) for i in range(args.calls)))
                report["scenarios"].append({"name": "staggered_calls", "calls": args.calls, "results": results})
            else:
                for count, cached in ((1, False), (4, False), (20, False), (20, True)):
                    results = await asyncio.gather(*(turn(uuid4().hex, text="సరే, చెప్పండి." if cached else None) for _ in range(count)))
                    report["scenarios"].append({"name": "burst", "requests": count, "cached_greeting": cached, "results": results})
                if args.paragraph:
                    result = await turn(uuid4().hex, text=args.paragraph.read_text(), save=True)
                    report["scenarios"].append({"name": "paragraph", "results": [result]})
        finally:
            stop.set()
            await monitor
        after = await stats()
        report.update(after=after, peak_rss_mib=peak, wall_seconds=time.perf_counter()-started,
                      cpu_seconds=after["cpu_seconds"] - before["cpu_seconds"])
        report["counter_delta"] = {key: after["counters"].get(key, 0) - before["counters"].get(key, 0)
                                   for key in set(before["counters"]) | set(after["counters"])}
        for scenario in report["scenarios"]:
            rows = scenario["results"]
            scenario["completed"] = sum(row.get("error") is None for row in rows)
            scenario["errors"] = {key: sum(row.get("error") == key for row in rows)
                                  for key in sorted({r.get("error") for r in rows if r.get("error")})}
            scenario["first_audio_seconds"] = summary([r["first_audio_seconds"] for r in rows if r.get("first_audio_seconds") is not None])
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps({k: v for k, v in report.items() if k not in ("before", "after", "scenarios")}))
        for scenario in report["scenarios"]:
            print(json.dumps({k: v for k, v in scenario.items() if k != "results"}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8002")
    parser.add_argument("--urls", default="", help="Comma-separated worker pool; same private key and frozen voice")
    parser.add_argument("--cache-workload", type=Path)
    parser.add_argument("--output", type=Path, default=Path(".local/tts-pilot/results.json"))
    parser.add_argument("--paragraph", type=Path)
    parser.add_argument("--soak-seconds", type=int, default=0)
    parser.add_argument("--calls", type=int, default=20)
    parser.add_argument("--voice", choices=["srinivas", "bhavana"], default="srinivas")
    asyncio.run(main(parser.parse_args()))

"""Benchmark real API paths against permissioned input manifests; secrets come from env."""
import argparse
import json
import os
import platform
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services.evaluation import error_counts, summarize  # noqa: E402
from services.language import LANGUAGES  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("manifest", type=Path)
parser.add_argument("--mode", choices=["stt", "tts", "conversation"], required=True)
parser.add_argument("--url", default="http://127.0.0.1:8000")
parser.add_argument("--output", type=Path, default=Path("evaluations/private/benchmark.json"))
parser.add_argument("--all-languages", action="store_true")
args = parser.parse_args()
token = os.environ.get("BHARAT_API_KEY")
if not token:
    raise SystemExit("Set BHARAT_API_KEY in the process environment; never pass it on the command line")
cases = [json.loads(line) for line in args.manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
if not cases:
    raise SystemExit("Manifest is empty")
results = []
with httpx.Client(base_url=args.url, headers={"Authorization": "Bearer " + token}, timeout=240) as client:
    for case in cases:
        if case.get("language_code") not in LANGUAGES or not case.get("speaker_permission_verified"):
            raise SystemExit("Every case needs a supported locale and verified speaker permission")
        started = time.perf_counter()
        result = {"id": case["id"], "language_code": case["language_code"], "status": "failed"}
        sid = None
        try:
            if args.mode == "stt":
                audio = args.manifest.parent / case["audio_file"]
                with audio.open("rb") as source:
                    response = client.post("/v1/stt/transcribe", data={"language_code": case["language_code"]},
                                           files={"file": (audio.name, source, "audio/wav")})
                response.raise_for_status()
                value = response.json()
                result.update(error_counts(case["expected_text"], value["text"]))
            elif args.mode == "tts":
                response = client.post("/v1/tts/synthesize", json={"voice_id": case["voice_id"],
                    "language_code": case["language_code"], "text": case["response_text"]})
                response.raise_for_status()
                value = response.json()
                audio = client.get(value["audio_url"])
                audio.raise_for_status()
                result["audio_bytes"] = len(audio.content)
                result["model_version"] = value["model_version"]
            else:
                response = client.post("/v1/sessions", json={"voice_id": case["voice_id"],
                    "input_language": case["language_code"]})
                response.raise_for_status()
                sid = response.json()["id"]
                source = args.manifest.parent / case["audio_file"]
                with source.open("rb") as audio:
                    response = client.post(f"/v1/sessions/{sid}/audio", files={"file": (source.name, audio, "audio/wav")})
                response.raise_for_status()
                value = response.json()
                audio = client.get(value["audio_url"])
                audio.raise_for_status()
                result["stage_timings_ms"] = value["timings_ms"]
                result["model_version"] = value["model_version"]
            result["status"] = "ok"
        except (httpx.HTTPError, OSError, KeyError) as exc:
            result["error"] = type(exc).__name__
            if isinstance(exc, httpx.HTTPStatusError):
                result["http_status"] = exc.response.status_code
        finally:
            if sid:
                client.delete(f"/v1/sessions/{sid}")
        result["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
        results.append(result)
report = {"mode": args.mode, "platform": platform.platform(), "results": results, "summary": summarize(results),
          "latency_definition": "complete request through authenticated audio download; not first audible playback",
          "human_quality_review": "required", "commercial_release": False}
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report["summary"], indent=2))
missing = args.all_languages and {r["language_code"] for r in results} != set(LANGUAGES)
raise SystemExit(1 if missing or any(r["status"] != "ok" for r in results) else 0)

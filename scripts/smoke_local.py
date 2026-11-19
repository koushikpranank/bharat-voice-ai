"""Operational model smoke checks. No claims about speech accuracy or voice cloning."""
import asyncio
import io
import json
import platform
import time
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi import HTTPException

from apps.api.settings import Settings
from services.providers import Providers


async def main():
    settings = Settings()
    providers = Providers(settings)
    report = {"kind": "operational_smoke_not_quality_benchmark", "platform": platform.platform(),
              "quality_validated": False, "tts": "blocked_model_access_and_speaker_reference"}
    raw = io.BytesIO()
    sf.write(raw, np.zeros(16000, dtype=np.float32), 16000, format="WAV")
    start = time.perf_counter()
    try:
        result = await providers.stt.transcribe(raw.getvalue(), "te-IN")
        report["stt"] = {"status": "model_loaded", "silence_transcription": result.text}
    except HTTPException as exc:
        report["stt"] = {"status": "loaded_rejected_silence" if exc.status_code == 422 else "failed",
                          "detail": exc.detail}
    report["stt"]["elapsed_ms"] = round((time.perf_counter() - start) * 1000, 2)
    start = time.perf_counter()
    try:
        reply = await providers.llm.respond("నమస్కారం. మీ గురించి ఒక చిన్న వాక్యం చెప్పండి.", "te-IN", [], "local")
        report["llm"] = {"status": "responded", "language_code": "te-IN", "response": reply,
                          "elapsed_ms": round((time.perf_counter() - start) * 1000, 2),
                          "native_speaker_review": "pending"}
    except HTTPException as exc:
        report["llm"] = {"status": "failed", "detail": exc.detail}
    root = Path(__file__).resolve().parents[1]
    (root / "evaluations/local-smoke.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                                       encoding="utf-8")
    print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    asyncio.run(main())

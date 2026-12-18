"""Render a Telugu script with the existing warm CPU voice service and light studio EQ."""
import argparse
import hashlib
import io
import json
import re
import time
from pathlib import Path

import httpx
import numpy as np
import soundfile as sf

from apps.api.settings import Settings
from services.speech_types import Speech
from services.standard_voice.delivery import join_sentences
from services.standard_voice.tuning import SpeechTuning, count_words, tune_audio


def render(args):
    script = args.text.read_text(encoding="utf-8").strip()
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", script) if part.strip()]
    if not paragraphs or any(len(part) > 1200 for part in paragraphs):
        raise ValueError("Use nonempty paragraphs of at most 1200 characters")
    settings = Settings()
    key = next(key for key, principal in settings.api_keys.items() if principal["role"] == "admin")
    args.output.mkdir(parents=True, exist_ok=True)
    chunks, records = [], []
    started = time.perf_counter()
    with httpx.Client(base_url=args.url, headers={"Authorization": "Bearer " + key}, timeout=180) as client:
        for number, paragraph in enumerate(paragraphs, 1):
            tick = time.perf_counter()
            response = client.post("/v1/tts/standard", json={
                "text": paragraph, "language_code": "te-IN", "voice": "bhavana",
                "mood": "happy", "pace": 1.0, "tone": "original",
            })
            response.raise_for_status()
            if "/Bhavana/" not in response.headers.get("x-model-version", ""):
                raise RuntimeError("Unexpected speaker; refusing a mixed-speaker recording")
            samples, rate = sf.read(io.BytesIO(response.content), dtype="float32")
            if rate != 24000 or samples.ndim != 1 or not len(samples) or not np.isfinite(samples).all():
                raise RuntimeError("Invalid voice output")
            chunks.append(samples)
            records.append({"paragraph": number, "audio_seconds": len(samples) / rate,
                            "wall_seconds": time.perf_counter() - tick})
            print(json.dumps(records[-1]), flush=True)
    # Preserve words and native pitch. Separate complete paragraphs without overlapping speech.
    baseline = join_sentences(chunks, 24000, "calm", pause_ms=400)
    raw = io.BytesIO()
    sf.write(raw, baseline, 24000, format="WAV", subtype="PCM_16")
    tuning = SpeechTuning(gain_db=1, bass_db=-1, clarity_db=2)
    bright = tune_audio(Speech(raw.getvalue(), 24000, "Bhavana/happy"), tuning, count_words(script))
    samples, rate = sf.read(io.BytesIO(bright.audio), dtype="float32")
    (args.output / "bhavana-bright-warm.wav").write_bytes(bright.audio)
    (args.output / "bhavana-native-happy.wav").write_bytes(raw.getvalue())
    (args.output / "script.txt").write_text(script + "\n", encoding="utf-8")
    # A short preview uses complete opening paragraphs, not a cut through a spoken word.
    opening = join_sentences(chunks[:2], 24000, "calm", pause_ms=400)
    preview = io.BytesIO()
    sf.write(preview, opening, 24000, format="WAV", subtype="PCM_16")
    preview = tune_audio(Speech(preview.getvalue(), 24000, "Bhavana/happy"), tuning,
                         count_words(" ".join(paragraphs[:2])))
    (args.output / "preview.wav").write_bytes(preview.audio)
    report = {"voice": "Bhavana", "delivery": "happy", "pace": 1.0, "pitch_shift": False,
              "tuning": tuning.model_dump(), "paragraph_pause_ms": 400,
              "script_sha256": hashlib.sha256(script.encode()).hexdigest(),
              "duration_seconds": len(samples) / rate, "peak": float(np.max(np.abs(samples))),
              "clipped_samples": int(np.count_nonzero(np.abs(samples) >= .999)),
              "wall_seconds": time.perf_counter() - started, "paragraphs": records,
              "native_pronunciation_approved": False, "subjective_style_approved": False}
    (args.output / "measurements.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: value for key, value in report.items() if key != "paragraphs"}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text", type=Path, default=Path("examples/bright-female-campaign.te.txt"))
    parser.add_argument("--output", type=Path, default=Path(".local/bhavana-bright"))
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    render(parser.parse_args())

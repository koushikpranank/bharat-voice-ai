"""Measure real local Telugu output; optionally run independent ASR. Audio stays ignored."""
import argparse
import asyncio
import hashlib
import io
import json
import time
from pathlib import Path

import soundfile as sf

from apps.api.settings import Settings
from services.evaluation import error_counts
from services.providers import WhisperSTT
from services.standard_voice.library import StandardVoiceLibrary


async def check(args):
    settings = Settings()
    provider = StandardVoiceLibrary(settings)
    recognizer = WhisperSTT(settings) if args.asr else None
    args.output.mkdir(parents=True, exist_ok=True)
    records = []
    for index in range(args.repeats):
        started = time.perf_counter()
        speech = await provider.synthesize(args.text, "te-IN", delivery=args.delivery,
                                           pace=args.pace, tone=args.tone, voice=args.voice)
        generation = time.perf_counter() - started
        target = args.output / f"sample-{index+1}.wav"
        target.write_bytes(speech.audio)
        record = {"text": args.text, "duration_seconds": sf.info(io.BytesIO(speech.audio)).duration,
                  "generation_seconds": round(generation, 3), "model_version": speech.model_version,
                  "voice": args.voice or provider.default_voice,
                  "pace": args.pace if args.pace is not None else next(option["default_pace"] for option in provider.options if option["id"] == (args.voice or provider.default_voice)),
                  "tone": args.tone, "sha256": hashlib.sha256(speech.audio).hexdigest(),
                  "native_pronunciation_approved": False, "speaker_identity_validated": False}
        if recognizer:
            transcript = await recognizer.transcribe(speech.audio, "te-IN")
            record.update(asr_transcript=transcript.text, asr_errors=error_counts(args.text, transcript.text))
        records.append(record)
        print(json.dumps(record, ensure_ascii=True), flush=True)
    (args.output / "measurements.json").write_text(json.dumps(records, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text", default="నమస్కారం, మీకు ఎలా సహాయం చేయగలను?")
    parser.add_argument("--voice", choices=["venkatesh", "padmavathi"])
    parser.add_argument("--pace", type=float, default=None, help="Default to the selected voice's pace")
    parser.add_argument("--tone", choices=["deep_clear", "original"], default="deep_clear")
    parser.add_argument("--delivery", choices=["calm", "natural", "warm", "empathetic"], default="calm")
    parser.add_argument("--repeats", type=int, choices=range(1, 11), default=3)
    parser.add_argument("--asr", action="store_true")
    parser.add_argument("--output", type=Path, default=Path(".local/delivery-check"))
    asyncio.run(check(parser.parse_args()))

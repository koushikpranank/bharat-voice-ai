"""Render the supplied campaign with the private reference-conditioned CPU profile."""
import argparse
import hashlib
import io
import json
import subprocess
import threading
import time
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import psutil
import soundfile as sf

from services.realtime_tts.engine import VoiceEngine
from services.realtime_tts.phrases import split_phrases
from services.realtime_tts.transitions import boundary_audio
from services.speech_types import Speech
from services.standard_voice.delivery import join_sentences
from services.standard_voice.promotion import reading_plan
from services.standard_voice.tuning import SpeechTuning, count_words, tune_audio

STYLES = {
    "reference": {"delivery": "happy", "filename": "warm-reference-promotion",
                  "tuning": {"target_wpm": 102, "bass_db": -1, "air_db": 6}},
    "smooth_sweet": {"delivery": "warm", "filename": "smooth-sweet-promotion",
                     "tuning": {"target_wpm": 108, "gain_db": 1, "bass_db": -1,
                                "body_db": -3, "clarity_db": 3, "air_db": 2, "compression": 20}},
    "active_sweet": {"delivery": "happy", "filename": "active-sweet-promotion", "reading": True,
                     "tuning": {"target_wpm": 114, "bass_db": -1, "body_db": -2,
                                "clarity_db": 3, "air_db": 3, "compression": 25}},
    "clean_neutral": {"delivery": "natural", "filename": "clean-neutral-promotion", "reading": True,
                      "tuning": {}},
}


def render(args):
    style = STYLES[args.style]
    engine = VoiceEngine(args.model, "configs/bilingual-voice-lock.json")
    if "promotion_reference" not in engine.profiles:
        raise ValueError("Build the private reference profile before rendering")
    process = psutil.Process()
    before = process.memory_info().rss / 1048576
    started, cpu = time.perf_counter(), time.process_time()
    script = args.text.read_text(encoding="utf-8").strip()
    paragraphs = [part.strip() for part in script.split("\n\n") if part.strip()]
    chunks, records = [], []
    for index, paragraph in enumerate(paragraphs, 1):
        pieces = []
        planned = reading_plan(paragraph) if style.get("reading") else None
        phrases = [part.text for part in planned] if planned else split_phrases(paragraph)
        previous_quiet = None
        for sequence, phrase in enumerate(phrases):
            result = engine.render(phrase, style["delivery"], threading.Event(),
                                   style["delivery"], "promotion_reference")
            if planned:
                result, previous_quiet = boundary_audio(result, previous_quiet, gap=planned[sequence].gap_before,
                                                       smooth_edges=True)
            pieces.append(sf.read(io.BytesIO(result.wav), dtype="float32")[0])
        chunks.append(np.concatenate(pieces))
        records.append({"paragraph": index, "phrases": len(pieces), "duration": len(chunks[-1]) / 24000})
        if planned:
            records[-1]["reading_plan"] = [{"text": part.text, "gap_before": part.gap_before} for part in planned]
        print(json.dumps(records[-1]), flush=True)
    native = join_sentences(chunks, 24000, "calm", pause_ms=360 if style.get("reading") else 320)
    from services.audio import wav_bytes
    tuning = SpeechTuning(**style["tuning"])
    result = tune_audio(Speech(wav_bytes(native, 24000), 24000, "reference-promotion"),
                        tuning, count_words(script))
    args.output.mkdir(parents=True, exist_ok=True)
    wav = args.output / (style["filename"] + ".wav")
    wav.write_bytes(result.audio)
    sf.write(args.output / "native-reference-promotion.wav", native, 24000, subtype="PCM_16")
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(wav), "-codec:a", "libmp3lame", "-b:a", "128k",
                    str(args.output / (style["filename"] + ".mp3"))], check=True, timeout=30)
    samples, rate = sf.read(io.BytesIO(result.audio), dtype="float32")
    report = {"profile": engine.profiles["promotion_reference"], "style": args.style,
              "delivery": style["delivery"], "tuning": tuning.model_dump(),
              "script_sha256": hashlib.sha256(script.encode()).hexdigest(), "paragraphs": records,
              "audio_seconds": len(samples) / rate, "measured_wpm": count_words(script) * 60 * rate / len(samples),
              "wall_seconds": time.perf_counter() - started, "cpu_seconds": time.process_time() - cpu,
              "rss_before_reference_graph_mib": before, "rss_after_reference_graph_mib": process.memory_info().rss / 1048576,
              "peak": float(np.max(np.abs(samples))), "clipped_samples": int(np.count_nonzero(abs(samples) >= .999)),
              "pitch_shift": False, "subjective_similarity_approved": False, "native_pronunciation_approved": False}
    report["emotion_processing"] = style["delivery"] not in {"natural", "calm", "warm", "empathetic"}
    report["time_stretching"] = tuning.target_wpm is not None
    report["join_edge_fade_ms"] = 4 if style.get("reading") else 0
    (args.output / "measurements.json").write_text(json.dumps(report, indent=2) + "\n")
    (args.output / "script.txt").write_text(script + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in {"paragraphs", "profile"}}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=Path("data/models/hima-bilingual"))
    parser.add_argument("--text", type=Path, default=Path("examples/bright-female-campaign.te.txt"))
    parser.add_argument("--output", type=Path, default=Path(".local/promotion-reference/final"))
    parser.add_argument("--style", choices=STYLES, default="reference")
    render(parser.parse_args())

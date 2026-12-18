"""Master an existing native Bhavana campaign recording with the promotional studio preset."""
import argparse
import hashlib
import io
import json
import subprocess
import time
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import soundfile as sf

from services.speech_types import Speech
from services.standard_voice.tuning import SpeechTuning, count_words, tune_audio


def render(args):
    started = time.perf_counter()
    script = args.text.read_text(encoding="utf-8").strip()
    # Reuse the native-happy source rather than stacking EQ on yesterday's bright export.
    manifest = json.loads(args.source.with_name("measurements.json").read_text())
    if manifest["voice"] != "Bhavana" or manifest["script_sha256"] != hashlib.sha256(script.encode()).hexdigest():
        raise ValueError("Source must be the Bhavana recording of this exact script")
    raw = args.source.read_bytes()
    source, rate = sf.read(io.BytesIO(raw), dtype="float32")
    if source.ndim != 1 or rate != 24000 or not source.size or not np.isfinite(source).all():
        raise ValueError("Invalid native voice source")
    tuning = SpeechTuning(target_wpm=115, gain_db=2, bass_db=0, clarity_db=3,
                          body_db=2, air_db=2, compression=45)
    result = tune_audio(Speech(raw, rate, "Bhavana/happy/promotional"), tuning, count_words(script))
    samples, rate = sf.read(io.BytesIO(result.audio), dtype="float32")
    args.output.mkdir(parents=True, exist_ok=True)
    wav = args.output / "bhavana-promotional.wav"
    wav.write_bytes(result.audio)
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(wav), "-codec:a", "libmp3lame", "-b:a", "128k",
                    str(args.output / "bhavana-promotional.mp3")], check=True, timeout=30)
    def metrics(audio):
        active = audio[np.abs(audio) > .01]
        return {"duration_seconds": len(audio) / rate, "peak": float(np.max(np.abs(audio))),
                "active_rms_dbfs": float(20 * np.log10(np.sqrt(np.mean(active ** 2)))) if active.size else None,
                "clipped_samples": int(np.count_nonzero(np.abs(audio) >= .999))}
    report = {"voice": "Bhavana", "delivery": "happy", "category": "promotional_video",
              "tuning": tuning.model_dump(), "pitch_shift": False, "extra_models": 0,
              "source_sha256": hashlib.sha256(raw).hexdigest(), "script_sha256": manifest["script_sha256"],
              "source": metrics(source), "result": metrics(samples),
              "processing_seconds": time.perf_counter() - started,
              "native_listening_approved": False, "attention_effectiveness_tested": False}
    (args.output / "measurements.json").write_text(json.dumps(report, indent=2) + "\n")
    (args.output / "script.txt").write_text(script + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(".local/bhavana-bright/bhavana-native-happy.wav"))
    parser.add_argument("--text", type=Path, default=Path("examples/bright-female-campaign.te.txt"))
    parser.add_argument("--output", type=Path, default=Path(".local/bhavana-promotional"))
    render(parser.parse_args())

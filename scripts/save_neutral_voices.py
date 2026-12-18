"""Archive the approved neutral sample and a lightly clarified, pitch-preserving variant."""
import hashlib
import io
import json
from pathlib import Path

import numpy as np
import soundfile as sf

from apps.api.settings import Settings
from services.realtime_tts.engine import Audio
from services.realtime_tts.transitions import boundary_audio
from services.speech_types import Speech
from services.standard_voice.saved_presets import NeutralParameters, save_preset
from services.standard_voice.tuning import SpeechTuning, tune_audio
from services.storage import MediaStore


def main():
    settings = Settings()
    source = Path(".local/promotion-reference/clean-neutral/clean-neutral-studio.wav")
    original = source.read_bytes()
    speaker = (Path(settings.bilingual_voice_model_path) / "custom/promotion-reference.safetensors").read_bytes()
    measured = json.loads(source.with_name("measurements.json").read_text())
    if measured["profile"]["voice_sha256"] != hashlib.sha256(speaker).hexdigest():
        raise ValueError("The current speaker differs from the neutral recording")
    tenant = next(p["tenant_id"] for p in settings.api_keys.values() if p["role"] == "admin")
    store = MediaStore(settings)
    baseline = save_preset(settings, store, tenant, "neutral-female-original-v1", "Neutral Female — Original",
                           original, speaker, NeutralParameters())
    tuning = SpeechTuning(clarity_db=1, body_db=-1, air_db=1)
    clarified = tune_audio(Speech(original, 24000, "saved-neutral/clarity-v1"), tuning, 0)
    final, _ = boundary_audio(Audio(clarified.audio, baseline.duration_seconds), None, gap=0, smooth_edges=True)
    before, rate = sf.read(io.BytesIO(original), dtype="float32")
    after, after_rate = sf.read(io.BytesIO(final.wav), dtype="float32")
    assert rate == after_rate == 24000 and before.shape == after.shape
    assert np.isfinite(after).all() and np.max(np.abs(after)) < .99
    assert after[0] == after[-1] == 0
    clear = save_preset(settings, store, tenant, "neutral-female-clear-v1", "Neutral Female — Clear",
                       final.wav, speaker, NeutralParameters(tuning=tuning))
    output = Path(".local/promotion-reference/neutral-clear")
    output.mkdir(parents=True, exist_ok=True)
    (output / "neutral-clear.wav").write_bytes(final.wav)
    report = {"original_audio_sha256": baseline.audio_sha256, "clear_audio_sha256": clear.audio_sha256,
              "original_unchanged": hashlib.sha256(source.read_bytes()).hexdigest() == baseline.audio_sha256,
              "duration_seconds": len(after) / rate, "same_sample_count": True,
              "emotions": False, "pitch_shift": False, "time_stretch": False, "compression": False,
              "tuning": tuning.model_dump(), "peak": float(np.max(np.abs(after))),
              "clipped_samples": int(np.sum(np.abs(after) >= .995)), "edge_fade_ms": 4,
              "perceived_reference_similarity_validated": False}
    (output / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

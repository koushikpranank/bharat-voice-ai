import hashlib
import io
import threading
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

from services.audio import wav_bytes
from services.realtime_tts.engine import Audio, VoiceEngine
from services.realtime_tts.transitions import boundary_audio


def test_reading_joins_reach_zero_without_modifying_the_voiced_middle():
    rate = 24000
    original = (.3 * np.cos(2 * np.pi * 220 * np.arange(rate) / rate)).astype(np.float32)
    raw = wav_bytes(original, rate)
    before, _ = sf.read(io.BytesIO(raw), dtype="float32")
    result, _ = boundary_audio(Audio(raw, 1), 0, gap=.2, smooth_edges=True)
    after, _ = sf.read(io.BytesIO(result.wav), dtype="float32")
    padding, fade = round(.2 * rate), round(.004 * rate)
    assert len(after) == len(before) + padding
    assert result.duration == 1.2
    assert np.count_nonzero(after[:padding]) == 0
    assert after[padding] == after[-1] == 0
    np.testing.assert_array_equal(after[padding + fade:-fade], before[fade:-fade])
    assert abs(before[0]) > .25 and abs(before[-1]) > .25


def test_edge_smoothing_also_applies_when_the_first_phrase_needs_no_padding():
    raw = wav_bytes(np.full(2400, .2, dtype=np.float32), 24000)
    result, _ = boundary_audio(Audio(raw, .1), None, smooth_edges=True)
    samples, _ = sf.read(io.BytesIO(result.wav))
    assert len(samples) == 2400 and result.duration == .1
    assert samples[0] == samples[-1] == 0


def test_conversation_boundary_keeps_legacy_audio_when_smoothing_is_not_requested():
    audio = Audio(wav_bytes(np.full(2400, .2, dtype=np.float32), 24000), .1)
    result, _ = boundary_audio(audio, None)
    assert result is audio


def test_natural_delivery_never_inherits_previous_emotion_processing(monkeypatch):
    from services.realtime_tts import engine as module

    raw = (.2 * np.sin(2 * np.pi * 220 * np.arange(2400) / 24000)).astype(np.float32)
    engine = VoiceEngine.__new__(VoiceEngine)
    engine.profile = {"voice": "Fixture", "seed": 1729, "pause_seconds": .18}
    engine.profiles = {"fixture": engine.profile}
    engine.root = Path("/unused")
    engine.model = SimpleNamespace(language="te", _normalize=lambda text, **_: text,
                                   sp=SimpleNamespace(encode=lambda _: [1]), say=lambda *_, **__: raw.copy())
    def forbidden(*args):
        raise AssertionError("Emotion processing must be bypassed")
    monkeypatch.setattr(module, "express_emotion", forbidden)
    output = engine.render("Hello తెలుగు.", "natural", threading.Event(), "happy", "fixture")
    assert output.wav == wav_bytes(raw, 24000)


def test_loaded_worker_rejects_changed_private_speaker(tmp_path):
    speaker = tmp_path / "speaker.safetensors"
    speaker.write_bytes(b"original")
    engine = VoiceEngine.__new__(VoiceEngine)
    engine.profile = {"voice": "Fixture", "seed": 1729, "pause_seconds": .18,
                      "voice_file": speaker.name, "voice_sha256": hashlib.sha256(b"original").hexdigest()}
    engine.profiles = {"fixture": engine.profile}
    engine.root = tmp_path
    def forbidden(*args, **kwargs):
        raise AssertionError("A changed speaker must not reach inference")
    engine.model = SimpleNamespace(language="te", _normalize=lambda text, **_: text,
                                   sp=SimpleNamespace(encode=lambda _: [1]), say=forbidden)
    speaker.write_bytes(b"replacement")
    with pytest.raises(ValueError, match="speaker changed"):
        engine.render("Hello తెలుగు.", "natural", threading.Event(), voice="fixture")

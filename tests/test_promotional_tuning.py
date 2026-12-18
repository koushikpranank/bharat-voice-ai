import io

import numpy as np
import pytest
import soundfile as sf
from pydantic import ValidationError

from services.audio import wav_bytes
from services.speech_types import Speech
from services.standard_voice.tuning import SpeechTuning, tune_audio


def apply(samples, **controls):
    raw = wav_bytes(samples.astype(np.float32), 24000)
    speech = tune_audio(Speech(raw, 24000, "fixture"), SpeechTuning(**controls), 0)
    return sf.read(io.BytesIO(speech.audio), dtype="float32")[0]


def test_new_controls_default_to_native_audio():
    samples = (.2 * np.sin(2 * np.pi * 220 * np.arange(24000) / 24000)).astype(np.float32)
    native = sf.read(io.BytesIO(wav_bytes(samples, 24000)), dtype="float32")[0]
    np.testing.assert_array_equal(apply(samples), native)


def test_fullness_and_air_lift_distinct_bands_without_pitch_or_duration_change():
    time = np.arange(24000) / 24000
    samples = sum(.04 * np.sin(2 * np.pi * hz * time) for hz in (80, 400, 1200, 7000))
    result = apply(samples, body_db=3, air_db=3)
    before, after = [np.abs(np.fft.rfft(audio[2000:-2000])) for audio in (samples, result)]
    def amplitude(spectrum, hz):
        index = round(hz * 20000 / 24000)
        return spectrum[index - 1:index + 2].max()
    assert len(result) == len(samples)
    for hz in (400, 7000):
        assert amplitude(after, hz) > amplitude(before, hz) * 1.25
    assert amplitude(after, 80) < amplitude(before, 80) * 1.12
    assert amplitude(after, 1200) == pytest.approx(amplitude(before, 1200), rel=.03)


def test_compression_narrows_loud_quiet_difference_and_preserves_silence():
    tone = np.sin(2 * np.pi * 220 * np.arange(24000) / 24000)
    samples = np.r_[np.zeros(24000), .04 * tone, .45 * tone, np.zeros(24000)]
    result = apply(samples, compression=45)
    def rms(audio):
        return np.sqrt(np.mean(audio ** 2))
    assert len(result) == len(samples)
    assert rms(result[55000:70000]) / rms(result[30000:45000]) < .45 / .04
    assert np.max(np.abs(result[:24000])) == 0
    assert np.isfinite(result).all() and np.max(np.abs(result)) < .999


@pytest.mark.parametrize("controls", [{"body_db": 7}, {"air_db": float("nan")},
                                     {"compression": -1}, {"compression": 101}])
def test_new_controls_reject_invalid_settings(controls):
    with pytest.raises(ValidationError):
        SpeechTuning(**controls)

import numpy as np
import pytest

from services.standard_voice.delivery import deep_clear, join_sentences


def test_natural_delivery_keeps_audio_samples_and_timing():
    first, second = np.ones(1000, dtype=np.float32) * .2, np.ones(1000, dtype=np.float32) * .3
    np.testing.assert_array_equal(join_sentences([first, second], 1000, "natural"), np.concatenate([first, second]))


def test_calm_delivery_adds_breathing_room_without_changing_voiced_pitch():
    rate = 10000
    original = .2 * np.sin(2*np.pi*130*np.arange(rate//2)/rate).astype(np.float32)
    result = join_sentences([original, original], rate, "calm")
    assert len(result) >= len(original)*2 + round(rate*(.04+.08+.15))
    # Beyond the six-ms fades the original waveform is unchanged: no pitch shifting.
    begin = round(.04*rate)
    np.testing.assert_allclose(result[begin+100:begin+1000], original[100:1000], atol=1e-7)
    assert abs(result).max() <= abs(original).max()


def test_existing_sentence_silence_is_not_padded_twice():
    rate = 1000
    first = np.r_[np.ones(500)*.2, np.zeros(200)]
    second = np.r_[np.zeros(200), np.ones(500)*.2]
    result = join_sentences([first, second], rate, "calm")
    # Keep 60 ms around detected speech; cap the combined boundary at 160 ms.
    assert len(result) == 500+60+40+60+500+40+80


def test_edge_trim_retains_quiet_consonants_and_internal_pause():
    rate = 1000
    speech = np.r_[np.ones(100)*.004, np.ones(200)*.2, np.zeros(80), np.ones(200)*.2, np.ones(100)*.004]
    result = join_sentences([np.r_[np.zeros(500),speech,np.zeros(600)]], rate, "calm")
    assert len(result) < 1000
    # Low-energy consonants exceed the -36 dB threshold and are retained.
    assert np.sum(np.isclose(result,.004)) == 200
    assert np.sum(np.isclose(result,.2)) == 400


def test_tone_preserves_duration_pitch_headroom_and_input():
    rate = 24000
    t = np.arange(rate)/rate
    original = (.5*np.sin(2*np.pi*150*t)+.45*np.sin(2*np.pi*1000*t)).astype(np.float32)
    before = original.copy()
    result = deep_clear(original,rate)
    assert len(result) == len(original)
    assert abs(result).max() <= .950001
    np.testing.assert_array_equal(original,before)
    spectra = [abs(np.fft.rfft(x)) for x in [original,result]]
    assert spectra[1][150]/spectra[1][1000] > spectra[0][150]/spectra[0][1000]
    assert np.argmax(spectra[1]) == 150


def test_tone_preserves_upper_frequencies_and_adds_presence():
    rate = 24000
    t = np.arange(rate)/rate
    original = (.2*np.sin(2*np.pi*220*t)+.12*np.sin(2*np.pi*2500*t)+.1*np.sin(2*np.pi*7000*t)).astype(np.float32)
    result = deep_clear(original,rate,soft=True)
    before,after = [abs(np.fft.rfft(samples)) for samples in [original,result]]
    assert len(result) == len(original)
    assert np.argmax(after) == 220
    assert after[220] > before[220]
    assert after[2500] >= before[2500]
    assert after[7000] == pytest.approx(before[7000], rel=.005)
    assert abs(result).max() < .95


def test_calm_audio_has_smooth_edges_and_does_not_modify_input():
    original = np.ones(1000, dtype=np.float32)*.5
    before = original.copy()
    result = join_sentences([original], 1000, "calm")
    assert result[0] == result[-1] == 0
    np.testing.assert_array_equal(original, before)


def test_invalid_samples_and_empty_generation_fail_explicitly():
    with pytest.raises(ValueError, match="Invalid generated"):
        join_sentences([np.array([float("nan")])], 1000, "calm")
    with pytest.raises(ValueError, match="No generated"):
        join_sentences([], 1000, "calm")


def test_emotion_transition_eases_levels_without_changing_sentence_length():
    from services.standard_voice.delivery import smooth_delivery_boundaries

    rate = 22050
    time = np.arange(rate) / rate
    left = (.20 * np.sin(2 * np.pi * 440 * time)).astype(np.float32)
    right = (.12 * np.sin(2 * np.pi * 440 * time)).astype(np.float32)
    tail, head = smooth_delivery_boundaries([left, right], rate, ["angry", "sad"])
    window = rate // 30

    def rms(samples):
        return np.sqrt(np.mean(samples ** 2))

    assert len(tail) == len(left) and len(head) == len(right)
    np.testing.assert_array_equal(tail[:rate // 2], left[:rate // 2])
    np.testing.assert_array_equal(head[rate // 2:], right[rate // 2:])
    assert abs(rms(tail[-window:]) - rms(head[:window])) < abs(rms(left[-window:]) - rms(right[:window])) / 2

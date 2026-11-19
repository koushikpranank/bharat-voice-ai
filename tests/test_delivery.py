import numpy as np
import pytest

from services.standard_voice.delivery import join_sentences


def test_natural_delivery_keeps_audio_samples_and_timing():
    first, second = np.ones(1000, dtype=np.float32) * .2, np.ones(1000, dtype=np.float32) * .3
    np.testing.assert_array_equal(join_sentences([first, second], 1000, "natural"), np.concatenate([first, second]))


def test_calm_delivery_adds_breathing_room_without_changing_voiced_pitch():
    rate = 10000
    original = .2 * np.sin(2*np.pi*130*np.arange(rate//2)/rate).astype(np.float32)
    result = join_sentences([original, original], rate, "calm")
    assert len(result) >= len(original)*2 + round(rate*(.12+.18+.28))
    # Beyond the six-ms fades the original waveform is unchanged: no pitch shifting.
    begin = round(.12*rate)
    np.testing.assert_allclose(result[begin+100:begin+1000], original[100:1000], atol=1e-7)
    assert abs(result).max() <= abs(original).max()


def test_existing_sentence_silence_is_not_padded_twice():
    rate = 1000
    first = np.r_[np.ones(500)*.2, np.zeros(200)]
    second = np.r_[np.zeros(200), np.ones(500)*.2]
    result = join_sentences([first, second], rate, "calm")
    assert len(result) == len(first)+len(second)+120+180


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

import io
from types import SimpleNamespace

import pytest
from conftest import audio_fixture
from fastapi import HTTPException

from services.providers import Speech
from services.standard_voice.piper import StandardTeluguVoice


def test_standard_speech_needs_no_voice_profile_or_reference(client):
    calls = []
    class StandardFixture:
        configured = True

        async def synthesize(self, text, language, *, delivery="calm", pace=1.4, tone="deep_clear"):
            assert pace == 1.4 and tone == "deep_clear"
            calls.append((text, language, delivery))
            return Speech(audio_fixture(.5), 24000, "TEST_STANDARD_FIXTURE_NOT_SPEECH")
    client.app.state.providers.standard_tts = StandardFixture()
    result = client.post("/v1/tts/standard", json={"text": "నమస్కారం", "language_code": "te-IN"})
    assert result.status_code == 200
    assert result.headers["content-type"] == "audio/wav"
    assert result.headers["x-voice-mode"] == "standard"
    assert result.content.startswith(b"RIFF")
    assert calls == [("నమస్కారం", "te-IN", "calm")]
    assert result.headers["x-delivery-profile"] == "calm"
    assert result.headers["x-speech-pace"] == "1.4"
    assert result.headers["x-speech-tone"] == "deep_clear"
    assert result.headers["x-audio-duration-seconds"] == "0.500"
    natural = client.post("/v1/tts/standard", json={"text": "నమస్కారం", "language_code": "te-IN", "delivery": "natural"})
    assert natural.status_code == 200
    assert natural.headers["x-delivery-profile"] == "natural"
    assert calls[-1] == ("నమస్కారం", "te-IN", "natural")
    assert client.get("/v1/voices").json() == []
    capability = client.get("/v1/capabilities").json()
    assert capability["standard_tts"]["configured"] is True
    assert capability["standard_tts"]["voice_cloning"] is False
    assert capability["tts"]["configured"] is False


def test_standard_speech_retains_api_access_checks(client):
    payload = {"text": "నమస్కారం", "language_code": "te-IN"}
    assert client.post("/v1/tts/standard", json=payload, headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert client.post("/v1/tts/standard", json=payload, headers={"Authorization": "Bearer review"}).status_code == 403


def test_missing_standard_engine_is_actionable_and_not_reported_as_ready(client):
    response = client.post("/v1/tts/standard", json={"text": "నమస్కారం", "language_code": "te-IN"})
    assert response.status_code == 503
    assert "not installed" in response.json()["detail"]
    assert client.get("/v1/capabilities").json()["standard_tts"]["configured"] is False


async def test_standard_voice_does_not_silently_speak_another_language():
    provider = StandardTeluguVoice(SimpleNamespace(standard_voice_model_path=""))
    with pytest.raises(HTTPException, match="supports Telugu"):
        await provider.synthesize("नमस्ते", "hi-IN")


async def test_standard_voice_rejects_blank_text():
    provider = StandardTeluguVoice(SimpleNamespace(standard_voice_model_path=""))
    with pytest.raises(HTTPException, match="Enter Telugu"):
        await provider.synthesize("   ", "te-IN")


@pytest.mark.parametrize(("voice_name", "length_scale"), [("padmavathi", 1.10/1.4), ("venkatesh", 1.0/1.4)])
def test_piper_adapter_returns_playable_wave_without_using_a_reference(monkeypatch, voice_name, length_scale):
    # Audio fixtures verify the adapter only; real model inference is a separate smoke check.
    import sys

    import soundfile as sf

    raw = audio_fixture(.5)
    class PiperFixture:
        def synthesize(self, text, *, syn_config):
            assert text == "నమస్కారం"
            assert syn_config.length_scale == length_scale
            assert syn_config.volume == pytest.approx(.70 * (.94 if voice_name == "padmavathi" else 1))
            samples, rate = sf.read(io.BytesIO(raw))
            yield SimpleNamespace(sample_rate=rate, audio_float_array=samples)
    monkeypatch.setitem(sys.modules, "piper", SimpleNamespace(PiperVoice=None, SynthesisConfig=lambda **kw: SimpleNamespace(**kw)))
    provider = StandardTeluguVoice(SimpleNamespace(standard_voice_model_path=f"te_IN-{voice_name}-medium.onnx"))
    monkeypatch.setattr(StandardTeluguVoice, "configured", property(lambda self: True))
    provider.voice = PiperFixture()
    speech = provider._synthesize("నమస్కారం")
    assert speech.sample_rate == 24000
    assert speech.audio.startswith(b"RIFF")
    assert voice_name in speech.model_version
    assert speech.model_version.endswith("/calm/pace-1.4/deep_clear")


def test_standard_delivery_options_are_validated(client):
    payload = {"text": "నమస్కారం", "language_code": "te-IN", "delivery": "guess_my_emotion"}
    assert client.post("/v1/tts/standard", json=payload).status_code == 422


@pytest.mark.parametrize("options", [{"pace": 0}, {"pace": 3}, {"tone": "unknown"}])
def test_standard_pace_and_tone_bounds(client, options):
    assert client.post("/v1/tts/standard", json={"text": "నమస్కారం", "language_code": "te-IN", **options}).status_code == 422


def test_pronunciation_overrides_match_whole_words_and_preserve_other_text():
    from services.standard_voice.pronunciation import Pronunciation, apply_pronunciations

    entries = [Pronunciation(word="UPI", say_as="U P I")]
    assert apply_pronunciations("UPI, superUPI మరియు upi.", entries) == "U P I, superUPI మరియు U P I."


def test_bilingual_input_keeps_original_scripts_and_word_order():
    from services.standard_voice.pronunciation import spoken_spans

    text = "నమస్కారం, check the receipt. మీ order number పంపండి."
    spans = spoken_spans(text)
    assert spans == [
        ("te", "నమస్కారం, "), ("en", "check the receipt. "), ("te", "మీ "),
        ("en", "order number "), ("te", "పంపండి."),
    ]
    assert "".join(span for _, span in spans) == text


def test_mixed_paragraph_keeps_word_context_and_one_pace():
    from dataclasses import dataclass

    import numpy as np

    @dataclass
    class Config:
        length_scale: float = 1.0
        noise_scale: float = .5
        noise_w_scale: float = .6

    class Voice:
        config = SimpleNamespace(sample_rate=22050)

        def __init__(self):
            self.calls = []

        def synthesize(self, text, *, syn_config):
            self.calls.append((text, syn_config.length_scale))
            yield SimpleNamespace(audio_float_array=np.full(2205, .1, dtype=np.float32))

    provider = StandardTeluguVoice(SimpleNamespace(standard_voice_model_path=""))
    provider.voice = Voice()
    audio, rate = provider._read_mixed("దయచేసి payment receipt చూడండి.\n\nధన్యవాదాలు.", Config(), "calm", None)
    assert provider.voice.calls == [
        ("దయచేసి payment receipt చూడండి.", 1.0), ("ధన్యవాదాలు.", 1.0),
    ]
    assert rate == 22050 and audio.size > 2 * 2205

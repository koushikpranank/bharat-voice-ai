import io
import wave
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

        async def synthesize(self, text, language):
            calls.append((text, language))
            return Speech(audio_fixture(.5), 24000, "TEST_STANDARD_FIXTURE_NOT_SPEECH")
    client.app.state.providers.standard_tts = StandardFixture()
    result = client.post("/v1/tts/standard", json={"text": "నమస్కారం", "language_code": "te-IN"})
    assert result.status_code == 200
    assert result.headers["content-type"] == "audio/wav"
    assert result.headers["x-voice-mode"] == "standard"
    assert result.content.startswith(b"RIFF")
    assert calls == [("నమస్కారం", "te-IN")]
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


def test_piper_adapter_returns_playable_wave_without_using_a_reference(monkeypatch):
    # Audio fixtures verify the adapter only; real model inference is a separate smoke check.
    raw = audio_fixture(.5)
    class PiperFixture:
        def synthesize_wav(self, text, target):
            with wave.open(io.BytesIO(raw), "rb") as source:
                target.setparams(source.getparams())
                target.writeframes(source.readframes(source.getnframes()))
    provider = StandardTeluguVoice(SimpleNamespace(standard_voice_model_path=""))
    monkeypatch.setattr(StandardTeluguVoice, "configured", property(lambda self: True))
    provider.voice = PiperFixture()
    speech = provider._synthesize("నమస్కారం")
    assert speech.sample_rate == 24000
    assert speech.audio.startswith(b"RIFF")
    assert "padmavathi" in speech.model_version

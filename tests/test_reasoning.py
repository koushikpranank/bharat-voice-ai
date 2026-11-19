import io
from unittest.mock import AsyncMock

import httpx
import numpy as np
import pytest
import soundfile as sf
from conftest import audio_fixture

from services.providers import WhisperSTT
from services.reasoning import OllamaLLM, search_knowledge
from services.speech_input import RecognitionIssue


@pytest.mark.parametrize("language", ["hi-IN", "te-IN", "ta-IN", "kn-IN", "ml-IN"])
def test_transcription_and_reasoning_contract(client, language):
    result = client.post("/v1/stt/transcribe", data={"language_code": language},
                         files={"file": ("test.wav", audio_fixture(1), "audio/wav")})
    assert result.status_code == 200, result.text
    assert result.json()["language_code"] == language
    response = client.post("/v1/llm/respond", json={"text": result.json()["text"], "language_code": language})
    assert response.status_code == 200
    assert response.json()["synthetic_voice_generated"] is False


def test_knowledge_has_no_fabricated_business_records():
    assert search_knowledge("Where is my order?", "unknown")["results"] == []
    assert search_knowledge("Create appointment", "local")["transactions_supported"] is False


async def test_llm_denies_unauthorized_tool(client, monkeypatch):
    settings = client.app.state.settings.model_copy(update={"ollama_model": "candidate"})
    response = httpx.Response(200, json={"message": {"tool_calls": [
        {"function": {"name": "transfer_money", "arguments": {}}}]}}, request=httpx.Request("POST", "http://test"))
    monkeypatch.setattr(httpx.AsyncClient, "post", AsyncMock(return_value=response))
    from fastapi import HTTPException
    with pytest.raises(HTTPException, match="unauthorized tool"):
        await OllamaLLM(settings).respond("test", "te-IN", [], "a")


async def test_whisper_requires_local_snapshot(client):
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        await WhisperSTT(client.app.state.settings).transcribe(io.BytesIO(b"").getvalue(), "te-IN")


def test_silent_recording_reports_input_problem_without_http_422(client):
    raw = io.BytesIO()
    sf.write(raw, np.zeros(32000, dtype=np.float32), 16000, format="WAV")
    class MustNotRun:
        async def transcribe(self, *args):
            raise AssertionError("Do not send silent microphone samples to recognition")
    client.app.state.providers.stt = MustNotRun()
    response = client.post("/v1/stt/transcribe", data={"language_code": "te-IN"},
                           files={"file": ("silent.wav", raw.getvalue(), "audio/wav")})
    assert response.status_code == 200
    assert response.json()["status"] == "no_audio"
    assert response.json()["text"] == ""
    assert "physical microphone" in response.json()["message"]


def test_unrecognized_speech_is_a_normal_recognition_result(client):
    class NoSpeech:
        async def transcribe(self, *args):
            raise RecognitionIssue("no_speech", "Speak clearly and try another microphone.")
    client.app.state.providers.stt = NoSpeech()
    response = client.post("/v1/stt/transcribe", data={"language_code": "te-IN"},
                           files={"file": ("test.wav", audio_fixture(1), "audio/wav")})
    assert response.status_code == 200
    assert response.json()["status"] == "no_speech"


def test_corrupt_audio_still_returns_validation_error(client):
    response = client.post("/v1/stt/transcribe", data={"language_code": "te-IN"},
                           files={"file": ("bad.wav", b"invalid", "audio/wav")})
    assert response.status_code == 422

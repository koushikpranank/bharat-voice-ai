import io
from unittest.mock import AsyncMock

import httpx
import pytest
from conftest import audio_fixture

from services.providers import WhisperSTT
from services.reasoning import OllamaLLM, search_knowledge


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

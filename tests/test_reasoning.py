import io
from types import SimpleNamespace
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


@pytest.mark.parametrize(("language", "spoken"), [
    ("te-IN", "హలో! హాయ్! నేను కౌశిక్. ఇది మా voice-cloning app. ధన్యవాదాలు!"),
    ("hi-IN", "नमस्ते! मेरा नाम कौशिक है। यह हमारा voice-cloning app है।"),
    ("ta-IN", "வணக்கம்! இது எங்கள் voice-cloning app. நன்றி!"),
    ("kn-IN", "ನಮಸ್ಕಾರ! ಇದು ನಮ್ಮ voice-cloning app. ಧನ್ಯವಾದಗಳು!"),
    ("ml-IN", "നമസ്കാരം! ഇത് ഞങ്ങളുടെ voice-cloning app. നന്ദി!"),
])
def test_original_script_and_mixed_words_pass_through_without_translation(client, language, spoken):
    # Inject decoder output, not an accuracy benchmark or a claim about this user's words.
    calls = []
    class Decoder:
        model = SimpleNamespace(is_multilingual=True)

        def transcribe(self, audio, **options):
            calls.append(options)
            return iter([SimpleNamespace(text=spoken)]), SimpleNamespace(language=language[:2], language_probability=1)

    provider = WhisperSTT(client.app.state.settings)
    provider.model = Decoder()
    client.app.state.providers.stt = provider
    client.app.state.providers.llm = None  # Recognition must never call a rewriting/translation model.
    response = client.post("/v1/stt/transcribe", data={"language_code": language, "task": "translate"},
                           files={"file": ("speech.wav", audio_fixture(1), "audio/wav")})
    assert response.status_code == 200, response.text
    assert response.json()["text"] == spoken
    assert response.json()["language_code"] == language
    assert calls[0]["task"] == "transcribe"
    assert calls[0]["language"] == language[:2]
    assert calls[0]["multilingual"] is False
    assert calls[0]["temperature"] == 0
    assert calls[0]["beam_size"] == 5
    assert calls[0]["condition_on_previous_text"] is False


def test_spelling_hints_reach_recognition_without_replacing_words(client):
    received = []
    class Recognition:
        async def transcribe(self, audio, language, *, spelling_hints=None):
            received.append(spelling_hints)
            from services.providers import Transcript
            return Transcript("చెప్పిన మాటలు", language, 1)
    client.app.state.providers.stt = Recognition()
    response = client.post("/v1/stt/transcribe", data={"language_code": "te-IN", "spelling_hints": "కౌశిక్, Bharat Voice"},
                           files={"file": ("speech.wav", audio_fixture(1), "audio/wav")})
    assert response.status_code == 200
    assert received == ["కౌశిక్, Bharat Voice"]
    assert response.json()["text"] == "చెప్పిన మాటలు"
    too_long = client.post("/v1/stt/transcribe", data={"language_code": "te-IN", "spelling_hints": "x" * 501},
                          files={"file": ("speech.wav", audio_fixture(1), "audio/wav")})
    assert too_long.status_code == 422
    assert len(received) == 1


def test_english_only_checkpoint_cannot_silently_replace_regional_recognition(client):
    from fastapi import HTTPException
    provider = WhisperSTT(client.app.state.settings)
    provider.model = SimpleNamespace(model=SimpleNamespace(is_multilingual=False))
    with pytest.raises(HTTPException, match="multilingual checkpoint"):
        provider._transcribe(b"test", "te-IN")


async def test_isolated_stt_can_keep_full_encoder_context_for_short_turns(client):
    from services.whisper_decoder import encoder_frame_limit

    observed = []

    class Decoder:
        model = SimpleNamespace(is_multilingual=True)

        def transcribe(self, *args, **options):
            observed.append((encoder_frame_limit.get(), options["beam_size"]))
            return iter([SimpleNamespace(text="మీ order number చెప్పండి")]), SimpleNamespace(
                language="te", language_probability=1)

    settings = client.app.state.settings.model_copy(update={"whisper_min_encoder_seconds": 30})
    provider = WhisperSTT(settings)
    provider.model = Decoder()
    await provider.transcribe(audio_fixture(2), "te-IN", quick=True)
    assert observed == [(3000, 1)]
    assert encoder_frame_limit.get() is None


async def test_balanced_stt_keeps_a_larger_text_budget_without_timestamp_work(client):
    observed = []

    class Decoder:
        model = SimpleNamespace(is_multilingual=True)

        def transcribe(self, *args, **options):
            observed.append(options)
            return iter([SimpleNamespace(text="మీ payment receipt")]), SimpleNamespace(language="te", language_probability=1)

    settings = client.app.state.settings.model_copy(update={"whisper_spoken_profile": "balanced", "whisper_min_encoder_seconds": 30})
    provider = WhisperSTT(settings)
    provider.model = Decoder()
    await provider.transcribe(audio_fixture(2), "te-IN", quick=True)
    assert observed[0]["max_new_tokens"] == 256
    assert observed[0]["without_timestamps"] is True
    assert observed[0]["beam_size"] == 1
    assert observed[0]["task"] == "transcribe"

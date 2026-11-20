import json
from types import SimpleNamespace

import httpx
import pytest
from conftest import audio_fixture, enroll

from services.providers import Speech
from services.sentiment import LocalSentiment, choose_mood, result


@pytest.mark.parametrize("text,language", [("చాలా బాగుంది", "te-IN"), ("बहुत अच्छा", "hi-IN"),
    ("ತುಂಬಾ ಚೆನ್ನಾಗಿದೆ", "kn-IN"), ("വളരെ നല്ലത്", "ml-IN"), ("மிகவும் நல்லது", "ta-IN")])
async def test_local_classifier_receives_native_text_and_validates_structured_output(monkeypatch, text, language):
    original = httpx.AsyncClient
    def handle(request):
        body = json.loads(request.content)
        assert body["format"]["properties"]["sentiment"]["enum"] == ["positive", "negative", "neutral", "uncertain"]
        assert json.loads(body["messages"][-1]["content"])["text"] == text
        assert not body.get("tools")
        assert body["options"]["num_ctx"] == 4096
        return httpx.Response(200, json={"message":{"content":'{"sentiment":"positive"}'}})
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs))
    settings = SimpleNamespace(ollama_model="TEST_ONLY", ollama_expected_digest="", ollama_url="http://localhost:11434", sentiment_timeout_seconds=1)
    value = await LocalSentiment(settings).analyze(text, language)
    assert value["suggested_mood"] == "warm"
    assert value["quality_validated"] is False
    assert value["confidence_calibrated"] is False


async def test_invalid_classifier_output_falls_back_without_fabricated_confidence(monkeypatch):
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(
        lambda _: httpx.Response(200, json={"message":{"content":'{"sentiment":"clinically depressed"}'}})), **kwargs))
    settings = SimpleNamespace(ollama_model="TEST_ONLY", ollama_expected_digest="", ollama_url="http://localhost:11434", sentiment_timeout_seconds=1)
    value = await LocalSentiment(settings).analyze("text", "te-IN")
    assert value["status"] == "unavailable"
    assert value["sentiment"] == "uncertain"
    assert value["suggested_mood"] == "calm"


async def test_changed_pinned_model_never_classifies(monkeypatch):
    original = httpx.AsyncClient
    def handle(request):
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json={"models":[{"name":"TEST_ONLY","digest":"changed"}]})
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs))
    settings = SimpleNamespace(ollama_model="TEST_ONLY", ollama_expected_digest="expected", ollama_url="http://localhost:11434", sentiment_timeout_seconds=1)
    assert (await LocalSentiment(settings).analyze("hello", "te-IN"))["status"] == "unavailable"


async def test_manual_mood_never_calls_sentiment_model():
    class MustNotRun:
        async def analyze(self, *_):
            raise AssertionError("Explicit mood must override inference")
    value = await choose_mood(MustNotRun(), "a negative sentence", "te-IN", "warm")
    assert value["status"] == "manual"
    assert value["selected_mood"] == "warm"


@pytest.mark.parametrize("label,expected", [("positive","warm"),("negative","empathetic"),("neutral","calm"),("uncertain","calm")])
def test_auto_sentiment_changes_standard_delivery_and_keeps_every_word(client, label, expected):
    calls = []
    class Classifier:
        async def analyze(self, text, language):
            return result(label, "classified", "TEST_ONLY")
    class Standard:
        async def synthesize(self, text, language, *, delivery, pace, tone):
            assert pace == 1.15 and tone == "original"
            calls.append((text, language, delivery))
            return Speech(audio_fixture(.5), 24000, "TEST_ONLY")
    client.app.state.providers.sentiment = Classifier()
    client.app.state.providers.standard_tts = Standard()
    text = "హలో! యా... ఇదే మాట."
    response = client.post("/v1/tts/standard", json={"text":text,"language_code":"te-IN","mood":"auto", "pace":1.15, "tone":"original"})
    assert response.status_code == 200
    assert calls == [(text,"te-IN",expected)]
    assert response.headers["x-text-sentiment"] == label
    assert response.headers["x-delivery-profile"] == expected


def test_missing_classifier_is_reported_and_speech_remains_usable(client):
    class Standard:
        async def synthesize(self, text, language, *, delivery, pace, tone):
            assert delivery == "calm"
            return Speech(audio_fixture(.5), 24000, "TEST_ONLY")
    client.app.state.providers.standard_tts = Standard()
    response = client.post("/v1/tts/standard", json={"text":"నమస్కారం","language_code":"te-IN","mood":"auto"})
    assert response.status_code == 200
    assert response.headers["x-sentiment-status"] == "unavailable"
    assert client.post("/v1/sentiment/analyze", json={"text":"hello","language_code":"te-IN"},
                       headers={"Authorization":"Bearer review"}).status_code == 403


def test_neutral_reference_fallback_does_not_claim_an_emotional_clone(client):
    client.app.state.settings.workflow_mode = "internal"
    voice = enroll(client)
    assert client.post(f"/v1/voices/{voice}/approve").status_code == 200
    response = client.post("/v1/tts/synthesize", json={"voice_id":voice,"text":"నమస్కారం", "language_code":"te-IN","mood":"warm"})
    assert response.status_code == 200
    value = response.json()
    assert value["mood"]["selected_mood"] == "warm"
    assert value["mood"]["delivery_applied"] is False
    assert value["mood"]["learned_emotion_control"] is False
    assert value["prosody"]["reference_style"] == "neutral"


def test_assistant_uses_input_sentiment_for_reply_tone_without_rewriting_input(client):
    calls = []
    class Classifier:
        async def analyze(self, text, language):
            calls.append((text, language))
            return result("negative", "classified", "TEST_ONLY")
    class Assistant:
        async def respond(self, text, language, history, tenant_id, *, delivery_intent=None):
            assert delivery_intent == "empathetic"
            assert text == "నా సమస్య ఇంకా పరిష్కారం కాలేదు"
            return "మీ సమస్యను పరిష్కరించడానికి సహాయం చేస్తాను."
    client.app.state.providers.sentiment = Classifier()
    client.app.state.providers.llm = Assistant()
    payload = {"text":"నా సమస్య ఇంకా పరిష్కారం కాలేదు","language_code":"te-IN","mood":"auto"}
    response = client.post("/v1/llm/respond",json=payload)
    assert response.status_code == 200
    assert response.json()["input_sentiment"]["selected_mood"] == "empathetic"
    assert calls == [(payload["text"],"te-IN")]

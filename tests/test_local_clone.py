import io

import httpx
import numpy as np
import pytest
import soundfile as sf
from conftest import audio_fixture, enroll
from fastapi.testclient import TestClient

from services.f5_worker import main as worker
from services.f5_worker.model import reference_audio
from services.providers import WorkerTTS


def test_reference_cleanup_keeps_whole_speech_and_original_bytes():
    rate = 24000
    speech = .1*np.sin(2*np.pi*150*np.arange(rate*3)/rate)
    padded = np.r_[np.zeros(rate), speech, np.zeros(rate)]
    buffer = io.BytesIO()
    sf.write(buffer, padded, rate, format="WAV", subtype="FLOAT")
    raw = buffer.getvalue()
    cleaned, actual_rate = reference_audio(raw)
    assert actual_rate == rate
    assert 3.1 < len(cleaned)/rate < 3.2
    np.testing.assert_allclose(cleaned[round(.08*rate):round(3.08*rate)], speech, atol=1e-7)
    assert buffer.getvalue() == raw


@pytest.mark.parametrize("duration", [.5, 11])
def test_reference_limits_are_actionable(duration):
    with pytest.raises(ValueError, match="3–10 second"):
        reference_audio(audio_fixture(duration))


def test_private_worker_routes_exact_text_and_reference_without_stock_fallback(monkeypatch):
    calls = []
    raw = audio_fixture(4)
    class ModelFixture:
        def synthesize(self, reference, transcript, text, pace):
            calls.append((reference, transcript, text, pace))
            return audio_fixture(.5)  # Contract fixture, never a quality result.
    monkeypatch.setattr(worker, "TeluguReferenceVoice", ModelFixture)
    monkeypatch.setenv("WORKER_API_KEY", "x"*48)
    with TestClient(worker.app) as client:
        assert client.get("/healthz").status_code == 401
        client.headers["Authorization"] = "Bearer "+"x"*48
        assert client.get("/healthz").json()["identity_quality_validated"] is False
        payload = {"text":"నమస్కారం","language_code":"te-IN","reference_language_code":"te-IN",
                   "reference_transcript":"నా పేరు కౌశిక్","pace":1.2}
        response = client.post("/synthesize",data=payload,files={"reference":("ref.wav",raw,"audio/wav")})
        assert response.status_code == 200
        assert calls == [(raw,payload["reference_transcript"],payload["text"],1.2)]
        payload["language_code"] = "hi-IN"
        assert client.post("/synthesize",data=payload,files={"reference":("ref.wav",raw,"audio/wav")}).status_code == 422
        assert len(calls) == 1


def test_studio_local_worker_forwards_pace_and_rejects_untrained_language(client,monkeypatch):
    client.app.state.settings.workflow_mode = "internal"
    voice = enroll(client)
    assert client.post(f"/v1/voices/{voice}/approve").status_code == 200
    settings = client.app.state.settings
    settings.tts_worker_backend = "f5_openbible_telugu"
    settings.tts_worker_url = "http://reference-worker.test"
    settings.tts_worker_key = "test-private-worker"
    original = httpx.AsyncClient
    def handle(request):
        assert b'name="pace"' in request.content and b'1.2' in request.content
        assert b'name="reference_transcript"' in request.content
        return httpx.Response(200,content=audio_fixture(.5),headers={"X-Model-Version":"TEST_REFERENCE_FIXTURE"})
    monkeypatch.setattr(httpx,"AsyncClient",lambda **kw: original(transport=httpx.MockTransport(handle),**kw))
    client.app.state.providers.tts = WorkerTTS(settings)
    payload = {"voice_id":voice,"text":"నమస్కారం","language_code":"te-IN","pace":1.2}
    result = client.post("/v1/tts/synthesize",json=payload)
    assert result.status_code == 200
    assert result.json()["identity_quality_validated"] is False
    payload["language_code"] = "hi-IN"
    assert client.post("/v1/tts/synthesize",json=payload).status_code == 422
    assert client.get("/v1/capabilities").json()["tts"]["languages"] == ["te-IN"]

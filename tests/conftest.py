import io
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from apps.api.db import Base, make_database
from apps.api.main import create_app
from apps.api.settings import Settings
from services.providers import Speech, Transcript


def audio_fixture(seconds=9):
    rate = 24000
    samples = np.arange(int(rate * seconds)) / rate
    # Deliberately synthetic unit fixture: never a real speech/model-quality benchmark.
    envelope = ((samples % 1) < .7).astype(float)
    audio = .12 * np.sin(2 * np.pi * 180 * samples) * envelope
    output = io.BytesIO()
    sf.write(output, audio, rate, format="WAV")
    return output.getvalue()


class TestSTT:
    async def transcribe(self, audio, language):
        return Transcript("నమస్కారం", language or "te-IN", .95)


class TestLLM:
    async def respond(self, text, language, history, tenant_id):
        return "మీకు ఎలా సహాయం చేయాలి?"


class TestTTS:
    async def synthesize(self, text, language, reference, transcript):
        return Speech(audio_fixture(.5), 24000, "TEST_FIXTURE_NOT_SPEECH")


@pytest.fixture
def client(tmp_path):
    settings = Settings(_env_file=None, workflow_mode="reviewed", database_url=f"sqlite:///{tmp_path / 'test.db'}",
        media_root=tmp_path / "media", media_key=Fernet.generate_key().decode(),
        api_keys={"owner": {"tenant_id": "a", "actor_id": "alice", "role": "admin"},
                  "review": {"tenant_id": "a", "actor_id": "ravi", "role": "reviewer"},
                  "other": {"tenant_id": "b", "actor_id": "bob", "role": "admin"}},
        rate_limit_per_minute=10000)
    engine, _ = make_database(settings.database_url)
    Base.metadata.create_all(engine)
    engine.dispose()
    providers = SimpleNamespace(stt=TestSTT(), llm=TestLLM(), tts=TestTTS())
    with TestClient(create_app(settings, providers)) as test_client:
        test_client.headers["Authorization"] = "Bearer owner"
        yield test_client


def enroll(client, language="te-IN"):
    response = client.post("/v1/voices", json={"name": "My voice", "speaker_id": "speaker-1"})
    assert response.status_code == 201, response.text
    voice = response.json()["id"]
    assert client.post(f"/v1/voices/{voice}/consent", json={"version": "consent-v1",
        "scope": "Synthetic assistant voice for this tenant only.",
        "evidence": "Speaker gave explicit recorded permission in supervised enrollment.",
        "speaker_attested": True}).status_code == 200
    assert client.post(f"/v1/voices/{voice}/consent/verify", headers={"Authorization": "Bearer review"},
        json={"verification_note": "Independently checked permission and speaker control."}).status_code == 200
    assert client.post(f"/v1/voices/{voice}/recordings", data={"language_code": language,
        "style": "neutral", "transcript": "Verified reference transcript", "transcript_verified": "true"},
        files={"file": ("reference.wav", audio_fixture(), "audio/wav")}).status_code == 201
    analyzed = client.post(f"/v1/voices/{voice}/analyze")
    assert analyzed.status_code == 200, analyzed.text
    assert analyzed.json()["recordings"][0]["qc_status"] == "approved"
    return voice


def activate(client, voice, language="te-IN"):
    for index in range(10):
        generated = client.post(f"/v1/voices/{voice}/trials", json={"voice_id": voice,
            "language_code": language, "text": f"Held-out test sentence {index}"})
        assert generated.status_code == 200, generated.text
    for trial in client.get(f"/v1/voices/{voice}/trials").json():
        assert client.post(f"/v1/voices/{voice}/trials/{trial['id']}/review",
            headers={"Authorization": "Bearer review"}, json={"naturalness": 4.5,
                "identity_approved": True, "pronunciation_approved": True}).status_code == 200
    approved = client.post(f"/v1/voices/{voice}/approve", headers={"Authorization": "Bearer review"})
    assert approved.status_code == 200, approved.text
    return voice

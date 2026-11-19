import pytest
from conftest import activate, enroll


@pytest.mark.parametrize("language", ["hi-IN", "te-IN", "ta-IN", "kn-IN", "ml-IN"])
def test_language_contract_uses_same_reference(client, language):
    voice = activate(client, enroll(client, language), language)
    payload = {"voice_id": voice, "text": "Unseen response", "language_code": language}
    result = client.post("/v1/tts/synthesize", json=payload)
    assert result.status_code == 200, result.text
    assert result.json()["reference_language"] == language
    assert result.json()["model_version"] == "TEST_FIXTURE_NOT_SPEECH"
    media = result.json()["audio_url"]
    assert client.get(media).content.startswith(b"RIFF")
    assert client.get(media, headers={"Authorization": "Bearer other"}).status_code == 404
    client.post(f"/v1/voices/{voice}/revoke")
    assert client.get(media).status_code == 404
    assert client.post("/v1/tts/synthesize", json=payload).status_code == 409


def test_activation_cannot_skip_review(client):
    voice = enroll(client)
    assert client.post(f"/v1/voices/{voice}/approve",
                       headers={"Authorization": "Bearer review"}).status_code == 409
    assert client.post("/v1/tts/synthesize", json={"voice_id": voice, "text": "hello",
                                                   "language_code": "te-IN"}).status_code == 409
    assert client.post(f"/v1/voices/{voice}/trials", json={"voice_id": voice, "text": "hello",
        "language_code": "hi-IN"}).status_code == 409


def test_real_adapter_reports_missing_model(client):
    from services.providers import WorkerTTS
    voice = enroll(client)
    client.app.state.providers.tts = WorkerTTS(client.app.state.settings)
    response = client.post(f"/v1/voices/{voice}/trials", json={"voice_id": voice, "text": "new sentence",
                                                            "language_code": "te-IN"})
    assert response.status_code == 503
    assert "unavailable" in response.json()["detail"]


def test_draft_export_and_trials_require_real_verified_consent(client):
    voice = client.post("/v1/voices", json={"name": "Draft", "speaker_id": "pending"}).json()["id"]
    assert client.get(f"/v1/voices/{voice}/trials").json() == []
    for response in [client.get(f"/v1/voices/{voice}/export"),
                     client.post(f"/v1/voices/{voice}/trials", json={"voice_id": voice,
                         "language_code": "te-IN", "text": "A new sentence"})]:
        assert response.status_code == 403
        assert response.json()["detail"] == "Verified, current speaker consent is required"

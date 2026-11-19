import io
import zipfile

from conftest import audio_fixture


def draft(client):
    response = client.post("/v1/voices", json={"name": "Internal voice", "speaker_id": "team-speaker"})
    assert response.status_code == 201
    return response.json()["id"]


def upload(client, voice):
    return client.post(f"/v1/voices/{voice}/recordings", data={"language_code": "te-IN", "style": "neutral",
        "transcript": "Exact reference words", "transcript_verified": True},
        files={"file": ("reference.wav", audio_fixture(), "audio/wav")})


def test_internal_recording_becomes_usable_without_review_or_trial_quota(client):
    client.app.state.settings.workflow_mode = "internal"
    voice = draft(client)
    assert client.post(f"/v1/voices/{voice}/permission", json={"speaker_authorized": True}).status_code == 200
    assert upload(client, voice).status_code == 201
    analyzed = client.post(f"/v1/voices/{voice}/analyze")
    assert analyzed.status_code == 200
    assert analyzed.json()["status"] == "active"
    assert client.get(f"/v1/voices/{voice}/trials").json() == []
    assert client.post("/v1/tts/synthesize", json={"voice_id": voice, "text": "New spoken words",
                                                 "language_code": "te-IN"}).status_code == 200
    # Updating an internal voice does not require a separate deactivation step.
    assert upload(client, voice).status_code == 201
    assert client.post(f"/v1/voices/{voice}/analyze").json()["status"] == "active"


def test_internal_permission_requires_an_explicit_confirmation_and_tenant_access(client):
    client.app.state.settings.workflow_mode = "internal"
    voice = draft(client)
    assert client.post(f"/v1/voices/{voice}/permission", json={"speaker_authorized": False}).status_code == 422
    assert upload(client, voice).status_code == 403
    assert client.post(f"/v1/voices/{voice}/permission", json={"speaker_authorized": True},
                       headers={"Authorization": "Bearer other"}).status_code == 404
    confirmed = client.post(f"/v1/voices/{voice}/permission", json={"speaker_authorized": True})
    assert confirmed.json()["consent"]["version"] == "internal-v1"
    assert confirmed.json()["consent"]["verified_by"] == "alice"
    assert client.post(f"/v1/voices/{voice}/revoke").status_code == 200
    assert client.post(f"/v1/voices/{voice}/permission", json={"speaker_authorized": True}).status_code == 409


def test_internal_draft_export_does_not_invent_permission(client):
    client.app.state.settings.workflow_mode = "internal"
    voice = draft(client)
    response = client.get(f"/v1/voices/{voice}/export")
    assert response.status_code == 200
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    assert archive.namelist() == ["profile.json"]
    assert client.get(f"/v1/voices/{voice}").json()["consent"]["status"] == "missing"
    assert client.get(f"/v1/voices/{voice}/export", headers={"Authorization": "Bearer other"}).status_code == 404


def test_internal_confirmation_can_replace_pending_review_for_this_workflow(client):
    client.app.state.settings.workflow_mode = "internal"
    voice = draft(client)
    client.post(f"/v1/voices/{voice}/consent", json={"version": "consent-v1",
        "scope": "Permission for internal assistant voice use.", "speaker_attested": True,
        "evidence": "Original speaker authorization recorded by the team."})
    assert client.post(f"/v1/voices/{voice}/permission", json={"speaker_authorized": True}).status_code == 200
    evidence = client.get(f"/v1/voices/{voice}/consent").json()
    assert evidence["evidence"] == "Original speaker authorization recorded by the team."


def test_reviewed_workflow_keeps_its_existing_review_requirements(client):
    voice = draft(client)
    assert client.post(f"/v1/voices/{voice}/permission", json={"speaker_authorized": True}).status_code == 409
    assert client.get(f"/v1/voices/{voice}/export").status_code == 403

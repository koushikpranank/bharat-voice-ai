import io
import zipfile

from conftest import audio_fixture, enroll


def test_scope_and_consent(client):
    voice = client.post("/v1/voices", json={"name": "Voice", "speaker_id": "speaker"}).json()["id"]
    assert client.get(f"/v1/voices/{voice}", headers={"Authorization": "Bearer other"}).status_code == 404
    assert client.post(f"/v1/voices/{voice}/consent/verify", json={
        "verification_note": "A verification note with enough detail."}).status_code == 403
    assert client.post(f"/v1/voices/{voice}/recordings", data={"language_code": "te-IN", "style": "neutral",
        "transcript": "hello", "transcript_verified": True},
        files={"file": ("a.wav", audio_fixture(), "audio/wav")}).status_code == 403


def test_qc_export_encryption_and_revoke(client):
    voice = enroll(client)
    result = client.get(f"/v1/voices/{voice}").json()
    record = result["recordings"][0]
    assert record["features"]["alignment"]["status"] == "unavailable"
    assert record["features"]["vad"]["engine"] == "rms_fallback"
    assert "master_key" not in record
    files = list(client.app.state.settings.media_root.rglob("*.master"))
    assert files and not files[0].read_bytes().startswith(b"RIFF")
    exported = client.get(f"/v1/voices/{voice}/export")
    assert exported.status_code == 200
    assert "consent.json" in zipfile.ZipFile(io.BytesIO(exported.content)).namelist()
    assert client.post(f"/v1/voices/{voice}/revoke").json()["assets_purged"]
    assert client.get(f"/v1/voices/{voice}/recordings/{record['id']}/audio").status_code == 403
    assert not list(client.app.state.settings.media_root.rglob("*.master"))


def test_reject_corrupt_and_unconfirmed_audio(client):
    voice = enroll(client)
    url = f"/v1/voices/{voice}/recordings"
    data = {"language_code": "hi-IN", "transcript": "hello", "transcript_verified": "false"}
    assert client.post(url, data=data, files={"file": ("a.wav", b"bad")}).status_code == 422
    data["transcript_verified"] = "true"
    assert client.post(url, data=data, files={"file": ("a.wav", b"bad")}).status_code == 422


def test_delete_removes_profile_and_evidence(client):
    voice = enroll(client)
    assert client.delete(f"/v1/voices/{voice}").status_code == 200
    assert client.get(f"/v1/voices/{voice}").status_code == 404
    assert client.get("/v1/voices").json() == []


def test_reviewer_can_inspect_scoped_evidence(client):
    voice = enroll(client)
    result = client.get(f"/v1/voices/{voice}/consent", headers={"Authorization": "Bearer review"})
    assert result.status_code == 200
    assert "explicit recorded permission" in result.json()["evidence"]
    assert client.get(f"/v1/voices/{voice}/consent", headers={"Authorization": "Bearer other"}).status_code == 404

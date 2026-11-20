import json

import pytest
from conftest import audio_fixture, enroll

from services.providers import Speech


def test_lab_is_workspace_scoped_and_never_promotes_unvalidated_checkpoint(client,tmp_path):
    client.app.state.settings.research_tenant_id = "a"
    client.app.state.settings.research_root = tmp_path/"research"
    folder = tmp_path/"research/runs/test"
    folder.mkdir(parents=True)
    (folder/"run.json").write_text(json.dumps({"name":"Test run","steps_completed":3,"deployment_ready":True}))
    result = client.get("/v1/research/status")
    assert result.status_code == 200
    value = result.json()
    assert value["scratch_deployment_ready"] is False
    assert len(value["cross_language_pairs"]) == 20
    assert all(row["status"] == "unvalidated" for row in value["cross_language_pairs"])
    assert client.get("/v1/research/status",headers={"Authorization":"Bearer other"}).status_code == 403
    assert client.get("/v1/research/status",headers={"Authorization":"Bearer review"}).status_code == 403


def test_cross_language_is_not_enabled_by_a_request_alone(client):
    response = client.post("/v1/tts/synthesize",json={"voice_id":"unknown","text":"ನಮಸ್ಕಾರ",
                           "language_code":"kn-IN","reference_language":"te-IN","experimental_cross_language":True})
    assert response.status_code == 409


def test_built_artifact_and_preview_remain_scoped_unvalidated_and_read_only(client,tmp_path):
    client.app.state.settings.research_tenant_id = "a"
    client.app.state.settings.research_root = tmp_path/"research"
    client.app.state.settings.research_artifact_path = str(tmp_path/"artifact")
    artifact = tmp_path/"artifact"
    artifact.mkdir()
    (artifact/"manifest.json").write_text(json.dumps({"name":"TEST_ONLY","deployment_ready":True,"parameters":5}))
    directory = tmp_path/"research/evaluation"
    directory.mkdir(parents=True)
    (directory/"preview.wav").write_bytes(audio_fixture(.5))
    (directory/"preview.json").write_text(json.dumps({"target_text":"Test","target_language":"kn-IN",
                                                   "reference_language":"te-IN","quality_status":"passed"}))
    value = client.get("/v1/research/status").json()
    assert value["artifact"]["deployment_ready"] is False
    assert value["preview"]["quality_status"] == "unvalidated_research"
    response = client.get("/v1/research/preview")
    assert response.status_code == 200
    assert response.content.startswith(b"RIFF")
    assert response.headers["x-quality-status"] == "unvalidated_research"
    assert client.get("/v1/research/preview",headers={"Authorization":"Bearer other"}).status_code == 403
    assert client.get("/v1/research/preview",headers={"Authorization":"Bearer review"}).status_code == 403


LANGUAGES = ["te-IN","kn-IN","ml-IN","hi-IN","ta-IN"]
PAIRS = [(a,b) for a in LANGUAGES for b in LANGUAGES if a != b]


@pytest.mark.parametrize(("source","target"),PAIRS)
def test_explicit_cross_language_routes_reference_and_target_separately(client,source,target):
    # Contract fixture only, never evidence of real cross-language speaker quality.
    client.app.state.settings.workflow_mode = "internal"
    client.app.state.settings.enable_experimental_cross_language = True
    client.app.state.settings.tts_worker_backend = "maya2_native"
    voice = enroll(client,source)
    assert client.post(f"/v1/voices/{voice}/approve").status_code == 200
    calls = []
    class ReferenceFixture:
        async def synthesize(self,text,language,reference,transcript,*,reference_language=None):
            calls.append((language,reference_language))
            return Speech(audio_fixture(.5),24000,"TEST_CROSS_LANGUAGE_CONTRACT_NOT_SPEECH")
    client.app.state.providers.tts = ReferenceFixture()
    response = client.post("/v1/tts/synthesize",json={"voice_id":voice,"text":"Held-out target text",
                           "language_code":target,"reference_language":source,"experimental_cross_language":True})
    assert response.status_code == 200,response.text
    assert calls == [(target,source)]
    assert response.json()["reference_language"] == source
    assert response.json()["language_code"] == target
    assert response.json()["experimental_cross_language"] is True
    assert response.json()["identity_quality_validated"] is False

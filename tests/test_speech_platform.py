import base64
import hashlib
import io
import json
import time
from types import SimpleNamespace

import httpx
import numpy as np
import pytest
import soundfile as sf
from conftest import audio_fixture
from sqlalchemy import select

from apps.api.db import SpeechRecord
from services.speech_platform.learning import analyze_call, engagement_proposal
from services.speech_platform.schema import VoiceProfile
from services.speech_platform.store import put, record, sample_id
from services.speech_platform.worker import claim, process_next
from services.speech_types import Speech
from services.standard_voice.saved_presets import NeutralParameters, save_preset, set_default_preset


@pytest.fixture
def platform(client, tmp_path):
    settings = client.app.state.settings
    model = tmp_path / "model"
    speaker = model / "custom/promotion-reference.safetensors"
    speaker.parent.mkdir(parents=True)
    speaker.write_bytes(b"same-female-test-speaker")
    settings.bilingual_voice_model_path = str(model)
    settings.standard_male_voice_model_path = str(model / "venkatesh.onnx")
    settings.standard_female_voice_model_path = str(model / "padmavathi.onnx")
    for name in ("venkatesh", "padmavathi"):
        (model / (name + ".onnx")).write_bytes(b"model-test-fixture")

    class Provider:
        options = [{"id": name, "label": name.title(), "configured": True,
                    "default_pace": 1, "default_tone": "original"} for name in (
                    "venkatesh", "padmavathi", "srinivas", "bhavana", "promotion_reference")]

        def __init__(self):
            self.calls = []

        async def synthesize(self, text, language, **options):
            self.calls.append((text, language, options))
            return Speech(audio_fixture(.5), 24000, "fixture-not-real-speech")

    provider = Provider()
    client.app.state.providers.standard_tts = provider
    saved = save_preset(settings, client.app.state.storage, "a", "approved-female", "Approved Female",
                         audio_fixture(.5), speaker.read_bytes(), NeutralParameters(seed=2026))
    set_default_preset(settings, "a", saved.id)
    return client, provider


def custom(client, **changes):
    response = client.post("/v1/profiles", json={"source_profile_id": "approved-female", "name": "Campaign", **changes})
    assert response.status_code == 201, response.text
    return response.json()


def local_transport(client):
    def handle(request):
        response = client.request(request.method, str(request.url), content=request.content, headers=dict(request.headers))
        return httpx.Response(response.status_code, content=response.content, headers=response.headers)
    return httpx.MockTransport(handle)


def run_jobs(client, limit=10):
    for _ in range(limit):
        if not process_next(client.app.state.db, client.app.state.storage, client.app.state.settings,
                            "http://testserver", local_transport(client)):
            break


def test_strict_profile_catalog_and_approved_sample_are_lossless(platform):
    client, provider = platform
    profiles = client.get("/v1/profiles").json()
    assert len(profiles) == 6
    approved = profiles[0]
    assert approved["id"] == "approved-female" and approved["is_default"]
    assert approved["seed"] == 2026 and approved["emotions"] == "off"
    for profile in profiles:
        assert {"id", "name", "display_name", "is_custom", "locale", "engine", "model_version", "use_case",
                "sample_audio_url", "pronunciation_rules", "vocabulary_overrides", "prosody", "pacing", "style", "audio"} <= profile.keys()
    assert client.get(approved["sample_audio_url"]).content == audio_fixture(.5)
    assert provider.calls == []
    assert client.get(approved["sample_audio_url"], headers={"Authorization": "Bearer other"}).status_code == 404


def test_partner_key_only_delivers_its_own_versioned_voices(platform):
    client, provider = platform
    settings = client.app.state.settings
    settings.api_keys["partner"] = {"tenant_id": "a", "actor_id": "partner-backend", "role": "tts"}
    settings.validate_runtime()
    headers = {"Authorization": "Bearer partner"}
    created = custom(client, prosody={"volume": 1})
    path = f"/v1/profiles/{created['id']}"
    assert client.put(path, json={"expected_version": 1, "prosody": {"volume": -1}}).status_code == 200
    assert client.get("/v1/profiles", headers=headers).status_code == 200
    assert client.get(path + "?version=1", headers=headers).json()["prosody"]["volume"] == 1
    assert client.get(path, headers={"Authorization": "Bearer other"}).status_code == 404
    assert client.get("/v1/profiles/approved-female/sample", headers=headers).content == audio_fixture(.5)
    assert client.get("/v1/learning/suggestions", headers=headers).status_code == 403
    assert client.get("/metrics", headers=headers).status_code == 403
    assert client.put(path, headers=headers, json={"expected_version": 2, "prosody": {"volume": 3}}).status_code == 403
    url = "/v1/tts/standard"
    assert client.post(url, headers=headers, json={"text": "Hello"}).status_code == 403
    payload = {"profile_id": created["id"], "profile_version": 1, "text": "నమస్కారం, Hello."}
    result = client.post(url, headers=headers, json=payload)
    assert result.status_code == 200 and result.headers["x-profile-version"] == "1"
    assert client.post(url, headers=headers, json={**payload, "profile_version": 99}).status_code == 404
    assert len(provider.calls) == 1


def test_custom_crud_partial_controls_versions_defaults_and_tenant_isolation(platform):
    client, _ = platform
    created = custom(client, prosody={"pace": 1.1}, style={"warmth": 1},
                     pronunciation_rules=[{"word": "నమస్కారం", "say_as": "na-mas-KAA-ram"}])
    assert created["is_custom"] and created["seed"] == 2026
    assert created["pronunciation_rules"][0]["say_as"] == "నమస్కారం"
    assert client.get(f"/v1/profiles/{created['id']}", headers={"Authorization": "Bearer other"}).status_code == 404
    changed = client.put(f"/v1/profiles/{created['id']}", json={"expected_version": 1, "style": {"brightness": 2}})
    assert changed.status_code == 200, changed.text
    assert changed.json()["version"] == 2 and changed.json()["style"]["warmth"] == 1
    assert client.put(f"/v1/profiles/{created['id']}", json={"expected_version": 1}).status_code == 409
    assert len(client.get(f"/v1/profiles/{created['id']}/versions").json()) == 2
    duplicate = custom(client, source_profile_id=created["id"], name="Duplicate")
    assert duplicate["style"]["brightness"] == 2 and duplicate["id"] != created["id"]
    assert client.put(f"/v1/profiles/{created['id']}/default").json()["is_default"]
    assert client.delete(f"/v1/profiles/{created['id']}").status_code == 409
    assert client.put("/v1/profiles/approved-female/default").status_code == 200
    assert client.delete(f"/v1/profiles/{created['id']}").status_code == 204
    assert client.get(f"/v1/profiles/{created['id']}").status_code == 404
    assert client.delete("/v1/profiles/approved-female").status_code == 409
    assert client.post("/v1/profiles", json={"source_profile_id": "approved-female", "name": "No",
                       "prosody": {"pitch": 9}}).status_code == 422
    assert client.post("/v1/profiles", json={"source_profile_id": "approved-female", "name": "No",
                       "untrusted_flag": True}).status_code == 422


def test_profile_cache_handles_overrides_versions_pcm_and_busy_admission(platform):
    client, provider = platform
    profile = custom(client)
    payload = {"profile_id": profile["id"], "text": "నమస్కారం hello", "overrides": {
        "audio": {"sample_rate": 8000, "output_format": "pcm_s16le"}}}
    first = client.post("/v1/tts/standard", json=payload)
    assert first.status_code == 200, first.text
    assert first.headers["content-type"] == "audio/pcm" and first.headers["x-cache"] == "MISS"
    assert len(first.content) == 8000
    assert np.frombuffer(first.content, dtype="<i2").size == 4000
    assert provider.calls[0][2]["seed"] == 2026 and provider.calls[0][2]["delivery"] == "natural"
    runtime = client.app.state.profile_runtime
    runtime.max_active = 0
    hit = client.post("/v1/tts/standard", json=payload)
    assert hit.content == first.content and hit.headers["x-cache"] == "HIT"
    busy = client.post("/v1/tts/standard", json={**payload, "text": "A new sentence"})
    assert busy.status_code == 429 and busy.headers["retry-after"] == "1"
    assert len(provider.calls) == 1
    runtime.max_active = 2
    client.put(f"/v1/profiles/{profile['id']}", json={"expected_version": 1, "style": {"warmth": 1}})
    assert client.post("/v1/tts/standard", json=payload).headers["x-cache"] == "MISS"
    assert client.post("/v1/tts/standard", json={**payload, "mood": "angry"}).status_code == 422
    assert client.post("/v1/tts/standard", json={**payload, "voice": "srinivas"}).status_code == 422


def test_sample_is_built_offline_cached_and_versioned(platform):
    client, provider = platform
    created = custom(client)
    assert client.get(created["sample_audio_url"]).status_code == 404
    run_jobs(client)
    refreshed = client.get(f"/v1/profiles/{created['id']}").json()
    assert refreshed["sample_ready"]
    before = len(provider.calls)
    response = client.get(refreshed["sample_audio_url"])
    assert response.status_code == 200
    assert sf.info(io.BytesIO(response.content)).samplerate == 24000
    assert client.get(refreshed["sample_audio_url"]).content == response.content
    assert len(provider.calls) == before
    changed = client.put(f"/v1/profiles/{created['id']}", json={"expected_version": 1, "prosody": {"volume": -1}}).json()
    assert not changed["sample_ready"] and changed["sample_audio_url"] != refreshed["sample_audio_url"]
    assert client.get(refreshed["sample_audio_url"]).status_code == 200


def test_stock_samples_use_the_same_canonical_defaults_in_catalog_and_worker(platform):
    client, _ = platform
    for identity in ("venkatesh", "padmavathi", "srinivas", "bhavana", "promotion_reference"):
        assert client.post(f"/v1/profiles/{identity}/sample").status_code == 202
    run_jobs(client)
    for identity in ("venkatesh", "padmavathi", "srinivas", "bhavana", "promotion_reference"):
        profile = client.get(f"/v1/profiles/{identity}").json()
        assert profile["sample_ready"], identity
        sample = client.get(profile["sample_audio_url"])
        assert sample.status_code == 200
        expected_rate = 8000 if identity in {"bhavana", "promotion_reference"} else 24000
        assert sf.info(io.BytesIO(sample.content)).samplerate == expected_rate


@pytest.mark.parametrize("identity", ["bhavana", "promotion_reference"])
def test_sweet_call_voice_preserves_speaker_and_original_version(platform, identity):
    client, _ = platform
    current = client.get(f"/v1/profiles/{identity}").json()
    original = client.get(f"/v1/profiles/{identity}?version=1").json()
    version = 3 if identity == "bhavana" else 2
    assert current["version"] == version and original["version"] == 1
    assert current["audio"]["sample_rate"] == 8000 and original["audio"]["sample_rate"] == 24000
    assert current["style"]["tone"] == "sweet_call" and original["style"]["tone"] == "original"
    for key in ("speaker_sha256", "source_voice", "seed", "model_version", "pacing"):
        assert current[key] == original[key]
    assert current["emotions"] == "off" and current["prosody"]["pitch"] == 0
    assert current["prosody"]["pace"] == (1.05 if identity == "bhavana" else 1)
    earlier = client.get(f"/v1/profiles/{identity}?version=2").json()
    assert earlier["prosody"]["pace"] == 1 and earlier["style"] == current["style"]
    assert client.get(f"/v1/profiles/{identity}?version={version + 1}").status_code == 404
    result = client.post("/v1/tts/standard", json={"profile_id": identity, "text": "నమస్కారం! Hello."})
    assert result.headers["x-profile-version"] == str(version)
    assert sf.info(io.BytesIO(result.content)).samplerate == 8000
    studio = client.post("/v1/tts/standard", json={"profile_id": identity, "text": "నమస్కారం! Hello.",
                         "overrides": {"audio": {"sample_rate": 24000}}})
    assert sf.info(io.BytesIO(studio.content)).samplerate == 24000


def test_call_brightness_survives_resampling_without_aliasing_or_clipping(platform):
    from services.audio import wav_bytes
    from services.speech_platform.synthesis import output_audio

    client, _ = platform
    voice = VoiceProfile.model_validate(client.get("/v1/profiles/bhavana").json())
    voice.prosody.pace = 1
    voice.audio.output_format = "pcm_s16le"
    t = np.arange(24000) / 24000
    raw = wav_bytes(sum(.12 * np.sin(2 * np.pi * hz * t) for hz in (460, 2950, 5200)), 24000)

    def magnitude(brightness):
        voice.style.brightness = brightness
        data, duration = output_audio(raw, voice)
        assert len(data) == 16000 and duration == 1
        samples = np.frombuffer(data, dtype="<i2")
        assert samples[0] == samples[-1] == 0
        return np.abs(np.fft.rfft(samples[800:-800].astype(float), n=8000))

    bright, flat = magnitude(3.5), magnitude(0)
    assert bright[2950] > 1.4 * flat[2950]
    assert bright[2800] < .001 * bright[2950]
    assert abs(bright[460] / flat[460] - 1) < .02
    voice.prosody.volume = 6
    loud, _ = output_audio(wav_bytes(.99 * np.sin(2 * np.pi * 460 * t), 24000), voice)
    assert np.abs(np.frombuffer(loud, dtype="<i2").astype(float)).max() < .93 * 32768


def test_dashboard_call_demo_is_private_pinned_and_cannot_be_replaced_by_sample_jobs(platform):
    client, _ = platform
    profile = VoiceProfile.model_validate(client.get("/v1/profiles/bhavana").json())
    raw = audio_fixture(2)
    key = "a/call-demos/take.wav"
    client.app.state.storage.put(key, raw)
    with client.app.state.db() as db:
        put(db, "a", "call_demo", sample_id(profile), {"seconds": 2, "key": key,
            "sha256": hashlib.sha256(raw).hexdigest()})
        db.commit()
    client.put("/v1/profiles/bhavana/default").raise_for_status()
    client.post("/v1/profiles/bhavana/sample").raise_for_status()
    run_jobs(client)
    saved = client.get("/v1/profiles").json()[0]
    assert saved["is_default"] and saved["call_demo_seconds"] == 2
    assert client.get(saved["sample_audio_url"]).content == raw
    assert client.get("/v1/profiles/bhavana?version=2").json()["call_demo_seconds"] is None
    assert client.get(saved["sample_audio_url"], headers={"Authorization": "Bearer other"}).status_code == 404
    client.app.state.storage.put(key, audio_fixture(1))
    assert client.get(saved["sample_audio_url"]).status_code == 409


def test_faster_call_preview_uses_single_tempo_change_and_separate_codec_cache(platform, monkeypatch):
    from services.speech_platform import synthesis

    client, provider = platform
    payload = {"profile_id": "bhavana", "text": "Hello!", "phone_preview": True}
    preview = client.post("/v1/tts/standard", json=payload)
    assert preview.status_code == 200 and provider.calls[-1][2]["pace"] == 1
    raw = client.post("/v1/tts/standard", json={**payload, "phone_preview": False})
    assert raw.headers["x-cache"] == "MISS" and raw.content != preview.content
    assert client.post("/v1/tts/standard", json=payload).headers["x-cache"] == "HIT"
    assert client.post("/v1/tts/standard", json={**payload, "overrides": {"audio": {"sample_rate": 24000}}}).status_code == 422

    async def events(settings, body):
        yield {"type": "audio", "audio_base64": base64.b64encode(audio_fixture(3)).decode()}
        yield {"type": "done"}

    async def stop(*args):
        return None

    monkeypatch.setattr(synthesis, "stream_events", events)
    monkeypatch.setattr(synthesis, "interrupt", stop)
    streamed = client.post("/v1/tts/standard", json={**payload, "text": "New call.", "stream": True})
    packet = json.loads(streamed.text.splitlines()[0])
    samples, rate = sf.read(io.BytesIO(base64.b64decode(packet["audio_base64"])))
    assert rate == 8000 and 2.82 < len(samples) / rate < 2.90
    assert abs(np.fft.rfftfreq(rate, 1 / rate)[np.argmax(abs(np.fft.rfft(samples[:rate])))] - 180) < 2


def test_ingestion_analysis_proposal_approval_rollback_and_artifact_privacy(platform):
    client, _ = platform
    profile = custom(client)
    run_jobs(client)
    original = client.get(f"/v1/profiles/{profile['id']}").json()
    payload = {"call_id": "call-1", "profile_id": profile["id"], "profile_version": 1,
               "call_duration": 20, "outcome": "callback", "hangup_timestamp": 19,
               "live_transcript": "Please call Acmee tomorrow", "whisper_transcript": "Please call Acme tomorrow",
               "audio_base64": base64.b64encode(audio_fixture(.5)).decode(),
               "segments": [{"speaker": "caller", "start": 0, "end": 3, "text": "Hello"},
                            {"speaker": "agent", "start": 4, "end": 8, "text": "um hello"},
                            {"speaker": "caller", "start": 7, "end": 10, "text": "Wait"}]}
    ingested = client.post("/v1/learning/ingest", json=payload)
    assert ingested.status_code == 202, ingested.text
    assert client.post("/v1/learning/ingest", json=payload).json()["idempotent"]
    assert client.post("/v1/learning/ingest", json={**payload, "outcome": "opt_out"}).status_code == 409
    assert client.get(f"/v1/learning/calls/{ingested.json()['id']}", headers={"Authorization": "Bearer other"}).status_code == 404
    with client.app.state.db() as db:
        stored = record(db, "a", "call", ingested.json()["id"])
        encrypted = client.app.state.storage.root / stored.data["payload_key"]
        assert b"Acmee" not in encrypted.read_bytes()
    run_jobs(client)
    status = client.get(f"/v1/learning/calls/{ingested.json()['id']}").json()
    assert status["status"] == "completed"
    assert status["metrics"]["average_response_gap_seconds"] == 1
    assert status["metrics"]["interruption_count"] == 1
    assert status["metrics"]["agent_filler_count"] == 1
    assert status["metrics"]["outcome"] == "callback"
    proposal = client.get("/v1/learning/suggestions").json()[0]
    assert not proposal["automatic_application"] and proposal["patch"]["vocabulary_overrides"] == {"Acmee": "Acme"}
    assert client.get(f"/v1/profiles/{profile['id']}").json()["version"] == original["version"]
    assert client.get("/v1/learning/suggestions", headers={"Authorization": "Bearer other"}).json() == []
    denied = client.post("/v1/learning/apply", json={"suggestion_id": proposal["id"], "expected_version": 1},
                         headers={"Authorization": "Bearer other"})
    assert denied.status_code == 404
    approved = client.post("/v1/learning/apply", json={"suggestion_id": proposal["id"], "expected_version": 1})
    assert approved.status_code == 200, approved.text
    assert approved.json()["profile"]["version"] == 2 and not approved.json()["default_changed"]
    assert client.post("/v1/learning/apply", json={"suggestion_id": proposal["id"], "expected_version": 1}).status_code == 409
    reverted = client.post("/v1/learning/apply", json={"suggestion_id": proposal["id"], "action": "rollback", "expected_version": 2})
    assert reverted.status_code == 200, reverted.text
    assert reverted.json()["profile"]["version"] == 3
    assert reverted.json()["profile"]["vocabulary_overrides"] == original["vocabulary_overrides"]
    assert len(client.get(f"/v1/profiles/{profile['id']}/versions").json()) == 3
    with client.app.state.db() as db:
        stored = record(db, "a", "call", ingested.json()["id"])
        artifacts = json.loads(client.app.state.storage.get(stored.data["payload_key"]))
        assert artifacts["live_transcript"] == payload["live_transcript"]
        assert artifacts["whisper_transcript"] == payload["whisper_transcript"]


def test_durable_job_claim_is_exclusive_and_recovers_an_expired_lease(platform):
    client, _ = platform
    custom(client)
    first = claim(client.app.state.db)
    assert first and claim(client.app.state.db) is None
    with client.app.state.db() as db:
        row = record(db, "a", "job", first["id"])
        row.lease_until = time.time() - 1
        db.commit()
    recovered = claim(client.app.state.db)
    assert recovered["id"] == first["id"] and recovered["token"] != first["token"]


def test_streaming_uses_profile_seed_native_words_and_pcm_chunks(platform, monkeypatch):
    client, _ = platform
    from services.speech_platform import synthesis
    payloads = []

    async def events(settings, payload):
        payloads.append(payload)
        yield {"type": "audio", "sequence": 0, "audio_base64": base64.b64encode(audio_fixture(.5)).decode()}
        yield {"type": "done"}

    async def stop(*args):
        return None

    monkeypatch.setattr(synthesis, "stream_events", events)
    monkeypatch.setattr(synthesis, "interrupt", stop)
    response = client.post("/v1/tts/standard", json={"profile_id": "approved-female", "text": "తెలుగు English.",
        "stream": True, "overrides": {"audio": {"sample_rate": 8000, "output_format": "pcm_s16le"}}})
    assert response.status_code == 200
    rows = [json.loads(line) for line in response.text.splitlines()]
    assert rows[-1]["type"] == "done"
    assert rows[0]["sample_rate"] == 8000 and len(base64.b64decode(rows[0]["audio_base64"])) == 8000
    assert payloads[0]["seed"] == 2026 and payloads[0]["text"] == "తెలుగు English."
    assert client.app.state.profile_runtime.active == 0


def test_engagement_proposals_require_comparable_cohorts_and_preserve_opt_out_outcomes():
    controls = {"prosody": {"pace": 1}, "pacing": {"sentence_gap_ms": 200, "breath_fillers": 0}}
    def call(pace, duration, positive, outcome):
        return {"pace": pace, "sentence_gap_ms": 200, "breath_fillers": 0, "duration_seconds": duration,
                "positive_outcome": positive, "outcome": outcome}
    data = [call(1, 20, False, "answered")] * 5 + [call(1.1, 35, True, "callback")] * 5
    assert engagement_proposal(data[:6], controls) is None
    proposal = engagement_proposal(data, controls)
    assert proposal["patch"]["prosody"]["pace"] == 1.1
    assert engagement_proposal(data[:5] + [call(1.1, 35, True, "opt_out")] * 5, controls) is None
    metrics, _ = analyze_call({"live_transcript": "hello", "whisper_transcript": "hello", "segments": [],
                               "call_duration": 20, "outcome": "opt_out"}, controls)
    assert metrics["interruption_rate"] is None and not metrics["positive_outcome"]


def test_numeric_disagreements_cannot_silently_rewrite_facts(platform):
    client, _ = platform
    profile = custom(client)
    run_jobs(client)
    call = {"call_id": "numeric", "profile_id": profile["id"], "profile_version": 1,
            "live_transcript": "Amount 299", "whisper_transcript": "Amount 999",
            "call_duration": 10, "outcome": "opt_out"}
    assert client.post("/v1/learning/ingest", json=call).status_code == 202
    run_jobs(client)
    suggestion = client.get("/v1/learning/suggestions").json()[0]
    assert suggestion["kind"] == "verification" and suggestion["patch"] == {}
    assert client.post("/v1/learning/apply", json={"suggestion_id": suggestion["id"], "expected_version": 1}).status_code == 422
    assert client.get(f"/v1/profiles/{profile['id']}").json()["version"] == 1


def test_stock_learning_forks_a_reviewed_custom_profile_without_changing_default(platform):
    client, _ = platform
    payload = {"call_id": "stock-learning", "profile_id": "approved-female", "profile_version": 1,
               "live_transcript": "Call Acmee", "whisper_transcript": "Call Acme", "call_duration": 12,
               "outcome": "answered"}
    client.post("/v1/learning/ingest", json=payload)
    run_jobs(client)
    suggestion = client.get("/v1/learning/suggestions").json()[0]
    response = client.post("/v1/learning/apply", json={"suggestion_id": suggestion["id"], "expected_version": 1})
    assert response.status_code == 200, response.text
    profile = response.json()["profile"]
    assert profile["is_custom"] and profile["version"] == 2 and profile["id"] != "approved-female"
    assert client.get("/v1/profiles/approved-female").json()["is_default"]
    assert client.get("/v1/profiles/approved-female").json()["vocabulary_overrides"] == {}


def test_sample_worker_retries_busy_dependencies_and_recognizes_audio_offline(platform):
    client, _ = platform
    profile = custom(client)
    busy = httpx.MockTransport(lambda request: httpx.Response(429))
    process_next(client.app.state.db, client.app.state.storage, client.app.state.settings, "http://testserver", busy)
    with client.app.state.db() as db:
        job = db.scalars(select(SpeechRecord).where(SpeechRecord.kind == "job")).first()
        assert job.state == "queued" and job.available_at > time.time()
        job.available_at = 0
        db.commit()
    run_jobs(client)
    payload = {"call_id": "audio-asr", "profile_id": profile["id"], "profile_version": 1,
               "live_transcript": "Call Acmee", "audio_base64": base64.b64encode(audio_fixture(.5)).decode(),
               "call_duration": 10, "outcome": "answered"}
    ingested = client.post("/v1/learning/ingest", json=payload).json()
    base = local_transport(client)
    def handle(request):
        if request.url.path == "/v1/stt/transcribe":
            return httpx.Response(200, json={"status": "transcribed", "text": "Call Acme"})
        return base.handle_request(request)
    assert process_next(client.app.state.db, client.app.state.storage, client.app.state.settings,
                        "http://testserver", httpx.MockTransport(handle))
    assert client.get(f"/v1/learning/calls/{ingested['id']}").json()["status"] == "completed"
    assert client.get("/v1/learning/suggestions").json()[0]["evidence"]["whisper"] == "Acme"


def test_synthesis_cache_is_bounded_and_streaming_cache_never_makes_an_oversized_packet(platform):
    from services.speech_platform.synthesis import SynthesisRuntime
    cache = SynthesisRuntime(max_bytes=100, ttl=1)
    for i in range(200):
        cache.put(str(i), b"x", {})
    assert cache.bytes <= 100 and len(cache.items) <= 100
    cache.put("old", b"xx", {})
    cache.items["old"] = (time.monotonic() - 2, b"xx", {})
    assert cache.get("old") is None
    client, _ = platform
    payload = {"profile_id": "approved-female", "text": "Hello తెలుగు."}
    assert client.post("/v1/tts/standard", json=payload).status_code == 200
    streamed = client.post("/v1/tts/standard", json={**payload, "stream": True})
    rows = [json.loads(line) for line in streamed.text.splitlines()]
    assert rows[0]["type"] == "start" and rows[-1]["type"] == "done"
    assert all(len(row.get("audio_base64", "")) < 100000 for row in rows)


def test_piper_worker_is_authenticated_warm_and_rejects_busy_requests(platform):
    from fastapi.testclient import TestClient

    from services.piper_worker.main import create_app
    client, _ = platform
    settings = client.app.state.settings.model_copy(update={"piper_service_key": "k" * 32})
    calls = []
    def synthesize(text, *args, **kwargs):
        calls.append(text)
        return Speech(audio_fixture(.1), 24000, "fixture")
    with TestClient(create_app(settings, factory=lambda: {"padmavathi": SimpleNamespace(_synthesize=synthesize)})) as worker:
        assert worker.get("/healthz").json()["ready"]
        request = {"text": "నమస్కారం", "voice": "padmavathi"}
        assert worker.post("/synthesize", json=request).status_code == 401
        worker.app.state.busy = True
        assert worker.post("/synthesize", json=request, headers={"Authorization": "Bearer " + "k" * 32}).status_code == 429
        worker.app.state.busy = False
        response = worker.post("/synthesize", json=request, headers={"Authorization": "Bearer " + "k" * 32})
        assert response.status_code == 200 and response.headers["x-sample-rate"] == "24000"
        assert calls == ["నమస్కారం"] and not worker.app.state.busy


def test_reference_warmup_cache_is_separate_for_each_saved_take(monkeypatch):
    from fastapi.testclient import TestClient

    from services.realtime_tts.engine import Audio
    from services.realtime_tts.main import create_app
    monkeypatch.setenv("TTS_CACHE_PATH", "/nonexistent/test-only-cache")
    monkeypatch.setenv("TTS_WARM_REFERENCE_SEED", "2026")
    calls = []
    class Engine:
        profile = {"profile": "test"}
        profiles = {"promotion_reference": profile}
        def render(self, text, delivery, cancel, previous=None, voice=None, seed=None):
            calls.append(seed)
            return Audio(audio_fixture(.02), .02)
    with TestClient(create_app(engine_factory=Engine, token="k" * 32)) as client:
        body = {"tenant_id": "a", "call_id": "warm", "turn_id": 1, "voice": "promotion_reference",
                "text": "నమస్కారం, మీకు ఎలా సహాయం చేయగలను?", "delivery": "natural", "seed": 2026}
        response = client.post("/stream", headers={"Authorization": "Bearer " + "k" * 32}, json=body)
        audio = next(item for item in map(json.loads, response.text.splitlines()) if item["type"] == "audio")
        assert audio["cached"] and calls == [2026]
        response = client.post("/stream", headers={"Authorization": "Bearer " + "k" * 32},
                               json={**body, "turn_id": 2, "seed": 731})
        audio = next(item for item in map(json.loads, response.text.splitlines()) if item["type"] == "audio")
        assert not audio["cached"] and calls == [2026, 731]


def test_sample_worker_requeues_when_profile_changes_during_generation(platform):
    client, _ = platform
    profile = custom(client)
    base = local_transport(client)
    changed = False

    def handle(request):
        nonlocal changed
        response = base.handle_request(request)
        if request.url.path == "/v1/tts/standard" and not changed:
            updated = client.put(f"/v1/profiles/{profile['id']}",
                                 json={"expected_version": 1, "style": {"brightness": 1}})
            assert updated.status_code == 200
            changed = True
        return response

    assert process_next(client.app.state.db, client.app.state.storage, client.app.state.settings,
                        "http://testserver", httpx.MockTransport(handle))
    with client.app.state.db() as db:
        job = db.scalars(select(SpeechRecord).where(SpeechRecord.kind == "job")).first()
        assert job.state == "queued" and job.lease_until == 0
        job.available_at = 0
        db.commit()
    assert not client.get(f"/v1/profiles/{profile['id']}").json()["sample_ready"]
    run_jobs(client)
    current = client.get(f"/v1/profiles/{profile['id']}").json()
    assert current["version"] == 2 and current["sample_ready"]
    assert client.get(current["sample_audio_url"]).headers["x-profile-version"] == "2"

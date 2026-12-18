import hashlib
import io

import numpy as np
import pytest
import soundfile as sf
from conftest import audio_fixture

from services.providers import Speech
from services.standard_voice.saved_presets import (
    NeutralParameters,
    audio_key,
    load_preset,
    preview_audio,
    save_preset,
)
from services.standard_voice.tuning import SpeechTuning


def archive(client, tmp_path, tuning=None):
    settings = client.app.state.settings
    root = tmp_path / "model"
    (root / "custom").mkdir(parents=True, exist_ok=True)
    speaker = root / "custom/promotion-reference.safetensors"
    speaker.write_bytes(b"private-unit-test-speaker")
    settings.bilingual_voice_model_path = str(root)
    audio = audio_fixture(.5)
    preset = save_preset(settings, client.app.state.storage, "a", "neutral-original-v1", "Original",
                        audio, speaker.read_bytes(), NeutralParameters(tuning=tuning or SpeechTuning()))
    return preset, audio, speaker


def test_saved_preview_is_lossless_private_and_immutable(client, tmp_path):
    preset, audio, speaker = archive(client, tmp_path)
    settings, store = client.app.state.settings, client.app.state.storage
    assert load_preset(settings, "a", preset.id) == preset
    assert preview_audio(store, "a", preset) == audio
    assert (store.root / audio_key("a", preset)).read_bytes() != audio
    assert store.get(f"a/saved-neutral/{preset.id}-speaker.safetensors") == speaker.read_bytes()
    assert save_preset(settings, store, "a", preset.id, "Original", audio, speaker.read_bytes(),
                       NeutralParameters()) == preset
    with pytest.raises(ValueError, match="immutable"):
        save_preset(settings, store, "a", preset.id, "Original", audio_fixture(.7), speaker.read_bytes(),
                    NeutralParameters())
    assert hashlib.sha256(preview_audio(store, "a", preset)).hexdigest() == preset.audio_sha256
    with pytest.raises(ValueError):
        load_preset(settings, "a", "../neutral-original-v1")


def test_catalog_and_preview_follow_tenant_and_access_checks(client, tmp_path):
    preset, audio, _ = archive(client, tmp_path)
    catalog = client.get("/v1/tts/presets")
    assert catalog.status_code == 200
    assert catalog.json()[0]["speaker_available"] is True
    url = catalog.json()[0]["preview_url"]
    assert client.get(url).content == audio
    assert client.get(url).headers["cache-control"] == "no-store"
    for path in ("/v1/tts/presets", url):
        assert client.get(path, headers={"Authorization": "Bearer invalid"}).status_code == 401
        assert client.get(path, headers={"Authorization": "Bearer review"}).status_code == 200
    assert client.get("/v1/tts/presets", headers={"Authorization": "Bearer other"}).json() == []
    assert client.get(url, headers={"Authorization": "Bearer other"}).status_code == 404
    assert client.post("/v1/tts/standard", json={"text": "hello", "language_code": "te-IN", "preset_id": preset.id},
                       headers={"Authorization": "Bearer other"}).status_code == 404


def test_saved_generation_keeps_neutral_pitch_pace_and_smooth_edges(client, tmp_path):
    preset, _, speaker = archive(client, tmp_path, SpeechTuning(clarity_db=1, body_db=-1, air_db=1))
    calls = []

    class Provider:
        async def synthesize(self, text, language, **options):
            calls.append((text, options))
            # Nonzero outer samples exercise the final edge fade after EQ.
            output = io.BytesIO()
            sf.write(output, np.full(2400, .1), 24000, format="WAV")
            return Speech(output.getvalue(), 24000, "unit-test-not-real-speech")

    client.app.state.providers.standard_tts = Provider()
    payload = {"text": "నమస్కారం hello", "language_code": "te-IN", "preset_id": preset.id, "mood": "angry", "pace": 1.4,
               "tone": "deep_clear", "delivery": "calm", "tuning": {"target_wpm": 195, "fillers": 2}}
    response = client.post("/v1/tts/standard", json=payload)
    assert response.status_code == 200, response.text
    assert response.headers["x-delivery-profile"] == "natural"
    assert response.headers["x-sentiment-status"] == "off"
    assert response.headers["x-filler-count"] == "0"
    assert calls == [(payload["text"], {"pace": 1.0, "tone": "original", "phrase_mode": "reading",
                                      "voice": "promotion_reference", "delivery": "natural"})]
    output, rate = sf.read(io.BytesIO(response.content))
    assert len(output) == 2400 and rate == 24000
    assert output[0] == output[-1] == 0
    assert np.isfinite(output).all()
    speaker.write_bytes(b"changed-speaker")
    assert client.get("/v1/tts/presets").json()[0]["speaker_available"] is False
    assert client.post("/v1/tts/standard", json=payload).status_code == 409
    assert len(calls) == 1
    assert client.get(f"/v1/tts/presets/{preset.id}/audio").status_code == 200


def test_tampered_preview_is_rejected(client, tmp_path):
    preset, _, _ = archive(client, tmp_path)
    client.app.state.storage.put(audio_key("a", preset), audio_fixture(.8))
    assert client.get(f"/v1/tts/presets/{preset.id}/audio").status_code == 404

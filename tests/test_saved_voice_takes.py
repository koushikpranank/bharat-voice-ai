import base64
import hashlib
import io
import json
import threading
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf
from conftest import audio_fixture
from fastapi.testclient import TestClient
from pydantic import ValidationError

from services.realtime_tts.engine import Audio, VoiceEngine
from services.realtime_tts.main import create_app
from services.standard_voice.saved_presets import NeutralParameters, save_preset


def test_saved_take_passes_seed_without_changing_speaker_or_neutral_delivery(client, tmp_path):
    root = tmp_path / "model"
    speaker = root / "custom/promotion-reference.safetensors"
    speaker.parent.mkdir(parents=True)
    speaker.write_bytes(b"same-private-female-speaker")
    settings = client.app.state.settings
    settings.bilingual_voice_model_path = str(root)
    preset = save_preset(settings, client.app.state.storage, "a", "female-take-v3", "Female take",
                         audio_fixture(.2), speaker.read_bytes(), NeutralParameters(seed=2026))
    calls = []

    class Provider:
        async def synthesize(self, text, language, **options):
            from services.speech_types import Speech
            calls.append(options)
            return Speech(audio_fixture(.2), 24000, "test-only")

    client.app.state.providers.standard_tts = Provider()
    response = client.post("/v1/tts/standard", json={"text": "తెలుగు English.", "language_code": "te-IN",
                           "preset_id": preset.id, "mood": "angry", "voice": "srinivas"})
    assert response.status_code == 200
    assert response.headers["x-synthesis-seed"] == "2026"
    assert response.headers["x-sentiment-status"] == "off"
    assert calls == [{"pace": 1.0, "tone": "original", "seed": 2026, "phrase_mode": "reading",
                      "voice": "promotion_reference", "delivery": "natural"}]
    assert hashlib.sha256(speaker.read_bytes()).hexdigest() == preset.speaker_sha256


@pytest.mark.parametrize("seed", [-1, 2**32, True, "2026", 2.5])
def test_saved_take_rejects_invalid_seed(seed):
    with pytest.raises(ValidationError):
        NeutralParameters(seed=seed)


def test_selected_take_bypasses_audio_cached_for_the_frozen_seed(monkeypatch):
    monkeypatch.setenv("TTS_CACHE_PATH", "/nonexistent/test-only-cache")
    calls = []

    class Engine:
        profile = {"profile": "test-only"}
        profiles = {"promotion_reference": profile}

        def render(self, text, delivery, cancel, previous, voice, seed=None):
            calls.append((voice, seed))
            return Audio(audio_fixture(.03), .03)

    with TestClient(create_app(engine_factory=Engine, token="k" * 32)) as worker:
        worker.app.state.cache[("promotion_reference", "Hello.", "natural")] = Audio(audio_fixture(.01), .01)
        response = worker.post("/stream", headers={"Authorization": "Bearer " + "k" * 32}, json={
            "tenant_id": "a", "call_id": "take", "turn_id": 1, "voice": "promotion_reference",
            "text": "Hello.", "delivery": "natural", "seed": 2026})
        events = [json.loads(line) for line in response.text.splitlines()]
        event = next(item for item in events if item["type"] == "audio")
        assert not event["cached"]
        assert sf.info(io.BytesIO(base64.b64decode(event["audio_base64"]))).duration == .03
        assert calls == [("promotion_reference", 2026)]
        assert events[-1]["type"] == "done"
        invalid = worker.post("/stream", headers={"Authorization": "Bearer " + "k" * 32}, json={
            "tenant_id": "a", "call_id": "invalid", "turn_id": 1, "text": "Hello.", "seed": -1})
        assert invalid.status_code == 422


def test_take_changes_only_generation_noise_and_keeps_the_frozen_default():
    engine = VoiceEngine.__new__(VoiceEngine)
    engine.profile = {"voice": "Fixture", "seed": 1729, "pause_seconds": .18}
    engine.profiles = {"fixture": engine.profile}
    engine.root = Path("/unused")
    calls = []

    def say(text, **options):
        calls.append(options)
        return np.full(2400, .1, dtype=np.float32)

    engine.model = SimpleNamespace(language="te", _normalize=lambda text, **_: text,
                                   sp=SimpleNamespace(encode=lambda _: [1]), say=say)
    engine.render("Hello తెలుగు.", "natural", threading.Event(), voice="fixture", seed=2026)
    engine.render("Hello తెలుగు.", "natural", threading.Event(), voice="fixture")
    assert calls == [{"voice": "Fixture", "seed": 2026, "pause": .18},
                     {"voice": "Fixture", "seed": 1729, "pause": .18}]


async def test_take_reaches_the_worker_without_changing_mixed_language_text(monkeypatch):
    from services.realtime_tts import client as module
    from services.standard_voice.library import StandardVoiceLibrary

    payloads = []

    async def events(settings, payload):
        payloads.append(payload)
        yield {"type": "audio", "audio_base64": base64.b64encode(audio_fixture(.1)).decode()}

    monkeypatch.setattr(module, "stream_events", events)
    provider = module.RemoteBilingualVoice(SimpleNamespace(), "Promotion Reference")
    library = StandardVoiceLibrary.__new__(StandardVoiceLibrary)
    library.default_voice = "promotion_reference"
    library.voices = library.bilingual = {"promotion_reference": provider}
    text = "నమస్కారం! Please share your phone number."
    speech = await library.synthesize(text, "te-IN", voice="promotion_reference", seed=2026,
                                      delivery="natural", tone="original", pace=1, phrase_mode="reading")
    assert speech.sample_rate == 24000
    assert payloads[0]["text"] == text
    assert payloads[0]["seed"] == 2026
    assert payloads[0]["voice"] == "promotion_reference"
    assert payloads[0]["delivery"] == "natural"
    assert payloads[0]["phrase_mode"] == "reading"

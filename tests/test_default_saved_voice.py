import pytest
from conftest import audio_fixture

from services.standard_voice.saved_presets import (
    NeutralParameters,
    default_preset_id,
    folder,
    save_preset,
    set_default_preset,
)


def archive(client, tmp_path):
    settings = client.app.state.settings
    speaker = tmp_path / "model/custom/promotion-reference.safetensors"
    speaker.parent.mkdir(parents=True)
    speaker.write_bytes(b"same-female-speaker")
    settings.bilingual_voice_model_path = str(speaker.parents[1])
    preset = save_preset(settings, client.app.state.storage, "a", "natural-flow", "Natural Flow",
                         audio_fixture(.1), speaker.read_bytes(), NeutralParameters(seed=2026))
    return settings, preset, speaker


def test_default_survives_settings_reload_and_stays_tenant_scoped(client, tmp_path):
    settings, preset, _ = archive(client, tmp_path)
    assert default_preset_id(settings, "a") is None
    manifest = folder(settings, "a") / (preset.id + ".json")
    original = manifest.read_bytes()
    assert set_default_preset(settings, "a", preset.id) == preset
    assert default_preset_id(settings.model_copy(), "a") == preset.id
    assert default_preset_id(settings, "b") is None
    item = client.get("/v1/tts/presets").json()[0]
    assert item["is_default"] and item["parameters"]["seed"] == 2026
    assert item["parameters"]["mood"] == "off"
    assert client.get("/v1/tts/presets", headers={"Authorization": "Bearer other"}).json() == []
    assert manifest.read_bytes() == original


def test_missing_or_changed_speaker_cannot_become_default(client, tmp_path):
    settings, preset, speaker = archive(client, tmp_path)
    with pytest.raises(FileNotFoundError):
        set_default_preset(settings, "b", preset.id)
    speaker.write_bytes(b"another-speaker")
    with pytest.raises(ValueError, match="unavailable"):
        set_default_preset(settings, "a", preset.id)
    assert default_preset_id(settings, "a") is None


def test_invalid_or_dangling_pointer_does_not_select_another_voice(client, tmp_path):
    settings, _, _ = archive(client, tmp_path)
    pointer = folder(settings, "a") / "default-preset.txt"
    for value in ("../outside", "missing-voice"):
        pointer.write_text(value)
        assert not any(item["is_default"] for item in client.get("/v1/tts/presets").json())

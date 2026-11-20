from pathlib import Path

import pytest
from conftest import audio_fixture

from services.providers import Speech
from services.standard_voice.library import StandardVoiceLibrary
from services.standard_voice.piper import StandardTeluguVoice


@pytest.fixture
def installed_choices(client, tmp_path, monkeypatch):
    settings = client.app.state.settings
    calls = []
    for name,field in [("venkatesh","standard_male_voice_model_path"),("padmavathi","standard_female_voice_model_path")]:
        path = tmp_path/f"te_IN-{name}-medium.onnx"
        path.write_bytes(b"TEST_CHECKPOINT_PLACEHOLDER")
        Path(str(path)+".json").write_text("{}")
        setattr(settings,field,str(path))
    settings.standard_voice_model_path = settings.standard_male_voice_model_path
    monkeypatch.setattr(StandardTeluguVoice,"configured",property(lambda self: bool(self.path and self.path.is_file() and Path(str(self.path)+".json").is_file())))
    def generate(self, text, delivery, pace, tone):
        calls.append((self.voice_name,text,delivery,pace,tone))
        return Speech(audio_fixture(.5),24000,f"TEST_ONLY/{self.voice_name}")
    monkeypatch.setattr(StandardTeluguVoice,"_synthesize",generate)
    client.app.state.providers.standard_tts = StandardVoiceLibrary(settings)
    return calls


def test_catalog_offers_both_voices_without_exposing_local_paths(client,installed_choices):
    result = client.get("/v1/capabilities").json()["standard_tts"]
    assert result["default_voice"] == "venkatesh"
    assert [option["id"] for option in result["voices"]] == ["venkatesh","padmavathi"]
    assert [option["default_pace"] for option in result["voices"]] == [1.4,1.15]
    assert all(option["configured"] for option in result["voices"])
    assert all(set(option) == {"id","label","name","presentation","description","configured","default_pace","default_tone"} for option in result["voices"])


def test_each_request_uses_selected_checkpoint_with_its_own_default_pace(client,installed_choices):
    payload = {"text":"నమస్కారం. మీకు ఎలా సహాయం చేయగలను?","language_code":"te-IN"}
    female = client.post("/v1/tts/standard",json={**payload,"voice":"padmavathi"})
    assert female.status_code == 200
    assert female.headers["x-standard-voice"] == "padmavathi"
    assert female.headers["x-speech-pace"] == "1.15"
    assert female.headers["x-model-version"] == "TEST_ONLY/Padmavathi"
    male = client.post("/v1/tts/standard",json=payload)
    assert male.status_code == 200
    assert male.headers["x-standard-voice"] == "venkatesh"
    assert male.headers["x-speech-pace"] == "1.4"
    assert [call[0] for call in installed_choices] == ["Padmavathi","Venkatesh"]
    assert all(call[1] == payload["text"] for call in installed_choices)
    override = client.post("/v1/tts/standard",json={**payload,"voice":"padmavathi","pace":1.25,"mood":"warm","tone":"original"})
    assert override.status_code == 200
    assert installed_choices[-1] == ("Padmavathi",payload["text"],"warm",1.25,"original")


def test_missing_selected_voice_does_not_silently_speak_with_the_other(client,installed_choices):
    Path(client.app.state.settings.standard_female_voice_model_path).unlink()
    capability = client.get("/v1/capabilities").json()["standard_tts"]
    assert capability["configured"] is True
    assert capability["voices"][1]["configured"] is False
    payload = {"text":"నమస్కారం","language_code":"te-IN"}
    result = client.post("/v1/tts/standard",json={**payload,"voice":"padmavathi"})
    assert result.status_code == 503
    assert "--add-only" in result.json()["detail"]
    assert installed_choices == []
    assert client.post("/v1/tts/standard",json={**payload,"voice":"venkatesh"}).status_code == 200
    assert client.post("/v1/tts/standard",json={**payload,"voice":"unknown"}).status_code == 422

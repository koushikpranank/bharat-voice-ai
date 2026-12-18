import pytest
from pydantic import ValidationError

from services.standard_voice.pronunciation import Pronunciation


def test_mismatched_telugu_hint_explains_the_accepted_format(client):
    result = client.post("/v1/tts/standard", json={
        "text": "నమస్కారం", "language_code": "te-IN",
        "pronunciations": [{"word": "నమస్కారం", "say_as": "hello"}],
    })
    assert result.status_code == 422
    error = result.json()["detail"][0]
    assert error["loc"] == ["body", "pronunciations", 0]
    assert "does not match" in error["msg"]
    assert "Telugu spelling" in error["msg"]


def test_native_spellings_and_english_initials_stay_in_the_original_script():
    native = Pronunciation(word="నమస్కారం", say_as="నమస్కారం")
    english = Pronunciation(word="UPI", say_as="U P I")
    assert native.say_as == "నమస్కారం"
    assert english.say_as == "U P I"
    with pytest.raises(ValidationError, match="same language"):
        Pronunciation(word="hello", say_as="హలో")

import hashlib
import json
from pathlib import Path

import pytest
from conftest import audio_fixture
from pydantic import ValidationError

from services.speech_types import Speech
from services.standard_voice.phonetic_hints import InputPronunciation
from services.standard_voice.pronunciation import apply_pronunciations, spoken_spans


@pytest.mark.parametrize(("word", "hint", "expected"), [
    ("నమస్కారం", "na-mas-KAA-ram", "నమస్కారం"),
    ("నమస్కారం", "NA-MAS-KAA-RAM", "నమస్కారం"),
    ("నమస్కారం", "na mas KAA ram", "నమస్కారం"),
    ("నమస్కరం", "na-mas-kaa-ram", "నమస్కారం"),
    ("నీరు", "nee-ru", "నీరు"),
    ("తెలుగు", "te-lu-gu", "తెలుగు"),
    ("పేరు", "pe-ru", "పేరు"),
    ("పేరు", "pae-ru", "పేరు"),
    ("పట్టు", "pat-tu", "పట్టు"),
    ("అందం", "an-dam", "అందం"),
    ("గంగ", "ganga", "గంగ"),
    ("ప్రశ్న", "prash-na", "ప్రశ్న"),
    ("భాష", "bhaa-sha", "భాష"),
    ("ముఖ్యం", "mu-khyam", "ముఖ్యం"),
    ("వాయిస్", "vaa-yis", "వాయిస్"),
    ("హమ్మయ్య", "hammayya", "హమ్మయ్య"),
    ("ఏఐ", "ae-ai", "ఏఐ"),
    ("మీ పేరు", "mee paeru", "మీ పేరు"),
    ("అఐ", "a-ai", "అఐ"),
    ("ఆఇ", "aa-i", "ఆఇ"),
    ("శ్రీనివాస్", "sree-ni-vaas", "శ్రీనివాస్"),
    ("కౌశిక్", "kou-shik", "కౌశిక్"),
    ("రామ్", "RAAM", "రామ్"),
    ("రాం", "RAAM", "రాం"),
])
def test_latin_hints_resolve_to_native_telugu_with_original_consonants(word, hint, expected):
    entry = InputPronunciation(word=word, say_as=hint)
    assert entry.say_as == expected
    assert entry.phonetic_hint == hint
    assert entry.model_dump() == {"word": word, "say_as": expected}


def test_english_words_stay_english_in_a_mixed_script():
    entries = [InputPronunciation(word="నమస్కారం", say_as="na-mas-KAA-ram"),
               InputPronunciation(word="UPI", say_as="U P I")]
    result = apply_pronunciations("నమస్కారం. Please share your UPI number, నమస్కారంX.", entries)
    assert result == "నమస్కారం. Please share your U P I number, నమస్కారంX."
    assert all(not any("a" <= char.lower() <= "z" for char in text)
               for language, text in spoken_spans(entries[0].say_as) if language == "te")
    assert entries[1].phonetic_hint is None


@pytest.mark.parametrize("hint", ["hello", "nmskrm", "na-mas-kaa-ram!", "<script>", "123", "a" * 81])
def test_unsupported_or_mismatched_hints_fail_without_synthesis(hint):
    with pytest.raises(ValidationError):
        InputPronunciation(word="నమస్కారం", say_as=hint)


def test_mixed_language_targets_require_separate_rules():
    with pytest.raises(ValidationError, match="separate pronunciation rules"):
        InputPronunciation(word="నమస్కారం hello", say_as="namaskaram hello")
    with pytest.raises(ValidationError, match="one hint per Telugu word"):
        InputPronunciation(word="మీ పేరు", say_as="mee-pae-ru")


def test_ambiguous_vowel_grouping_requires_syllable_hyphens():
    with pytest.raises(ValidationError, match="Ambiguous vowel grouping"):
        InputPronunciation(word="అఐ", say_as="aai")


def test_preview_does_not_load_a_model_or_generate_audio(client):
    result = client.post("/v1/tts/pronunciations/preview", json={"pronunciations": [
        {"word": "నమస్కారం", "say_as": "na-mas-KAA-ram"}, {"word": "UPI", "say_as": "U P I"},
    ]})
    assert result.status_code == 200
    assert result.json() == {"pronunciations": [
        {"word": "నమస్కారం", "say_as": "నమస్కారం", "phonetic_hint": "na-mas-KAA-ram"},
        {"word": "UPI", "say_as": "U P I", "phonetic_hint": None},
    ]}
    assert client.post("/v1/tts/pronunciations/preview", json={"pronunciations": []},
                       headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert client.post("/v1/tts/pronunciations/preview", json={"pronunciations": []},
                       headers={"Authorization": "Bearer review"}).status_code == 403


def test_phonetic_generation_keeps_the_saved_female_voice_and_emotions_off(client, tmp_path):
    from test_saved_neutral_voices import archive

    preset, _, speaker = archive(client, tmp_path)
    calls = []
    class Provider:
        async def synthesize(self, text, language, **options):
            entries = options.pop("pronunciations")
            calls.append((apply_pronunciations(text, entries), options))
            assert entries[0].model_dump() == {"word": "నమస్కారం", "say_as": "నమస్కారం"}
            return Speech(audio_fixture(.5), 24000, "unit-test-only")
    client.app.state.providers.standard_tts = Provider()
    before = hashlib.sha256(speaker.read_bytes()).hexdigest()
    result = client.post("/v1/tts/standard", json={
        "text": "నమస్కారం, hello!", "language_code": "te-IN", "preset_id": preset.id,
        "mood": "angry", "voice": "srinivas", "pace": 1.4,
        "pronunciations": [{"word": "నమస్కారం", "say_as": "na-mas-KAA-ram"}],
    })
    assert result.status_code == 200, result.text
    assert result.headers["x-standard-voice"] == "promotion_reference"
    assert result.headers["x-sentiment-status"] == "off"
    assert result.headers["x-delivery-profile"] == "natural"
    assert calls == [("నమస్కారం, hello!", {"pace": 1.0, "tone": "original", "phrase_mode": "reading",
                                          "voice": "promotion_reference", "delivery": "natural"})]
    assert hashlib.sha256(speaker.read_bytes()).hexdigest() == before


def test_phonetic_adapter_keeps_the_locked_pronunciation_source_unchanged():
    source = Path("services/standard_voice/pronunciation.py").read_bytes()
    expected = json.loads(Path("configs/bilingual-voice-lock.json").read_text())["pronunciation_source_sha256"]
    assert hashlib.sha256(source).hexdigest() == expected

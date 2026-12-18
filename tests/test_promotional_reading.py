import json

import pytest
from fastapi.testclient import TestClient

from services.realtime_tts.engine import Audio
from services.realtime_tts.main import create_app
from services.standard_voice.promotion import reading_plan


def test_reading_retains_a_complete_sentence_past_the_conversation_cutoff():
    text = "ప్లాన్స్ నెలకు కేవలం రెండు వందల తొంభై తొమ్మిది డాలర్ల నుంచే ప్రారంభం!"
    assert len(text) > 60
    assert [part.text for part in reading_plan(text)] == [text]


def test_reading_spaces_initials_in_their_own_script_and_keeps_other_words():
    text = "AI, DND మరియు ఏఐ డీఎన్‌డీ చెక్స్. English stays English; myAI stays myAI."
    result = " ".join(part.text for part in reading_plan(text))
    assert result == "A I, D N D మరియు ఏ ఐ డీ ఎన్ డీ చెక్స్. English stays English; myAI stays myAI."


def test_paragraph_and_sentence_pauses_differ_without_adding_fillers():
    plan = reading_plan("హలో! ఎలా ఉన్నారు? బాగున్నాను.\n\nమరి ప్రారంభిద్దాం.")
    assert [part.gap_before for part in plan] == [0, .36]
    assert plan[0].text == "హలో! ఎలా ఉన్నారు? బాగున్నాను."
    assert " ".join(part.text for part in plan) == "హలో! ఎలా ఉన్నారు? బాగున్నాను. మరి ప్రారంభిద్దాం."


def test_reading_groups_short_complete_sentences_without_changing_conversation_chunks():
    from services.realtime_tts.phrases import split_phrases

    text = "ఎన్ని కాల్స్ జరిగాయి? ఎన్ని లీడ్స్ వచ్చాయి? అన్నీ లైవ్‌గా చూడొచ్చు."
    assert len(split_phrases(text)) == 3
    assert [part.text for part in reading_plan(text)] == [text]


def test_grouped_sentences_stay_bounded_and_keep_terminal_pauses():
    sentence = "మీ కస్టమర్లతో వాళ్ల సొంత భాషలోనే మాట్లాడుతుంది."
    text = " ".join([sentence] * 5)
    plan = reading_plan(text)
    assert len(plan) == 3
    assert [part.gap_before for part in plan] == [0, .20, .20]
    assert all(len(part.text) <= 100 for part in plan)
    assert " ".join(part.text for part in plan) == text


def test_long_mixed_reading_keeps_words_and_identifiers_inside_the_budget():
    text = "Please check AB-123 at example.com/pay for ₹2,500.50. " + "తెలుగు English " * 20
    plan = reading_plan(text)
    assert " ".join(part.text for part in plan) == " ".join(text.split())
    assert all(len(part.text) <= 100 for part in plan)
    assert any("example.com/pay" in part.text for part in plan)


@pytest.mark.parametrize("text", ["   ", "x" * 101])
def test_reading_rejects_empty_or_unbounded_words(text):
    with pytest.raises(ValueError):
        reading_plan(text)


def test_worker_reading_mode_preserves_a_whole_sentence_and_exposes_pause_plan(monkeypatch):
    from conftest import audio_fixture

    monkeypatch.setenv("TTS_CACHE_PATH", "/nonexistent/test-only-cache")
    class Engine:
        profile = {"profile": "fixture"}
        profiles = {"srinivas": profile}

        def __init__(self):
            self.texts = []

        def render(self, text, *args):
            self.texts.append(text)
            return Audio(audio_fixture(.02), .02)

    engine = Engine()
    text = "ప్లాన్స్ నెలకు కేవలం రెండు వందల తొంభై తొమ్మిది డాలర్ల నుంచే ప్రారంభం!"
    with TestClient(create_app(engine_factory=lambda: engine, token="k" * 32)) as client:
        response = client.post("/stream", headers={"Authorization": "Bearer " + "k" * 32}, json={
            "tenant_id": "a", "call_id": "promo", "turn_id": 1, "text": text + "\n\nAI helps.",
            "phrase_mode": "reading"})
        events = [json.loads(line) for line in response.text.splitlines()]
        audio = [event for event in events if event["type"] == "audio"]
        assert engine.texts == [text, "A I helps."]
        assert [event["planned_gap_seconds"] for event in audio] == [0, .36]
        assert all(event["phrase_mode"] == "reading" for event in audio)
        assert events[-1]["type"] == "done"

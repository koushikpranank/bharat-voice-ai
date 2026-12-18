"""Serving correctness tests use synthetic audio; quality/performance use the real checkpoint."""
import asyncio
import json
import threading

import pytest
from conftest import audio_fixture
from fastapi.testclient import TestClient

from services.realtime_tts.engine import Audio, InferenceCancelled
from services.realtime_tts.main import create_app
from services.realtime_tts.phrases import split_phrases
from services.realtime_tts.scheduler import Rejected, Scheduler


class Engine:
    profile = {"profile": "test-only"}
    profiles = {"srinivas": profile, "bhavana": {"profile": "test-bhavana"}}

    def __init__(self):
        self.order = []
        self.entered = threading.Event()
        self.block = False

    def render(self, text, delivery, cancel, previous=None, voice="srinivas"):
        self.order.append(text)
        self.entered.set()
        while self.block:
            if cancel.wait(.002):
                raise InferenceCancelled()
        return Audio(audio_fixture(.02), .02)


def test_phrase_boundaries_keep_both_scripts_and_identifiers():
    text = "మీ order AB-123 amount ₹2,500.50 ఉంది. Please check example.com/pay now!"
    phrases = split_phrases(text, soft_limit=30, hard_limit=60)
    assert " ".join(phrases) == text
    assert all(len(p) <= 60 for p in phrases)
    assert any("₹2,500.50" in p for p in phrases)
    with pytest.raises(ValueError):
        split_phrases("x" * 181)
    with pytest.raises(ValueError):
        split_phrases("   ")


async def test_interrupt_releases_active_inference_and_cancels_queued_turn():
    engine = Engine()
    engine.block = True
    scheduler = Scheduler(engine, max_wait=1)
    await scheduler.start()
    first = scheduler.begin(("tenant", "one"), 1)
    active = asyncio.create_task(scheduler.submit(first, "first", "calm"))
    while not engine.entered.is_set():
        await asyncio.sleep(.001)
    second = scheduler.begin(("tenant", "two"), 1)
    queued = asyncio.create_task(scheduler.submit(second, "never-speak", "calm"))
    await asyncio.sleep(.002)
    scheduler.interrupt(second.key, 1)
    scheduler.interrupt(first.key, 1)
    for task in (active, queued):
        with pytest.raises(Rejected, match="cancelled"):
            await asyncio.wait_for(task, .2)
    assert engine.order == ["first"]
    await scheduler.close()


async def test_queue_deadline_fires_while_another_job_is_still_running():
    engine = Engine()
    engine.block = True
    scheduler = Scheduler(engine, max_wait=.03)
    await scheduler.start()
    first = scheduler.begin(("a", "one"), 1)
    task = asyncio.create_task(scheduler.submit(first, "blocking", "calm"))
    while not engine.entered.is_set():
        await asyncio.sleep(.001)
    second = scheduler.begin(("a", "two"), 1)
    with pytest.raises(Rejected, match="queue_deadline"):
        await scheduler.submit(second, "late", "calm")
    assert scheduler.active is not None
    scheduler.stop(first)
    await asyncio.gather(task, return_exceptions=True)
    await scheduler.close()


async def test_turns_are_monotonic_and_tenants_are_isolated():
    scheduler = Scheduler(Engine())
    old = scheduler.begin(("a", "call"), 1)
    other = scheduler.begin(("b", "call"), 1)
    new = scheduler.begin(old.key, 2)
    assert old.cancel.is_set() and not new.cancel.is_set() and not other.cancel.is_set()
    scheduler.interrupt(new.key, 3)
    with pytest.raises(Rejected, match="stale_turn"):
        scheduler.begin(old.key, 3)
    assert scheduler.begin(old.key, 4).number == 4
    await scheduler.close()


async def test_pending_is_bounded_and_calls_rotate():
    engine = Engine()
    engine.block = True
    scheduler = Scheduler(engine, max_pending=2, max_wait=1)
    await scheduler.start()
    turns = [scheduler.begin(("a", str(i)), 1) for i in range(4)]
    tasks = [asyncio.create_task(scheduler.submit(turns[0], "0", "calm"))]
    while not engine.entered.is_set():
        await asyncio.sleep(.001)
    for i in (1, 2):
        tasks.append(asyncio.create_task(scheduler.submit(turns[i], str(i), "calm")))
    await asyncio.sleep(.005)
    with pytest.raises(Rejected, match="queue_full"):
        await scheduler.submit(turns[3], "3", "calm")
    engine.block = False
    await asyncio.gather(*tasks)
    assert engine.order == ["0", "1", "2"]
    await scheduler.close()


def test_worker_requires_auth_and_reports_unknown_delivery_as_calm():
    engine = Engine()
    with TestClient(create_app(engine_factory=lambda: engine, token="k" * 32)) as client:
        payload = {"tenant_id": "a", "call_id": "test", "turn_id": 1, "text": "Hello. Telugu తెలుగు.", "delivery": "unknown"}
        assert client.post("/stream", json=payload).status_code == 401
        response = client.post("/stream", headers={"Authorization": "Bearer " + "k" * 32}, json=payload)
        events = [json.loads(s) for s in response.text.splitlines()]
        assert [e["type"] for e in events] == ["start", "audio", "audio", "done"]
        assert events[1]["delivery"] == "calm"
        assert client.post("/stream", headers={"Authorization": "Bearer " + "k" * 32}, json=payload).status_code == 409




async def test_finished_calls_do_not_consume_active_call_capacity():
    scheduler = Scheduler(Engine(), max_calls=2)
    for i in range(5):
        turn = scheduler.begin(("tenant", str(i)), 1)
        scheduler.stop(turn, count=False)
        scheduler.finish(turn)
    active = scheduler.begin(("tenant", "active"), 1)
    scheduler.begin(("tenant", "second"), 1)
    with pytest.raises(Rejected, match="call_capacity"):
        scheduler.begin(("tenant", "third"), 1)
    assert not active.cancel.is_set()
    await scheduler.close()


def test_lightweight_reply_reuses_llm_metadata_without_classification(client):
    from types import SimpleNamespace

    class LLM:
        async def respond(self, *args, **kwargs):
            assert kwargs["structured_delivery"] is True
            return {"reply": "మీకు సహాయం చేస్తాను.", "delivery": "empathetic"}

    class Classifier:
        async def interpret(self, *args, **kwargs):
            raise AssertionError("No second LLM call for delivery classification")

    client.app.state.settings.realtime_tts_url = "http://worker"
    client.app.state.providers = SimpleNamespace(llm=LLM(), sentiment=Classifier())
    result = client.post("/v1/llm/respond", json={"text": "నాకు సహాయం కావాలి", "language_code": "te-IN",
                                              "spoken_reply": True, "mood": "auto"})
    assert result.status_code == 200, result.text
    assert result.json()["input_sentiment"]["selected_mood"] == "empathetic"
    assert result.json()["input_sentiment"]["status"] == "reply_metadata"


def test_gateway_uses_server_identity_and_forwards_phrase_errors(client, monkeypatch):
    from apps.api import realtime_tts

    observed = []

    async def events(settings, payload):
        observed.append(payload)
        yield {"type": "error", "code": "queue_deadline", "turn_id": 1}

    async def stop(*args):
        pass

    monkeypatch.setattr(realtime_tts, "stream_events", events)
    monkeypatch.setattr(realtime_tts, "interrupt", stop)
    client.app.state.settings.realtime_tts_url = "http://worker"
    result = client.post("/v1/tts/realtime/stream", json={"call_id": "same", "turn_id": 1,
                          "text": "English తెలుగు", "tenant_id": "forged"})
    assert result.status_code == 200
    assert json.loads(result.text)["code"] == "queue_deadline"
    assert observed[0]["tenant_id"] != "forged"
    assert len(observed[0]["tenant_id"]) == 64


async def test_runaway_phrase_fails_without_publishing_partial_audio():
    from services.realtime_tts.engine import PhraseBudgetExceeded

    class BudgetEngine(Engine):
        def render(self, *args):
            raise PhraseBudgetExceeded()

    scheduler = Scheduler(BudgetEngine())
    await scheduler.start()
    turn = scheduler.begin(("a", "one"), 1)
    with pytest.raises(Rejected, match="phrase_budget"):
        await scheduler.submit(turn, "runaway", "calm")
    assert scheduler.counts["generated"] == 0
    assert scheduler.counts["phrase_budget"] == 1
    await scheduler.close()


def test_approved_greeting_cache_supports_warm_delivery_without_a_new_inference():
    engine = Engine()
    with TestClient(create_app(engine_factory=lambda: engine, token='k' * 32)) as client:
        engine.order.clear()
        response = client.post('/stream', headers={'Authorization': 'Bearer '+ 'k' * 32}, json={
            'tenant_id': 'a', 'call_id': 'cached-warm', 'turn_id': 1, 'text': 'నమస్కారం!', 'delivery': 'warm'})
        events = [json.loads(raw) for raw in response.text.splitlines()]
        assert events[1]['cached'] is True
        assert events[1]['delivery'] == 'warm'
        assert engine.order == []
        assert client.app.state.scheduler.counts['cache_hits_warm'] == 1


def test_female_and_male_cached_audio_are_separate_and_correctly_labelled():
    import base64
    import io

    import numpy as np
    import soundfile as sf

    from services.audio import wav_bytes

    class DistinctVoices(Engine):
        def render(self, text, delivery, cancel, previous=None, voice='srinivas'):
            self.order.append(voice)
            level = .1 if voice == 'bhavana' else .2
            return Audio(wav_bytes(np.full(2400, level, dtype=np.float32), 24000), .1)

    engine = DistinctVoices()
    with TestClient(create_app(engine_factory=lambda: engine, token='k'*32)) as client:
        engine.order.clear()
        for turn, voice, expected in [(1, 'bhavana', .1), (2, 'srinivas', .2)]:
            response = client.post('/stream', headers={'Authorization': 'Bearer '+'k'*32}, json={
                'tenant_id': 'a', 'call_id': 'switch-speaker', 'turn_id': turn, 'voice': voice,
                'text': 'నమస్కారం!', 'delivery': 'warm'})
            events = [json.loads(raw) for raw in response.text.splitlines()]
            assert events[0]['voice'] == voice
            audio = next(e for e in events if e['type'] == 'audio')
            assert audio['voice'] == voice and audio['cached']
            samples, _ = sf.read(io.BytesIO(base64.b64decode(audio['audio_base64'])))
            assert float(samples.mean()) == pytest.approx(expected, abs=.0001)
        assert engine.order == []


def test_missing_female_profile_is_rejected_instead_of_using_the_male_voice():
    engine = Engine()
    engine.profiles = {'srinivas': engine.profile}
    with TestClient(create_app(engine_factory=lambda: engine, token='k'*32)) as client:
        response = client.post('/stream', headers={'Authorization': 'Bearer '+'k'*32}, json={
            'tenant_id': 'a', 'call_id': 'test', 'turn_id': 1, 'voice': 'bhavana', 'text': 'Hello.'})
        assert response.status_code == 422


def test_reference_voice_is_lazy_and_requests_retain_selected_profile():
    class ReferenceEngine(Engine):
        profiles = {**Engine.profiles, 'promotion_reference': {
            'profile': 'test-reference', 'voice_file': 'custom/promotion-reference.safetensors'}}

        def render(self, text, delivery, cancel, previous=None, voice='srinivas'):
            self.order.append(voice)
            return Audio(audio_fixture(.02), .02)

    engine = ReferenceEngine()
    with TestClient(create_app(engine_factory=lambda: engine, token='k'*32)) as client:
        assert 'promotion_reference' not in engine.order
        response = client.post('/stream', headers={'Authorization': 'Bearer '+'k'*32}, json={
            'tenant_id': 'a', 'call_id': 'reference', 'turn_id': 1,
            'voice': 'promotion_reference', 'text': 'English తెలుగు.'})
        events = [json.loads(raw) for raw in response.text.splitlines()]
        assert events[0]['voice_profile'] == 'test-reference'
        audio = next(event for event in events if event['type'] == 'audio')
        assert audio['voice'] == 'promotion_reference' and not audio['cached']
        assert engine.order[-1] == 'promotion_reference'

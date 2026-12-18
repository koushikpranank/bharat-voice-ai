import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from services.spoken_pipeline import AssistantTurns, cancel_payload, pipeline_events
from services.spoken_reply import ClauseDecoder


def test_incremental_json_emits_a_complete_clause_before_reply_finishes():
    decoder = ClauseDecoder()
    first = '{"delivery":"warm","clauses":["Hello, తెలుగు!"'
    events = []
    for char in first:
        events.extend(decoder.feed(char))
    assert events == [{"text": "Hello, తెలుగు!", "delivery": "warm"}]
    assert decoder.state != "done"
    assert decoder.feed(',"Next \\"word\\"."]}') == [{"text": 'Next "word".', "delivery": "warm"}]
    decoder.finish()


@pytest.mark.parametrize('value', [
    '{"delivery":"calm","clauses":["unfinished',
    '{"delivery":"calm","clauses":["Hello",]}',
    '{"delivery":"calm","clauses":[]}',
    '{"delivery":"calm","clauses":["Hello"],"delivery":"warm"}',
])
def test_incomplete_or_invalid_json_never_reports_complete(value):
    decoder = ClauseDecoder()
    with pytest.raises((ValueError, json.JSONDecodeError)):
        decoder.feed(value)
        decoder.finish()


def test_delivery_is_stable_when_fields_arrive_in_reverse_order():
    decoder = ClauseDecoder()
    assert decoder.feed('{"clauses":["One",') == [{"text": "One", "delivery": "calm"}]
    assert decoder.feed('"Two"],"delivery":"happy"}') == [{"text": "Two", "delivery": "calm"}]
    decoder.finish()


def test_assistant_turn_cancellation_and_worker_number_ranges():
    turns = AssistantTurns()
    one = turns.begin(("a", "call"), 1)
    other = turns.begin(("b", "call"), 1)
    turns.begin(("a", "call"), 2)
    assert one.cancel.is_set() and not other.cancel.is_set()
    with pytest.raises(HTTPException):
        turns.begin(("a", "call"), 2)
    assert cancel_payload('a', 'call', 1)['turn_id'] < 2 * 128 + 1
    turns.stop(("a", "future"), 5)
    with pytest.raises(HTTPException):
        turns.begin(("a", "future"), 5)


async def test_first_audio_precedes_second_llm_clause_and_client_is_reused(monkeypatch):
    import services.spoken_pipeline as pipeline
    from services.realtime_tts import client as voice_client

    release = asyncio.Event()
    finished = asyncio.Event()
    seen_clients, worker_turns = [], []

    class LLM:
        async def stream_spoken(self, *args, **kwargs):
            yield {"type": "clause", "text": "First clause.", "delivery": "warm"}
            await release.wait()
            yield {"type": "clause", "text": "Second clause.", "delivery": "warm"}
            finished.set()
            yield {"type": "llm_done", "metrics": {}}

    async def audio(settings, payload, *, client=None):
        seen_clients.append(client)
        worker_turns.append(payload['turn_id'])
        yield {"type": "audio", "duration_seconds": .1, "sequence": 0, "trailing_quiet_seconds": .1}
        yield {"type": "done"}

    monkeypatch.setattr(pipeline, 'stream_events', audio)
    events = pipeline_events(LLM(), SimpleNamespace(), 'question', 'te-IN', 'tenant', 'namespace', 'call', 1, 'auto')
    assert (await anext(events))['type'] == 'start'
    assert (await anext(events))['type'] == 'text'
    assert (await anext(events))['type'] == 'audio'
    assert not finished.is_set()
    release.set()
    rest = [event async for event in events]
    assert rest[-1]['type'] == 'done'
    assert worker_turns == [129, 130]
    assert seen_clients[0] is seen_clients[1]
    assert voice_client.worker_url(SimpleNamespace(realtime_tts_urls=['http://one', 'http://two']), 'call') in ('http://one', 'http://two')


def test_streaming_gateway_never_runs_sentiment_or_full_reply(client, monkeypatch):
    from apps.api import spoken_assistant

    class LLM:
        async def stream_spoken(self, *args, **kwargs):
            yield {"type": "clause", "text": "Hello.", "delivery": "warm"}
            yield {"type": "llm_done", "metrics": {}}

    async def pipeline(*args):
        yield {"type": "text", "text": "Hello."}
        yield {"type": "done"}

    async def cancel(*args):
        pass

    client.app.state.settings.realtime_tts_url = 'http://worker'
    client.app.state.providers.llm = LLM()
    monkeypatch.setattr(spoken_assistant, 'pipeline_events', pipeline)
    monkeypatch.setattr(spoken_assistant, 'cancel_worker', cancel)
    response = client.post('/v1/assistant/stream', json={'call_id': 'a', 'turn_id': 1, 'text': 'Hello', 'language_code': 'te-IN'})
    assert response.status_code == 200
    assert [json.loads(s)['type'] for s in response.text.splitlines()] == ['text', 'done']


async def test_cancelling_pipeline_closes_pending_llm_stream(monkeypatch):
    import services.spoken_pipeline as pipeline

    closed = asyncio.Event()
    entered = asyncio.Event()

    class LLM:
        async def stream_spoken(self, *args, **kwargs):
            try:
                entered.set()
                await asyncio.Event().wait()
                yield {}
            finally:
                closed.set()

    events = pipeline.pipeline_events(LLM(), SimpleNamespace(), 'question', 'te-IN', 'a', 'ns', 'call', 1, 'auto')
    await anext(events)
    waiting = asyncio.create_task(anext(events))
    await entered.wait()
    waiting.cancel()
    await asyncio.gather(waiting, return_exceptions=True)
    assert closed.is_set()


async def test_pool_interrupt_contacts_every_worker_even_when_one_fails(monkeypatch):
    import httpx

    from services.realtime_tts.client import interrupt

    observed = []

    async def post(self, url, **kwargs):
        observed.append(url)
        if 'one' in url:
            raise httpx.ConnectError('unavailable')
        return httpx.Response(200, json={}, request=httpx.Request('POST', url))

    monkeypatch.setattr(httpx.AsyncClient, 'post', post)
    settings = SimpleNamespace(realtime_tts_urls=['http://one', 'http://two'], realtime_tts_key='k'*32)
    with pytest.raises(HTTPException):
        await interrupt(settings, {'tenant_id': 'a', 'call_id': 'call', 'turn_id': 1})
    assert set(observed) == {'http://one/interrupt', 'http://two/interrupt'}


@pytest.mark.parametrize(('mood', 'expected'), [('auto', 'happy'), ('off', 'natural'), ('empathetic', 'empathetic')])
async def test_manual_delivery_and_off_override_model_hint(monkeypatch, mood, expected):
    import services.spoken_pipeline as pipeline
    observed = []

    class LLM:
        async def stream_spoken(self, *args, **kwargs):
            yield {'type': 'clause', 'text': 'Hello.', 'delivery': 'happy'}
            yield {'type': 'llm_done', 'metrics': {}}

    async def audio(settings, payload, **kwargs):
        observed.append(payload['delivery'])
        yield {'type': 'audio', 'duration_seconds': .1}

    monkeypatch.setattr(pipeline, 'stream_events', audio)
    events = [event async for event in pipeline.pipeline_events(LLM(), SimpleNamespace(), 'q', 'te-IN', 'a', 'n', 'call', 1, mood)]
    assert events[-1]['type'] == 'done'
    assert observed == [expected]


async def test_selected_female_voice_reaches_every_streamed_clause(monkeypatch):
    import services.spoken_pipeline as pipeline
    selected = []

    class LLM:
        async def stream_spoken(self, *args, **kwargs):
            yield {'type': 'clause', 'text': 'Hello తెలుగు.', 'delivery': 'calm'}
            yield {'type': 'clause', 'text': 'మీకు సహాయం చేస్తాను.', 'delivery': 'calm'}
            yield {'type': 'llm_done', 'metrics': {}}

    async def audio(settings, payload, **kwargs):
        selected.append(payload['voice'])
        yield {'type': 'audio', 'duration_seconds': .1}

    monkeypatch.setattr(pipeline, 'stream_events', audio)
    events = [e async for e in pipeline.pipeline_events(LLM(), SimpleNamespace(), 'q', 'te-IN', 'a', 'n', 'c', 1, 'auto', 'bhavana')]
    assert events[0]['voice_profile'] == 'bhavana-bilingual-v1'
    assert selected == ['bhavana', 'bhavana']
    assert events[-1]['type'] == 'done'

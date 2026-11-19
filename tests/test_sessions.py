import asyncio
import threading

import pytest
from conftest import activate, audio_fixture, enroll
from starlette.websockets import WebSocketDisconnect


def session(client):
    voice = activate(client, enroll(client))
    result = client.post("/v1/sessions", json={"voice_id": voice, "input_language": "te-IN"})
    assert result.status_code == 201, result.text
    return result.json()["id"], voice


def test_audio_turn_memory_and_close(client):
    sid, _ = session(client)
    result = client.post(f"/v1/sessions/{sid}/audio", data={"language_code": "te-IN"},
                         files={"file": ("turn.wav", audio_fixture(1), "audio/wav")})
    assert result.status_code == 200, result.text
    assert result.json()["detected_input_language"] == "te-IN"
    assert result.json()["reference_language"] == "te-IN"
    assert {"stt", "llm", "tts", "end_to_response_ready"} <= result.json()["timings_ms"].keys()
    assert client.post(f"/v1/sessions/{sid}/turn", headers={"Authorization": "Bearer other"},
        json={"text": "Hi", "language_code": "te-IN"}).status_code == 404
    assert client.delete(f"/v1/sessions/{sid}").status_code == 200
    assert client.post(f"/v1/sessions/{sid}/ticket").status_code == 410


def test_websocket_ticket_origin_and_replay(client):
    sid, _ = session(client)
    ticket = client.post(f"/v1/sessions/{sid}/ticket").json()["ticket"]
    url = f"/v1/sessions/{sid}/events?ticket={ticket}"
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(url, headers={"origin": "https://evil.invalid"}):
            pass
    with client.websocket_connect(url, headers={"origin": "http://127.0.0.1:5173"}) as ws:
        assert ws.receive_json()["event"] == "ready"
        ws.send_json({"text": "Hello", "language_code": "te-IN"})
        assert ws.receive_json()["event"] == "processing"
        assert ws.receive_json()["event"] == "turn_completed"
        ws.send_json({"event": "interrupt"})
        assert ws.receive_json()["event"] == "interrupted"
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(url, headers={"origin": "http://127.0.0.1:5173"}):
            pass


def test_cancellation_discards_in_flight_audio(client):
    sid, _ = session(client)
    base = client.app.state.providers.tts
    entered, release = threading.Event(), threading.Event()

    class SlowTTS:
        async def synthesize(self, *args):
            entered.set()
            await asyncio.to_thread(release.wait, 10)
            return await base.synthesize(*args)

    client.app.state.providers.tts = SlowTTS()
    responses = []
    thread = threading.Thread(target=lambda: responses.append(client.post(f"/v1/sessions/{sid}/turn",
        json={"text": "Hello", "language_code": "te-IN"})))
    thread.start()
    assert entered.wait(5)
    assert client.post(f"/v1/sessions/{sid}/interrupt").status_code == 200
    release.set()
    thread.join(10)
    assert not thread.is_alive()
    assert responses[0].status_code == 409


def test_session_quota_and_revocation(client):
    sid, voice = session(client)
    client.app.state.settings.max_sessions_per_tenant = 1
    assert client.post("/v1/sessions", json={"voice_id": voice}).status_code == 429
    client.post(f"/v1/voices/{voice}/revoke")
    assert client.post(f"/v1/sessions/{sid}/turn", json={"text": "Hi", "language_code": "te-IN"}).status_code == 410

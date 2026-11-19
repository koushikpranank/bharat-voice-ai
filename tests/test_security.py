import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor

from conftest import enroll


def test_rate_limits_fail_at_configured_budget(client):
    client.app.state.limiter.limit = 1
    client.app.state.limiter.buckets.clear()
    assert client.get("/v1/me").status_code == 200
    assert client.get("/v1/me").status_code == 429


def test_body_limit_before_decoding(client):
    # Content-Length preflight denies oversized bodies before multipart spooling.
    result = client.post("/v1/voices", content=b"{}", headers={"content-length": "99999999"})
    assert result.status_code == 413


def test_voice_admission_is_atomic(client):
    client.app.state.settings.max_voices_per_tenant = 1
    def create(index):
        return client.post("/v1/voices", json={"name": f"Voice {index}", "speaker_id": "speaker"}).status_code
    with ThreadPoolExecutor(max_workers=3) as pool:
        statuses = list(pool.map(create, range(3)))
    assert sorted(statuses) == [201, 429, 429]


def test_revocation_during_synthesis_discards_output(client):
    voice = enroll(client)
    base = client.app.state.providers.tts
    entered, release = threading.Event(), threading.Event()
    class SlowTTS:
        async def synthesize(self, *args):
            entered.set()
            await asyncio.to_thread(release.wait, 10)
            return await base.synthesize(*args)
    client.app.state.providers.tts = SlowTTS()
    results = []
    thread = threading.Thread(target=lambda: results.append(client.post(f"/v1/voices/{voice}/trials",
        json={"voice_id": voice, "language_code": "te-IN", "text": "Held-out sentence"})))
    thread.start()
    assert entered.wait(5)
    assert client.post(f"/v1/voices/{voice}/revoke").status_code == 200
    release.set()
    thread.join(10)
    assert not thread.is_alive()
    assert results[0].status_code == 403
    assert not list(client.app.state.settings.media_root.rglob("*.generated"))


def test_consent_verification_is_not_replayed(client):
    voice = enroll(client)
    result = client.post(f"/v1/voices/{voice}/consent/verify", headers={"Authorization": "Bearer review"},
                          json={"verification_note": "Repeat verification must not reset profile state."})
    assert result.status_code == 409

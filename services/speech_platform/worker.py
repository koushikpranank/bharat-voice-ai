import argparse
import io
import json
import time
from uuid import uuid4

import httpx
import soundfile as sf
from sqlalchemy import or_, select

from apps.api.db import SpeechRecord, make_database, tenant_write_lock
from apps.api.settings import Settings
from services.speech_platform.learning import analyze_call, engagement_proposal
from services.speech_platform.schema import VoiceProfile
from services.speech_platform.store import SAMPLE_TEXT, fingerprint, put, record, sample_id
from services.storage import MediaStore


class RetryJob(Exception):
    pass


def claim(factory):
    now = time.time()
    with factory() as db:
        tenant_write_lock(db, "__speech_background_jobs__")
        item = db.scalars(select(SpeechRecord).where(SpeechRecord.kind == "job",
             SpeechRecord.available_at <= now, or_(SpeechRecord.state == "queued",
             (SpeechRecord.state == "running") & (SpeechRecord.lease_until < now)))
             .order_by(SpeechRecord.created_at).limit(1)).first()
        if not item:
            return None
        token = uuid4().hex
        item.state = "running"
        item.lease_until = now + 180
        item.attempts += 1
        item.data = {**item.data, "lease_token": token}
        db.commit()
        return {"tenant": item.tenant_id, "id": item.id.split(":", 1)[1], "token": token,
                "type": item.data["type"], "target": item.data["target"]}


def credential(settings, tenant):
    for key, principal in settings.api_keys.items():
        if principal["tenant_id"] == tenant and principal["role"] in {"admin", "operator"}:
            return key
    raise RetryJob("No worker credential for this tenant")


def checked(response):
    if response.status_code in {429, 502, 503, 504}:
        raise RetryJob("Dependency is busy or unavailable")
    response.raise_for_status()
    return response


def process_next(factory, storage, settings, api_url, transport=None):
    job = claim(factory)
    if not job:
        return False
    result = {}
    failure = None
    try:
        with httpx.Client(base_url=api_url, headers={"Authorization": "Bearer " + credential(settings, job["tenant"])},
                          timeout=100, transport=transport) as client:
            if job["type"] == "sample":
                profile = VoiceProfile.model_validate(checked(client.get(f"/v1/profiles/{job['target']}")).json())
                if not profile.available:
                    raise RetryJob("Speaker is unavailable")
                response = checked(client.post("/v1/tts/standard", json={"profile_id": profile.id,
                    "text": SAMPLE_TEXT, "language_code": profile.locale,
                    "overrides": {"audio": {"output_format": "wav"}}}))
                if int(response.headers["x-profile-version"]) != profile.version:
                    raise RetryJob("Profile changed during sample preparation")
                info = sf.info(io.BytesIO(response.content))
                if info.samplerate != profile.audio.sample_rate or info.channels != 1 or not 0 < info.duration <= 60:
                    raise ValueError("Invalid sample audio")
                identity = sample_id(profile)
                key = f"{job['tenant']}/profile-samples/{identity}.wav"
                storage.put(key, response.content)
                result = {"sample_id": identity, "key": key, "version": profile.version}
            else:
                with factory() as db:
                    item = record(db, job["tenant"], "call", job["target"])
                    call_data = dict(item.data)
                payload = json.loads(storage.get(call_data["payload_key"]))
                if not payload["whisper_transcript"] and call_data["audio_key"]:
                    response = checked(client.post("/v1/stt/transcribe", data={"language_code": "te-IN"},
                        files={"file": ("call.wav", storage.get(call_data["audio_key"]), "audio/wav")}))
                    decoded = response.json()
                    if decoded.get("status") != "transcribed":
                        raise ValueError("The secondary recognizer found no speech")
                    payload["whisper_transcript"] = decoded["text"]
                    payload["whisper_origin"] = "local_faster_whisper"
                    storage.put(call_data["payload_key"], json.dumps(payload, ensure_ascii=False).encode())
                metrics, proposals = analyze_call(payload, payload["controls"])
                with factory() as db:
                    previous = db.scalars(select(SpeechRecord).where(SpeechRecord.tenant_id == job["tenant"],
                        SpeechRecord.kind == "call", SpeechRecord.state == "completed").limit(2000)).all()
                    cohort = [row.data["metrics"] for row in previous if row.data["profile_id"] == call_data["profile_id"]]
                engagement = engagement_proposal(cohort + [metrics], payload["controls"])
                if engagement:
                    proposals.append(engagement)
                result = {"metrics": metrics, "proposals": proposals, "profile_id": call_data["profile_id"],
                          "base_version": call_data["profile_version"]}
    except RetryJob as error:
        failure = ("retry", str(error))
    except (httpx.HTTPError, ValueError, KeyError, OSError, RuntimeError):
        failure = ("failed", "Background analysis or sample preparation failed")
    with factory() as db:
        tenant_write_lock(db, job["tenant"])
        item = record(db, job["tenant"], "job", job["id"])
        if item.state != "running" or item.data.get("lease_token") != job["token"]:
            return True
        if failure:
            item.state = "queued" if failure[0] == "retry" and item.attempts < 8 else "failed"
            item.available_at = time.time() + min(60, 2 ** item.attempts)
            item.data = {**item.data, "error": failure[1]}
            if job["type"] == "learning" and item.state == "failed":
                record(db, job["tenant"], "call", job["target"]).state = "failed"
        else:
            if job["type"] == "sample":
                if not record(db, job["tenant"], "sample", result["sample_id"]):
                    put(db, job["tenant"], "sample", result["sample_id"], result)
                current = record(db, job["tenant"], "profile", job["target"])
                if current and current.state != "deleted" and current.version != result["version"]:
                    item.state = "queued"
                    item.available_at = time.time() + 1
                    item.lease_until = 0
                    db.commit()
                    return True
            else:
                call = record(db, job["tenant"], "call", job["target"])
                call.data = {**call.data, "metrics": result["metrics"]}
                call.state = "completed"
                for proposal in result["proposals"]:
                    identity = fingerprint({"call": job["target"], "proposal": proposal})
                    if not record(db, job["tenant"], "suggestion", identity):
                        put(db, job["tenant"], "suggestion", identity,
                            {**proposal, "profile_id": result["profile_id"], "base_version": result["base_version"],
                             "call_id": job["target"], "automatic_application": False}, state="pending")
            item.state = "completed"
        item.lease_until = 0
        db.commit()
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", default="http://127.0.0.1:8200")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    settings = Settings()
    engine, factory = make_database(settings.database_url)
    storage = MediaStore(settings)
    try:
        while True:
            worked = process_next(factory, storage, settings, args.api_url)
            if args.once:
                break
            if not worked:
                time.sleep(.5)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()

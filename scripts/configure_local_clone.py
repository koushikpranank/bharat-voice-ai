"""Prepare a private local worker key; connect only after checking its pinned health response."""
import argparse
import re
import secrets
from pathlib import Path

import httpx

from apps.api.settings import Settings
from services.f5_worker.model import REVISION


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--connect", action="store_true")
    args = parser.parse_args()
    env = Path(__file__).resolve().parents[1]/".env"
    settings = Settings()
    if not env.is_file():
        raise SystemExit("Bootstrap the studio first")
    key = settings.tts_worker_key or secrets.token_urlsafe(48)
    updates = {"TTS_WORKER_KEY":key}
    if args.connect:
        response = httpx.get("http://127.0.0.1:8001/healthz", headers={"Authorization":"Bearer "+key}, timeout=10)
        response.raise_for_status()
        health = response.json()
        if health.get("revision") != REVISION or health.get("ready") is not True:
            raise SystemExit("The pinned local reference-voice worker is not ready")
        updates.update(TTS_WORKER_URL="http://127.0.0.1:8001", TTS_WORKER_BACKEND="f5_openbible_telugu")
    text = env.read_text(encoding="utf-8")
    for name,value in updates.items():
        line = f"{name}={value}"
        text = re.sub(rf"(?m)^{name}=.*$",line,text) if re.search(rf"(?m)^{name}=",text) else text.rstrip()+"\n"+line+"\n"
    env.write_text(text,encoding="utf-8")
    print("Local reference worker connected; restart the API. Voice identity remains unvalidated." if args.connect
          else "Private worker key prepared in the ignored .env file. Start the worker before connecting.")


if __name__ == "__main__":
    main()

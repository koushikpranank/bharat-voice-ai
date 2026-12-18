import httpx
from fastapi import HTTPException

from services.speech_types import Speech
from services.standard_voice.pronunciation import apply_pronunciations


class RemotePiperVoice:
    remote = True

    def __init__(self, settings, local):
        self.settings = settings
        self.path, self.voice_name, self.label = local.path, local.voice_name, local.label
        self.configured = local.configured

    async def synthesize(self, text, language, *, delivery="natural", pace=1, tone="original",
                         pause_ms=None, pronunciations=()):
        if language != "te-IN":
            raise HTTPException(422, "Select Telugu for this voice")
        payload = {"text": apply_pronunciations(text, pronunciations), "voice": self.voice_name.lower(),
                   "delivery": delivery, "pace": pace, "tone": tone, "pause_ms": pause_ms}
        try:
            async with httpx.AsyncClient(timeout=40) as client:
                response = await client.post(self.settings.piper_service_url.rstrip("/") + "/synthesize",
                    json=payload, headers={"Authorization": "Bearer " + self.settings.piper_service_key})
            if response.status_code == 429:
                raise HTTPException(429, "Piper worker is busy", headers={"Retry-After": "1"})
            response.raise_for_status()
            return Speech(response.content, int(response.headers["x-sample-rate"]), response.headers["x-model-version"])
        except (httpx.HTTPError, ValueError, KeyError):
            raise HTTPException(503, "Dedicated Piper worker is unavailable") from None

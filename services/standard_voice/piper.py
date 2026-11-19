import asyncio
import importlib.util
import io
import wave
from pathlib import Path

from fastapi import HTTPException

from services.providers import Speech


class StandardTeluguVoice:
    label = "Padmavathi · Telugu"

    def __init__(self, settings):
        self.path = Path(settings.standard_voice_model_path) if settings.standard_voice_model_path else None
        self.voice = None
        self.lock = asyncio.Lock()

    @property
    def configured(self):
        return bool(self.path and self.path.is_file() and Path(str(self.path) + ".json").is_file()
                    and importlib.util.find_spec("piper"))

    async def synthesize(self, text, language):
        if language != "te-IN":
            raise HTTPException(422, "The standard voice supports Telugu. Select Telugu or use a configured cloned voice.")
        if not text.strip():
            raise HTTPException(422, "Enter Telugu text to speak")
        async with self.lock:
            return await asyncio.to_thread(self._synthesize, text.strip())

    def _synthesize(self, text):
        if not self.configured:
            raise HTTPException(503, "Standard Telugu voice is not installed. Run scripts/setup_standard_voice.py, then restart the API.")
        try:
            if self.voice is None:
                from piper import PiperVoice
                self.voice = PiperVoice.load(str(self.path), use_cuda=False)
            output = io.BytesIO()
            with wave.open(output, "wb") as target:
                self.voice.synthesize_wav(text, target)
            raw = output.getvalue()
            with wave.open(io.BytesIO(raw), "rb") as audio:
                if audio.getnframes() == 0 or audio.getsampwidth() != 2:
                    raise ValueError("Empty or invalid generated audio")
                rate = audio.getframerate()
            if len(raw) > 32 * 1024 * 1024:
                raise ValueError("Generated audio exceeds output limit")
            return Speech(raw, rate, "piper/te_IN-padmavathi-medium@7a6c333ec560f0e688371adc2fbb7bbe105028c6")
        except (ImportError, OSError, RuntimeError, ValueError, wave.Error):
            raise HTTPException(503, "Local Telugu speech failed. Check the installed Piper runtime and model files.") from None

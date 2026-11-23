from pathlib import Path

import numpy as np
import pytest

from services.bilingual_voice import model
from services.bilingual_voice.model import BilingualVoice


async def test_one_bilingual_speaker_receives_unchanged_mixed_text(monkeypatch):
    calls = []

    class Runtime:
        def say(self, text, **options):
            calls.append((text, options))
            return (.1 * np.sin(2 * np.pi * 220 * np.arange(24000) / 24000)).astype(np.float32)

    monkeypatch.setattr(model, "load_model", lambda _: Runtime())
    voice = BilingualVoice(Path("/unused/test-model"), "Srinivas")
    text = "Finally మనం గెలిచాం! Are you serious?"
    speech = await voice.synthesize(text, "te-IN", delivery="happy", pace=1.0)
    assert calls == [(text, {"voice": "Srinivas", "seed": 1729, "pause": .18})]
    assert speech.sample_rate == 24000
    assert "/Srinivas/happy" in speech.model_version


async def test_bilingual_runtime_failure_is_reported_without_switching_speakers(monkeypatch):
    from fastapi import HTTPException

    def unavailable(_):
        raise OSError("Missing checkpoint")

    monkeypatch.setattr(model, "load_model", unavailable)
    with pytest.raises(HTTPException) as error:
        await BilingualVoice("/unused/test-model", "Bhavana").synthesize("Hello తెలుగు", "te-IN")
    assert error.value.status_code == 503

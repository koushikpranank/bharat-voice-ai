from dataclasses import dataclass
from typing import Protocol



@dataclass
class Transcript:
    text: str
    language_code: str
    confidence: float


@dataclass
class Speech:
    audio: bytes
    sample_rate: int
    model_version: str


class STT(Protocol):
    async def transcribe(self, audio: bytes, language: str | None) -> Transcript: ...


class LLM(Protocol):
    async def respond(self, text: str, language: str, history: list, tenant_id: str) -> str: ...


class TTS(Protocol):
    async def synthesize(self, text: str, language: str, reference: bytes, transcript: str) -> Speech: ...



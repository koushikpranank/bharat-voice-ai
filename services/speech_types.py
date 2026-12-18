"""Audio result shared by model workers without importing STT or LLM providers."""
from dataclasses import dataclass


@dataclass
class Speech:
    audio: bytes
    sample_rate: int
    model_version: str

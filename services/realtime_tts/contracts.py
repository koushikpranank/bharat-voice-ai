"""Worker contracts. Tenant identity is supplied by the trusted gateway."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TurnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tenant_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    call_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    turn_id: int = Field(ge=1, le=2**53-1)
    text: str = Field(min_length=1, max_length=4000)
    delivery: str = Field(default="calm", max_length=30)
    voice: Literal["srinivas", "bhavana", "promotion_reference"] = "srinivas"
    phrase_mode: Literal["conversation", "reading"] = "conversation"
    previous_quiet_seconds: float | None = Field(default=None, ge=0, le=30)
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1, strict=True)
    pause_ms: int | None = Field(default=None, ge=60, le=500)
    sentence_gap_ms: int | None = Field(default=None, ge=60, le=500)


class InterruptRequest(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    call_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    turn_id: int = Field(ge=1, le=2**53-1)

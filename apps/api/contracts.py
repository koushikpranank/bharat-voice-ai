from typing import Literal

from pydantic import BaseModel, Field

from services.language import Locale, Style
from services.sentiment import Mood
from services.speech_platform.schema import ProfileOverrides
from services.standard_voice.phonetic_hints import InputPronunciation
from services.standard_voice.tuning import SpeechTuning


class VoiceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    speaker_id: str = Field(min_length=1, max_length=100)


class ConsentCreate(BaseModel):
    version: str = Field(pattern=r"^consent-v1$")
    scope: str = Field(min_length=20, max_length=2000)
    evidence: str = Field(min_length=20, max_length=4000)
    speaker_attested: bool


class ConsentReview(BaseModel):
    verification_note: str = Field(min_length=20, max_length=2000)


class SynthesisRequest(BaseModel):
    voice_id: str
    text: str = Field(min_length=1, max_length=1200)
    language_code: Locale
    style: Style = "neutral"
    reference_language: Locale | None = None
    experimental_cross_language: bool = False
    mood: Mood = "off"
    pace: float = Field(default=1.35, ge=.8, le=1.5, allow_inf_nan=False)


class StandardSpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1200)
    language_code: Locale = "te-IN"
    profile_id: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")
    profile_version: int | None = Field(default=None, ge=1)
    overrides: ProfileOverrides | None = None
    phone_preview: bool = False
    stream: bool = False
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1, strict=True)
    delivery: Literal["calm", "natural"] = "calm"
    mood: Mood = "off"
    voice: Literal["venkatesh", "padmavathi", "bhavana", "srinivas", "promotion_reference"] | None = None
    tuning: SpeechTuning | None = None
    pronunciations: list[InputPronunciation] = Field(default_factory=list, max_length=24)
    pace: float | None = Field(default=None, ge=.8, le=1.5, allow_inf_nan=False)
    tone: Literal["deep_clear", "original"] = "deep_clear"
    reading_mode: Literal["conversation", "promotional"] = "conversation"
    preset_id: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")


class PronunciationPreviewRequest(BaseModel):
    pronunciations: list[InputPronunciation] = Field(default_factory=list, max_length=24)


class SentimentRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1200)
    language_code: Locale


class TrialReview(BaseModel):
    naturalness: float = Field(ge=1, le=5)
    identity_approved: bool
    pronunciation_approved: bool


class SessionCreate(BaseModel):
    voice_id: str
    input_language: Locale | None = None
    output_language: Locale | None = None


class TextTurn(BaseModel):
    spoken_reply: bool = False
    text: str = Field(min_length=1, max_length=1200)
    language_code: Locale
    mood: Mood = "off"


class VoiceUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class InternalPermission(BaseModel):
    speaker_authorized: bool

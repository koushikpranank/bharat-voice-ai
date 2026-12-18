from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from services.standard_voice.phonetic_hints import InputPronunciation


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_default=True)


class Prosody(StrictModel):
    pitch: float = Field(default=0, ge=-4, le=4, allow_inf_nan=False)
    pace: float = Field(default=1, ge=.8, le=1.5, allow_inf_nan=False)
    volume: float = Field(default=0, ge=-12, le=6, allow_inf_nan=False)


class Pacing(StrictModel):
    pause_ms: int | None = Field(default=None, ge=60, le=500)
    sentence_gap_ms: int | None = Field(default=None, ge=60, le=500)
    breath_fillers: int = Field(default=0, ge=0, le=2)


class Style(StrictModel):
    tone: Literal["original", "deep_clear", "sweet_call"] = "original"
    warmth: float = Field(default=0, ge=-6, le=6, allow_inf_nan=False)
    emphasis: float = Field(default=0, ge=-6, le=6, allow_inf_nan=False)
    brightness: float = Field(default=0, ge=-6, le=6, allow_inf_nan=False)
    compression: int = Field(default=0, ge=0, le=100)


class AudioFormat(StrictModel):
    sample_rate: Literal[8000, 16000, 24000] = 24000
    output_format: Literal["wav", "pcm_s16le"] = "wav"


class Controls(StrictModel):
    prosody: Prosody = Field(default_factory=Prosody)
    pacing: Pacing = Field(default_factory=Pacing)
    style: Style = Field(default_factory=Style)
    audio: AudioFormat = Field(default_factory=AudioFormat)
    pronunciation_rules: list[InputPronunciation] = Field(default_factory=list, max_length=24)
    vocabulary_overrides: dict[str, str] = Field(default_factory=dict, max_length=24)

    @model_validator(mode="after")
    def validate_vocabulary(self):
        self.vocabulary_overrides = {word: InputPronunciation(word=word, say_as=value).say_as
                                     for word, value in self.vocabulary_overrides.items()}
        if len(set(self.vocabulary_overrides) | {p.word for p in self.pronunciation_rules}) > 24:
            raise ValueError("Use at most 24 combined pronunciation and vocabulary rules")
        return self


class VoiceProfile(Controls):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")
    name: str = Field(min_length=1, max_length=100)
    display_name: str = Field(min_length=1, max_length=100)
    is_custom: bool = False
    locale: Literal["te-IN"] = "te-IN"
    engine: Literal["piper", "hima"]
    model_version: str
    use_case: Literal["call_agent", "promotional", "narration", "general"] = "general"
    sample_audio_url: str = ""
    version: int = Field(default=1, ge=1)
    source_voice: Literal["venkatesh", "padmavathi", "bhavana", "srinivas", "promotion_reference"]
    source_preset_id: str | None = None
    speaker_sha256: str | None = None
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1, strict=True)
    emotions: Literal["off"] = "off"
    available: bool = True
    is_default: bool = False
    sample_ready: bool = False
    call_demo_seconds: float | None = None


class ProfileCreate(Controls):
    source_profile_id: str
    name: str = Field(min_length=1, max_length=100)
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    use_case: Literal["call_agent", "promotional", "narration", "general"] | None = None


class ProfileUpdate(Controls):
    expected_version: int = Field(ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    use_case: Literal["call_agent", "promotional", "narration", "general"] | None = None


class ProfileOverrides(Controls):
    pass


def merge_controls(base, patch):
    result = dict(base)
    for key, value in patch.items():
        if key in {"prosody", "pacing", "style", "audio"} and isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = {**result[key], **value}
        else:
            result[key] = value
    return result


class Segment(StrictModel):
    speaker: Literal["caller", "agent"]
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)
    text: str = Field(default="", max_length=8000)

    @model_validator(mode="after")
    def chronological(self):
        if self.end <= self.start:
            raise ValueError("Segment end must follow its start")
        return self


class CallIngest(StrictModel):
    call_id: str = Field(min_length=1, max_length=100)
    profile_id: str
    profile_version: int = Field(ge=1)
    live_transcript: str = Field(default="", max_length=60000)
    whisper_transcript: str = Field(default="", max_length=60000)
    audio_base64: str | None = Field(default=None, max_length=25000000)
    call_duration: float = Field(gt=0, le=7200, allow_inf_nan=False)
    outcome: Literal["answered", "callback", "opt_out", "completed", "no_answer"]
    hangup_timestamp: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    segments: list[Segment] = Field(default_factory=list, max_length=2000)
    effective_overrides: ProfileOverrides | None = None

    @model_validator(mode="after")
    def bounded_timing(self):
        if not self.live_transcript and not self.whisper_transcript and not self.audio_base64:
            raise ValueError("Include audio or a transcript")
        if any(s.end > self.call_duration for s in self.segments):
            raise ValueError("Segments exceed the call duration")
        if self.hangup_timestamp is not None and self.hangup_timestamp > self.call_duration:
            raise ValueError("Hangup timestamp exceeds call duration")
        return self


class LearningApply(StrictModel):
    suggestion_id: str
    action: Literal["approve", "reject", "rollback"] = "approve"
    expected_version: int = Field(ge=1)

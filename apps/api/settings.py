from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    environment: str = "development"
    workflow_mode: Literal["internal", "reviewed"] = "internal"
    database_url: str = "sqlite:///./data/bharat.db"
    media_root: Path = Path("data/media")
    media_key: str = ""
    api_keys: dict[str, dict[str, str]] = {}
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    storage_backend: str = "local"
    s3_endpoint: str | None = None
    s3_bucket: str = "bharat-private"
    redis_url: str | None = None
    rate_limit_per_minute: int = 120
    max_upload_bytes: int = 20 * 1024 * 1024
    max_voices_per_tenant: int = 20
    max_sessions_per_tenant: int = 5
    session_ttl_seconds: int = 3600
    media_ttl_seconds: int = 3600
    stt_backend: str = "unavailable"
    whisper_model_path: str = ""
    whisper_cpu_threads: int = Field(default=0, ge=0)
    whisper_min_encoder_seconds: float = Field(default=0, ge=0, le=30)
    whisper_spoken_profile: Literal["legacy", "balanced", "accuracy"] = "legacy"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_cpu_only: bool = False
    ollama_model: str = ""
    ollama_expected_digest: str = ""
    sentiment_timeout_seconds: int = Field(default=30, ge=1, le=60)
    ollama_context_tokens: int = Field(default=4096, ge=2048, le=32768)
    spoken_llm_cpu_threads: int = Field(default=4, ge=1, le=64)
    tts_worker_url: str = ""
    tts_worker_key: str = ""
    tts_worker_backend: Literal["indicf5", "maya2_native", "f5_openbible_telugu"] = "indicf5"
    tts_worker_device: Literal["auto", "cuda", "mps", "cpu"] = "auto"
    enable_experimental_cross_language: bool = False
    research_root: Path = Path("data/research")
    research_tenant_id: str = "local"
    research_artifact_path: str = ""
    bilingual_voice_model_path: str = ""
    realtime_tts_url: str = ""
    realtime_tts_key: str = ""
    realtime_tts_urls: list[str] = []
    piper_service_url: str = ""
    piper_service_key: str = ""
    piper_max_resident_voices: int = Field(default=1, ge=1, le=2)
    profile_cache_bytes: int = Field(default=8 * 1024 * 1024, ge=65536, le=64 * 1024 * 1024)
    profile_cache_ttl: int = Field(default=600, ge=1, le=3600)
    profile_max_inflight: int = Field(default=2, ge=1, le=8)
    prepare_profile_samples: bool = True
    stt_service_url: str = ""
    stt_service_key: str = ""
    stt_decode_profile: Literal["legacy", "balanced", "accuracy"] = "balanced"
    stt_min_encoder_seconds: float = Field(default=30, ge=0, le=30)
    standard_voice_model_path: str = str(Path(__file__).resolve().parents[2] / "data/models/piper-te/te_IN-padmavathi-medium.onnx")
    standard_male_voice_model_path: str = str(Path(__file__).resolve().parents[2] / "data/models/piper-te/te_IN-venkatesh-medium.onnx")
    standard_female_voice_model_path: str = str(Path(__file__).resolve().parents[2] / "data/models/piper-te/te_IN-padmavathi-medium.onnx")
    model_timeout_seconds: int = 180
    analysis_backend: str = "basic"

    def validate_runtime(self):
        if not self.media_key or not self.api_keys:
            raise RuntimeError("Run scripts/bootstrap.py to create local credentials and media encryption key.")
        import re
        for token, principal in self.api_keys.items():
            if not token or set(principal) != {"tenant_id", "actor_id", "role"}:
                raise RuntimeError("API credential entries require tenant_id, actor_id and role")
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", principal["tenant_id"]):
                raise RuntimeError("Tenant identifiers must be safe storage namespace identifiers")
            if principal["role"] not in {"admin", "enroller", "reviewer", "operator", "tts"}:
                raise RuntimeError("Invalid credential role")
        if self.environment == "production":
            if any(len(token) < 32 for token in self.api_keys):
                raise RuntimeError("Production credentials require at least 32 characters")
            if not self.database_url.startswith("postgresql"):
                raise RuntimeError("Production requires PostgreSQL.")
            if not self.redis_url or self.storage_backend != "s3":
                raise RuntimeError("Production requires Redis and private S3 storage.")
            if any(not x.startswith("https://") for x in self.cors_origins):
                raise RuntimeError("Production browser origins require HTTPS.")


@lru_cache
def get_settings():
    return Settings()

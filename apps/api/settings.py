from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    environment: str = "development"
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
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = ""
    tts_worker_url: str = ""
    tts_worker_key: str = ""
    model_timeout_seconds: int = 180
    analysis_backend: str = "basic"

    def validate_runtime(self):
        if not self.media_key or not self.api_keys:
            raise RuntimeError("Run scripts/bootstrap.py to create local credentials and media encryption key.")
        if self.environment == "production":
            if not self.database_url.startswith("postgresql"):
                raise RuntimeError("Production requires PostgreSQL.")
            if not self.redis_url or self.storage_backend != "s3":
                raise RuntimeError("Production requires Redis and private S3 storage.")
            if any(not x.startswith("https://") for x in self.cors_origins):
                raise RuntimeError("Production browser origins require HTTPS.")


@lru_cache
def get_settings():
    return Settings()

"""Backend-only environment configuration."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True
    )
    review_signing_key: SecretStr = SecretStr("")
    llm_base_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = ""
    llm_fallback_model: str = ""
    llm_timeout_seconds: float = Field(default=30, gt=0, le=300)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    max_request_body_bytes: int = Field(default=262_144, ge=16_384, le=1_048_576)
    rate_limit_requests: int = Field(default=15, ge=0, le=1000)
    rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    max_concurrent_analyses: int = Field(default=4, ge=1, le=64)

    @field_validator("review_signing_key")
    @classmethod
    def validate_signing_key(cls, value: SecretStr) -> SecretStr:
        key = value.get_secret_value()
        if key and len(key.strip().encode()) < 32:
            raise ValueError("Use at least 32 bytes for the review key")
        return value

    @field_validator("llm_base_url")
    @classmethod
    def normalize_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        if value:
            parsed = urlsplit(value)
            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.port == 0
                or "@" in parsed.netloc
                or "?" in value
                or "#" in value
                or "*" in parsed.netloc
                or "\\" in value
                or any(c.isspace() for c in value)
            ):
                raise ValueError(
                    "LLM_BASE_URL must be an HTTP(S) API root without credentials, query or fragment"
                )
        return value

    @field_validator("cors_origins")
    @classmethod
    def validate_origins(cls, value: str) -> str:
        for entry in value.split(","):
            origin = entry.strip()
            if origin and (cls.normalize_url(origin) != origin or urlsplit(origin).path):
                raise ValueError("Expected exact HTTP(S) origins without paths")
        return value

    @property
    def provider_configured(self) -> bool:
        return bool(
            self.llm_base_url and self.llm_api_key.get_secret_value().strip() and self.llm_model.strip()
        )

    @property
    def fallback_model(self) -> str | None:
        candidate = self.llm_fallback_model.strip()
        primary = self.llm_model.strip()
        if candidate and candidate != primary:
            return candidate
        return None

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()

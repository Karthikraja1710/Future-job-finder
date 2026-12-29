"""Application configuration powered by pydantic-settings."""

from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central environment-based application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    app_name: str = "AI-Powered Future Employment and Industry Trend Prediction System"
    app_version: str = "1.0.0"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"

    # Security
    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    cors_origins: str = "http://127.0.0.1:8000,http://localhost:8000"
    max_upload_size_mb: int = 25
    rate_limit_requests_per_minute: int = 120

    # Admin bootstrap (dev opt-in only)
    seed_admin: bool = False
    admin_email: str = "admin@example.com"
    admin_password: str = ""

    # Database
    database_url: str = "sqlite:///./data/employment_intelligence.db"

    # Storage paths
    data_dir: Path = Path("./data")
    artifacts_dir: Path = Path("./artifacts")
    enable_synthetic_demo_banner: bool = True

    # Optional external API keys
    bls_api_key: str = ""
    ogd_india_api_key: str = ""

    # Conversational AI
    llm_provider: Literal["fallback", "ollama", "external"] = "fallback"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    external_llm_base_url: str = "https://api.openai.com/v1"
    external_llm_api_key: str = ""
    external_llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: int = 25

    # Scheduler (single-worker local dev; keep false on multi-worker production APIs)
    enable_scheduler: bool = False
    scheduler_interval_hours: int = Field(default=24, ge=1, le=720)

    @field_validator("secret_key")
    @classmethod
    def validate_secret_key(cls, v: str) -> str:
        if not v or v.startswith("CHANGE_ME"):
            return secrets.token_urlsafe(48)
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    def ensure_directories(self) -> None:
        """Create required runtime directories if they do not exist."""
        for subdir in ("raw", "processed", "sample", "metadata"):
            (self.data_dir / subdir).mkdir(parents=True, exist_ok=True)
        for subdir in ("models", "metrics", "reports"):
            (self.artifacts_dir / subdir).mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    """Return cached singleton settings instance."""
    settings = Settings()
    settings.ensure_directories()
    return settings

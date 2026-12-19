from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BASE_DIR.parent


class Settings(BaseSettings):
    """Application settings loaded strictly from environment variables / .env files."""

    model_config = SettingsConfigDict(
        # Later entries override earlier ones in pydantic-settings, so backend/.env takes precedence over root .env
        env_file=(str(ROOT_DIR / ".env"), str(BASE_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    APP_NAME: str = "BARBARIK AI"
    APP_TAGLINE: str = "From Imagination to Engineering Reality."
    APP_VERSION: str = "0.1.0"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    # Security
    SECRET_KEY: str = Field(
        default="dev-only-ephemeral-secret-change-in-production-barbarik-ai-2026",
        min_length=32,
    )
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    JWT_ALGORITHM: str = "HS256"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    CORS_ORIGIN_REGEX: str = ""

    # Database (PostgreSQL primary; SQLite supported for local fallback when PostgreSQL is unavailable)
    DATABASE_URL: str = (
        "postgresql+psycopg://barbarik:barbarik_dev_password@localhost:5432/barbarik_ai"
    )
    SQL_ECHO: bool = False

    # Storage
    STORAGE_BACKEND: str = "local"
    STORAGE_LOCAL_ROOT: str = str(BASE_DIR / "storage")
    MAX_UPLOAD_SIZE_MB: int = 50

    # Modular AI Provider settings (secrets live ONLY in env vars)
    AI_PROVIDER: str = "none"
    AI_MODEL: str = ""
    AI_TIMEOUT_SECONDS: float = 60.0
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    OLLAMA_BASE_URL: str = "http://localhost:11434"

    # Optional SMS provider for phone password reset (none | twilio)
    SMS_PROVIDER: str = "none"
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_FROM_NUMBER: str = ""

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def normalize_cors(cls, v: object) -> str:
        if isinstance(v, list):
            return ",".join(str(item).strip() for item in v)
        return str(v or "")

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def resolve_relative_sqlite(cls, v: object) -> str:
        raw = str(v or "").strip()
        if raw.startswith("sqlite:///./"):
            rel = raw.replace("sqlite:///./", "", 1)
            return f"sqlite:///{(BASE_DIR / rel).as_posix()}"
        if raw.startswith("postgres://"):
            return "postgresql+psycopg://" + raw[len("postgres://"):]
        if raw.startswith("postgresql://"):
            return "postgresql+psycopg://" + raw[len("postgresql://"):]
        return raw

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def database_dialect(self) -> str:
        return self.DATABASE_URL.split(":", 1)[0].split("+", 1)[0].lower()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

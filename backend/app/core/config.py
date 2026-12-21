from pydantic_settings import BaseSettings
from pydantic import Field
from typing import List
from pathlib import Path
import os


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _resolve_path(value: str) -> str:
    path = Path(value)
    if path.is_absolute():
        return str(path)
    return str(_repo_root() / path)


DEFAULT_JWT_SECRET = "change-me-in-production"


class Settings(BaseSettings):
    database_url: str = Field(default="postgresql+asyncpg://postgres:postgres@localhost:5432/learnpulse")
    groq_api_key: str = Field(default="")
    groq_model: str = Field(default="openai/gpt-oss-120b")
    cors_origins: List[str] = Field(default=["*"])
    jwt_secret_key: str = Field(default=DEFAULT_JWT_SECRET)
    jwt_algorithm: str = Field(default="HS256")
    jwt_expire_minutes: int = Field(default=60 * 24 * 7)  # 7 days
    google_client_id: str = Field(default="")  # for server-side ID token validation
    # Path to a Google Cloud service account JSON used for Text-to-Speech.
    # Keep this file out of git (see .gitignore).
    google_tts_key_path: str = Field(default="backend/secrets/google-tts-service-account.json")
    database_ssl: bool = Field(default=False)  # set True for Neon / Cloud SQL

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
settings.google_tts_key_path = _resolve_path(settings.google_tts_key_path)

# Back-compat: if the repo default doesn't exist and the user didn't configure
# GOOGLE_TTS_KEY_PATH, fall back to the old local filename (kept out of git).
if not os.getenv("GOOGLE_TTS_KEY_PATH"):
    repo = _repo_root()
    default_path = repo / "backend/secrets/google-tts-service-account.json"
    legacy_path = repo / "backend/secrets/learn-pulse-494314-6784d7d6e9a5.json"
    if not default_path.exists() and legacy_path.exists():
        settings.google_tts_key_path = str(legacy_path)

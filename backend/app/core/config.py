"""
Application settings loaded from environment variables.

Values can be set in a `.env` file (see `.env.example`) or exported in your shell.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central place for backend configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "NEXORA Product Intelligence API"
    app_version: str = "0.1.0"
    debug: bool = False

    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_database: str = "nexora"

    max_upload_size_bytes: int = 250 * 1024 * 1024
    ingestion_preview_rows: int = 5

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.0-flash"


settings = Settings()

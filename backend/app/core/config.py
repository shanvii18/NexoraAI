"""
Application settings loaded from environment variables.

Values can be set in a `.env` file (see `.env.example`) or exported in your shell.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_CORS_ORIGINS = (
    "http://localhost:8080,http://127.0.0.1:8080,"
    "http://localhost:8081,http://127.0.0.1:8081,"
    "http://localhost:5173,http://127.0.0.1:5173,"
    "https://nexora-ai-opal-tau.vercel.app"
)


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

    # Comma-separated list so it is easy to set on Render/Vercel dashboards.
    cors_origins: str = DEFAULT_CORS_ORIGINS

    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_database: str = "nexora"

    max_upload_size_bytes: int = 25 * 1024 * 1024
    ingestion_preview_rows: int = 5

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.0-flash"

    # Reliability knobs for the Gemini extraction call.
    gemini_max_retries: int = 3
    gemini_retry_backoff_s: float = 1.0
    gemini_request_timeout_s: int = 120

    @property
    def cors_origin_list(self) -> list[str]:
        """Return CORS origins as a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()

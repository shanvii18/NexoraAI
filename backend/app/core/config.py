"""
Application settings loaded from environment variables.

Values can be set in a `.env` file (see `.env.example`) or exported in your shell.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/.env, wherever the process is started from (repo root, backend/, eval/).
BACKEND_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

DEFAULT_CORS_ORIGINS = (
    "http://localhost:8080,http://127.0.0.1:8080,"
    "http://localhost:8081,http://127.0.0.1:8081,"
    "http://localhost:5173,http://127.0.0.1:5173,"
    "https://nexora-ai-opal-tau.vercel.app"
)


class Settings(BaseSettings):
    """Central place for backend configuration."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_ENV_FILE,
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
    # gemini-2.0-flash was retired by Google (404). Flash-Lite has the most
    # generous free-tier quota and handles schema-constrained JSON well.
    gemini_model: str = "gemini-3.5-flash-lite"
    # Tried in order when the primary model is retired (404) or keeps failing.
    gemini_fallback_models: str = "gemini-flash-lite-latest,gemini-3.5-flash"

    # Reliability knobs for the Gemini extraction call (per model).
    gemini_max_retries: int = 3
    gemini_retry_backoff_s: float = 2.0
    gemini_request_timeout_s: int = 120

    # How many rows are extracted at the same time. Keep low on free tiers
    # (requests-per-minute limits); 429s are retried with backoff anyway.
    pipeline_concurrency: int = 4
    # Guard for the public demo: each row is one LLM call.
    max_rows_per_run: int = 200

    # "Ask your catalogue" (RAG). gemini-embedding-001 is on the free tier;
    # 768 dimensions is Google's recommended smaller size (Matryoshka truncation).
    gemini_embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768
    rag_top_k: int = 6
    rag_max_products: int = 2000

    # Optional LangSmith tracing (free Developer plan). Off unless both are set.
    langsmith_tracing: bool = False
    langsmith_api_key: str | None = None
    langsmith_project: str = "nexora"

    @property
    def gemini_model_chain(self) -> list[str]:
        """Primary model followed by de-duplicated fallbacks."""
        chain = [self.gemini_model] + [
            m.strip() for m in self.gemini_fallback_models.split(",") if m.strip()
        ]
        return list(dict.fromkeys(chain))

    @property
    def cors_origin_list(self) -> list[str]:
        """Return CORS origins as a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()

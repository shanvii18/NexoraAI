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
    gemini_request_timeout_s: int = 60

    # Backup LLM (free Groq tier, OpenAI-compatible): used only when Gemini fails
    # or its quota runs out. Off unless GROQ_API_KEY is set.
    groq_api_key: str | None = None
    groq_models: str = "llama-3.3-70b-versatile,llama-3.1-8b-instant"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_request_timeout_s: int = 30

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

    # Authentication. Off by default so local use and tests need no setup;
    # with it on, running enrichment and reviewing need a reviewer login.
    auth_enabled: bool = False
    jwt_secret: str | None = None  # >= 32 chars when auth is on; never commit it
    jwt_expiry_minutes: int = 60
    admin_email: str | None = None
    admin_password: str | None = None
    # Optional public reviewer account for the hosted demo (shown on the login page).
    demo_email: str | None = None
    demo_password: str | None = None
    # Self sign-up from the login page. New accounts get signup_role; the demo
    # reviewer login is already public, so "reviewer" opens nothing new there.
    allow_signup: bool = True
    signup_role: str = "reviewer"
    # "Forgot password?" emails a one-time reset link over SMTP (Gmail by default:
    # SMTP_USERNAME = the Gmail address, SMTP_PASSWORD = a Google app password).
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None  # default: "NEXORA <SMTP_USERNAME>"
    password_reset_minutes: int = 30
    # Where reset links point. Empty: the caller's Origin, if it is a CORS origin.
    frontend_url: str | None = None

    # Per-client rate limits for endpoints that call Gemini (0 = off).
    rate_limit_ask_per_minute: int = 0
    rate_limit_runs_per_hour: int = 0
    rate_limit_login_per_minute: int = 10  # brute-force guard, on by default
    rate_limit_signup_per_hour: int = 5  # per client IP; stops mass account creation
    rate_limit_reset_per_hour: int = 5  # "forgot password" emails per client IP
    # Behind a proxy (Render), the client IP is the last X-Forwarded-For entry.
    trust_proxy_headers: bool = False

    # Event-driven ingestion (S3 -> SQS -> worker). Off by default; tested with the
    # moto emulator; set AWS_ENDPOINT_URL to target LocalStack. Credentials come from the
    # standard AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY environment variables.
    queue_enabled: bool = False
    aws_region: str = "us-east-1"
    aws_endpoint_url: str | None = None  # e.g. http://localhost:4566 for LocalStack
    s3_bucket: str = "nexora-catalogues"
    sqs_queue_name: str = "nexora-ingestion"
    sqs_queue_url: str | None = None

    # Analytics copy of the products in SQL (PostgreSQL; SQLite also works).
    # e.g. postgresql+psycopg://nexora:nexora@localhost:5432/nexora. Unset = off.
    analytics_database_url: str | None = None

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
    def groq_model_chain(self) -> list[str]:
        return list(dict.fromkeys(m.strip() for m in self.groq_models.split(",") if m.strip()))

    @property
    def cors_origin_list(self) -> list[str]:
        """Return CORS origins as a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()

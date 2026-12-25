"""
Application configuration (pydantic-settings).

Production and docker-compose run PostgreSQL + pgvector. Local dev can run on
SQLite with tasks in the same process: set DATABASE_URL (see run_local.ps1).
"""
from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


DEFAULT_ADMIN_KEY = "change-me-in-production"
MIN_ADMIN_KEY_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # ── App ──────────────────────────────────────────────────────────────
    APP_NAME: str = "JobLens API"
    APP_VERSION: str = "2.0.0"
    ENVIRONMENT: Literal["local", "staging", "production"] = "local"
    LOG_LEVEL: str = "INFO"

    # ── PostgreSQL ───────────────────────────────────────────────────────
    DB_HOST: str = "postgres"
    DB_PORT: int = 5432
    DB_NAME: str = "job_matching_db"
    DB_USER: str = "postgres"
    DB_PASSWORD: str = "postgres"
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 5
    # A query that runs longer is stopped, so it can't hold its connection for ever.
    DB_STATEMENT_TIMEOUT_S: int = 15

    # ── Database override (local dev) ────────────────────────────────────
    # If set (e.g. "sqlite:///./jobmatch_local.db"), this wins over the
    # Postgres parts above. Production leaves it empty and uses Postgres.
    DATABASE_URL: str | None = None

    # ── Redis / Celery ───────────────────────────────────────────────────
    REDIS_URL: str = "redis://redis:6379/0"
    # Local dev: run tasks inline (no broker/worker needed).
    CELERY_TASK_ALWAYS_EAGER: bool = False

    # ── Embeddings ───────────────────────────────────────────────────────
    # "gemini" = real semantic vectors via the Gemini API (fits the free
    # hosting tier because inference is an HTTP call, not a local model).
    # Output is cut to the size of the pgvector column (EMBEDDING_DIM in
    # core/types.py), so switching needs no schema migration.
    EMBEDDING_PROVIDER: Literal["sentence-transformers", "deterministic", "gemini"] = (
        "sentence-transformers"
    )
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    GOOGLE_API_KEY: str = ""
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"

    # ── Résumé parsing ───────────────────────────────────────────────────
    # "gemini" = LLM structured extraction (Gemini Flash, JSON-schema output)
    # with automatic fallback to the regex parser on any failure — parsing
    # degrades gracefully, unlike embeddings which must never mix providers.
    RESUME_PARSER: Literal["regex", "gemini"] = "regex"
    GEMINI_PARSE_MODEL: str = "gemini-3.5-flash-lite"

    # ── File storage ─────────────────────────────────────────────────────
    UPLOAD_DIR: str = "/data/uploads"
    MAX_FILE_SIZE_MB: int = 10

    # ── Matching weights ─────────────────────────────────────────────────
    SEMANTIC_WEIGHT: float = 0.6
    SKILL_WEIGHT: float = 0.4

    # ── Ingestion ────────────────────────────────────────────────────────
    # Company boards also list sales, legal and HR jobs. True leaves out every title
    # that isn't an engineering job (services/roles.py).
    INGEST_TECH_ONLY: bool = True

    # Refresh the free sources by itself when the server starts and the last refresh is
    # over two days old. Empty: only on Render, where nothing else would notice that the
    # timer has stopped.
    AUTO_REFRESH: bool | None = None

    @property
    def auto_refresh(self) -> bool:
        return self.RENDER if self.AUTO_REFRESH is None else self.AUTO_REFRESH

    # Adzuna job aggregator (free tier). When both are set, the "Adzuna"
    # aggregator portal fetches thousands of real, cross-company jobs.
    # Get keys at https://developer.adzuna.com/ ; leave blank to disable.
    ADZUNA_APP_ID: str = ""
    ADZUNA_APP_KEY: str = ""
    ADZUNA_COUNTRY: str = "in"  # ISO country for the Adzuna endpoint
    # Big Indian employers without a public board. Adzuna is searched for each name, and what
    # the company itself has posted there is kept (comma-separated).
    ADZUNA_TARGET_COMPANIES: str = (
        "Flipkart,Myntra,Swiggy,Zomato,Zepto,Ola,Lenskart,Nykaa,"
        "Zoho,Freshworks,ShareChat,Urban Company,BigBasket,"
        "PhonePe,Postman,Dream11"
    )

    @property
    def adzuna_enabled(self) -> bool:
        return bool(self.ADZUNA_APP_ID and self.ADZUNA_APP_KEY)

    @property
    def adzuna_target_companies(self) -> list[str]:
        return [c.strip() for c in self.ADZUNA_TARGET_COMPANIES.split(",") if c.strip()]

    # Apify marketplace scrapers — real LinkedIn + Indeed postings (pay-per-use).
    # One run-token enables every Apify portal; leave blank to disable them all.
    # Actor input schemas differ between actors, so each portal accepts an
    # optional JSON input override for whichever actor you pick.
    # Token: https://console.apify.com/account/integrations
    APIFY_TOKEN: str = ""
    # Pay-per-result actors (NOT flat-fee "rental" actors). Defaults match the
    # cheap PPE actors; each needs its own input (see APIFY_*_INPUT below).
    APIFY_LINKEDIN_ACTOR: str = "curious_coder~linkedin-jobs-scraper"
    APIFY_INDEED_ACTOR: str = "misceres~indeed-scraper"
    APIFY_LINKEDIN_INPUT: str = ""  # JSON override of the actor run input (required for these actors)
    APIFY_INDEED_INPUT: str = ""
    APIFY_SEARCH_QUERY: str = "software engineer"
    APIFY_SEARCH_LOCATION: str = "India"
    # Limits that Apify itself keeps to, for each run. Whichever comes first ends it.
    APIFY_MAX_ITEMS: int = 50
    APIFY_MAX_USD: float = 1.0

    @property
    def apify_enabled(self) -> bool:
        return bool(self.APIFY_TOKEN)

    # ── Email ────────────────────────────────────────────────────────────
    # Without a server and a sender, email alerts are switched off and the site
    # doesn't offer them. DEPLOY.md shows how to set this up.
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    SMTP_USE_TLS: bool = True

    @property
    def email_enabled(self) -> bool:
        return bool(self.SMTP_HOST and (self.SMTP_FROM or self.SMTP_USER))

    # Where the links in emails lead. Empty: the first address in CORS_ORIGINS.
    SITE_URL: str = ""

    @property
    def site_url(self) -> str:
        return (self.SITE_URL or next(iter(self.cors_origins), "http://localhost:3000")).rstrip("/")

    @property
    def api_url(self) -> str:
        return (self.RENDER_EXTERNAL_URL or "http://localhost:8000").rstrip("/")

    # ── Security ─────────────────────────────────────────────────────────
    SCRAPER_API_KEY: str = DEFAULT_ADMIN_KEY
    # Limits per visitor (core/ratelimit.py). Tests switch them off: TestClient
    # sends everything from one address.
    RATE_LIMIT_ENABLED: bool = True
    # Set by Render itself on every service.
    RENDER: bool = False
    RENDER_GIT_COMMIT: str = ""
    RENDER_EXTERNAL_URL: str = ""

    @property
    def client_ip_header(self) -> str | None:
        """Header holding the visitor's address, when a proxy we trust sets it.

        Render's edge (Cloudflare) overwrites CF-Connecting-IP on every request.
        X-Forwarded-For is no use: visitors can put any address in front of it.
        """
        return "CF-Connecting-IP" if self.RENDER else None

    # ── CORS ─────────────────────────────────────────────────────────────
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    @property
    def database_url(self) -> str:
        if self.DATABASE_URL:
            url = self.DATABASE_URL
            # Managed Postgres providers (Neon, Render, Heroku) hand out
            # "postgres://" or "postgresql://" URLs; SQLAlchemy needs the
            # psycopg2 driver spelled out. Normalise so a pasted URL just works.
            if url.startswith("postgres://"):
                url = "postgresql+psycopg2://" + url[len("postgres://"):]
            elif url.startswith("postgresql://"):
                url = "postgresql+psycopg2://" + url[len("postgresql://"):]
            return url
        return URL.create(
            "postgresql+psycopg2", username=self.DB_USER, password=self.DB_PASSWORD,
            host=self.DB_HOST, port=self.DB_PORT, database=self.DB_NAME,
        ).render_as_string(hide_password=False)

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def max_file_bytes(self) -> int:
        return self.MAX_FILE_SIZE_MB * 1024 * 1024

    @model_validator(mode="after")
    def _enforce_production_secrets(self) -> "Settings":
        if self.ENVIRONMENT != "local":
            if self.SCRAPER_API_KEY == DEFAULT_ADMIN_KEY or len(self.SCRAPER_API_KEY) < MIN_ADMIN_KEY_LENGTH:
                raise ValueError(
                    f"SCRAPER_API_KEY must be a random value of at least {MIN_ADMIN_KEY_LENGTH} characters"
                )
            # Only enforce DB_PASSWORD when the discrete DB_* vars are actually
            # in use; a managed DATABASE_URL (Neon/Render) carries its own creds.
            if not self.DATABASE_URL and self.DB_PASSWORD == "postgres":
                raise ValueError("DB_PASSWORD must be changed")
        if abs((self.SEMANTIC_WEIGHT + self.SKILL_WEIGHT) - 1.0) > 1e-6:
            raise ValueError("SEMANTIC_WEIGHT + SKILL_WEIGHT must sum to 1.0")
        if self.EMBEDDING_PROVIDER == "gemini" and not self.GOOGLE_API_KEY:
            raise ValueError(
                "EMBEDDING_PROVIDER=gemini requires GOOGLE_API_KEY to be set"
            )
        if self.RESUME_PARSER == "gemini" and not self.GOOGLE_API_KEY:
            raise ValueError(
                "RESUME_PARSER=gemini requires GOOGLE_API_KEY to be set"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

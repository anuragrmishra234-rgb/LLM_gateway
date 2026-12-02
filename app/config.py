"""
Central config — every setting lives here, read from environment variables.
Never put real secrets in this file; use .env locally and GitHub Secrets in CI.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",        # loaded automatically when present
        extra="ignore",         # silently ignore unknown env vars
    )

    # ── App ──────────────────────────────────────────────────────────────────
    APP_NAME: str = "LLM Gateway"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False

    # ── Database (wired up in Phase 2) ───────────────────────────────────────
    DATABASE_URL: str = "postgresql+asyncpg://gateway:gateway@localhost:5432/gateway"

    # ── Redis (wired up in Phase 6) ──────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379"

    # ── LLM Providers (wired up in Phase 1) ──────────────────────────────────
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    GOOGLE_API_KEY: str = ""

    # ── Gateway (wired up in Phase 2) ────────────────────────────────────────
    GATEWAY_MASTER_KEY: str = "change-me-before-production"


# Single shared instance — import this everywhere: `from app.config import settings`
settings = Settings()

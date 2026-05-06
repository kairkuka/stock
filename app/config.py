from __future__ import annotations

import json
from typing import Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # ── Database ──────────────────────────────────────────────────────────────
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/market_intel"
    SYNC_DATABASE_URL: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/market_intel"

    # ── Logging ───────────────────────────────────────────────────────────────
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"          # "json" | "text"

    # ── Redis / Cache ─────────────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379"
    CACHE_ENABLED: bool = True
    CACHE_TTL_DASHBOARD: int = 60     # seconds
    CACHE_TTL_ASSET_DETAIL: int = 120
    CACHE_TTL_FACTORS: int = 300
    CACHE_TTL_MARKET_REGIME: int = 60

    # ── Rate limiting (slowapi format: "N/period") ────────────────────────────
    RATE_LIMIT_ANALYST: str = "30/minute"
    RATE_LIMIT_SCENARIO: str = "30/minute"
    RATE_LIMIT_FORECAST: str = "30/minute"

    # ── Optional API-key guard ────────────────────────────────────────────────
    API_KEY_ENABLED: bool = False
    API_KEY: str = ""

    # ── CORS ─────────────────────────────────────────────────────────────────
    # JSON-encoded list of allowed origins, e.g. '["http://localhost:3001"]'
    CORS_ORIGINS: list[str] = ["http://localhost:3001", "http://localhost:3000"]

    # ── Alert / forecast thresholds ───────────────────────────────────────────
    ALERT_PROBABILITY_THRESHOLD: float = 0.10
    ALERT_CONFIDENCE_DROP_THRESHOLD: float = 0.15
    VOLATILITY_THRESHOLD: float = 0.06   # _MAX_STABLE_VOL in prediction engine

    # ── Scheduler ─────────────────────────────────────────────────────────────
    SCHEDULER_ENABLED: bool = True

    # ── Demo mode ─────────────────────────────────────────────────────────────
    DEMO_MODE: bool = False

    # ── Market data providers ─────────────────────────────────────────────────
    # TwelveData  — https://twelvedata.com  (free: 800 credits/day)
    TWELVE_DATA_API_KEY: str = ""
    # Alpha Vantage — https://alphavantage.co (free: 25 req/day, fallback only)
    ALPHA_VANTAGE_API_KEY: str = ""
    # FRED — https://fred.stlouisfed.org/docs/api  (free, requires key)
    FRED_API_KEY: str = ""

    # ── OpenAI ────────────────────────────────────────────────────────────────
    OPENAI_ENABLED: bool = True
    OPENAI_API_KEY: str = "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"
    OPENAI_MODEL: str = "gpt-5.5"
    OPENAI_TIMEOUT: int = 5       # seconds per API call
    OPENAI_MAX_TOKENS: int = 500

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors(cls, v: Any) -> list[str]:
        """Accept either a JSON string or a real list (from env or code)."""
        if isinstance(v, str):
            stripped = v.strip()
            if stripped.startswith("["):
                return json.loads(stripped)
            # bare comma-separated value
            return [o.strip() for o in stripped.split(",") if o.strip()]
        return v


settings = Settings()

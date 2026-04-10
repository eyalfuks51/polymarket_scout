"""Configuration management: RulesConfig dataclass and environment settings."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# Load .env file from project root at import time
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")


@dataclass
class RulesConfig:
    """Trading rule parameters with sensible defaults.

    All values can be overridden via environment variables prefixed with SCOUT_.
    For example, SCOUT_MIN_VOLUME_24H=20000 overrides min_volume_24h.
    """

    min_volume_24h: float = 10_000.0
    min_liquidity: float = 5_000.0
    min_hours_to_expiry: int = 24
    max_price: float = 0.92
    min_price: float = 0.08
    max_position_pct: float = 0.10
    max_open_positions: int = 10
    min_edge: float = 0.05
    max_trade_size: float = 50.0
    min_trade_size: float = 5.0
    max_days_to_expiry: int = 45
    short_term_boost: float = 1.5

    def __post_init__(self) -> None:
        """Override defaults with SCOUT_* environment variables if set."""
        for fld_name in self.__dataclass_fields__:
            env_key = f"SCOUT_{fld_name.upper()}"
            env_val = os.environ.get(env_key)
            if env_val is not None:
                fld_type = type(getattr(self, fld_name))
                setattr(self, fld_name, fld_type(env_val))


@dataclass
class Settings:
    """Application-level settings loaded from environment variables."""

    database_url: str = field(
        default_factory=lambda: os.environ.get(
            "DATABASE_URL", "sqlite:///data/scout.db"
        )
    )
    telegram_bot_token: str = field(
        default_factory=lambda: os.environ.get("TELEGRAM_BOT_TOKEN", "")
    )
    telegram_chat_id: str = field(
        default_factory=lambda: os.environ.get("TELEGRAM_CHAT_ID", "")
    )
    log_level: str = field(
        default_factory=lambda: os.environ.get("LOG_LEVEL", "INFO")
    )
    data_dir: Path = field(
        default_factory=lambda: _PROJECT_ROOT / "data"
    )
    logs_dir: Path = field(
        default_factory=lambda: _PROJECT_ROOT / "logs"
    )
    gemini_api_key: str | None = field(
        default_factory=lambda: os.environ.get("GEMINI_API_KEY", None)
    )
    scout_news_llm: str = field(
        default_factory=lambda: os.environ.get("SCOUT_NEWS_LLM", "claude")
    )
    scout_context_llm: str = field(
        default_factory=lambda: os.environ.get("SCOUT_CONTEXT_LLM", "claude")
    )


def get_settings() -> Settings:
    """Return application settings from environment variables.

    Returns:
        Settings dataclass with all configuration values.
    """
    return Settings()

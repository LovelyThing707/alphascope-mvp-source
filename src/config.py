"""
AlphaScope configuration module.

環境変数から設定を読み込み、Pydantic で検証する。
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator

load_dotenv()


class Settings(BaseModel):
    """Application settings loaded from environment."""

    # OpenAI
    openai_api_key: str = Field(..., description="OpenAI API key")
    openai_model: str = Field(default="gpt-4o-2024-11-20")

    # News
    newsapi_key: str = Field(..., description="NewsAPI.org key")

    # Discord
    discord_webhook_url: str = Field(..., description="Discord webhook URL")

    # Tracking
    tickers: List[str] = Field(
        default_factory=lambda: ["7203", "6758", "9984", "6861", "9983"]
    )

    # Scheduler
    schedule_cron: str = Field(default="30 8,12,16 * * 1-5")

    # Infrastructure
    db_path: Path = Field(default=Path("./data/alphascope.db"))
    log_level: str = Field(default="INFO")
    log_file: Path = Field(default=Path("./logs/alphascope.log"))

    @field_validator("tickers", mode="before")
    @classmethod
    def _split_tickers(cls, v):
        if isinstance(v, str):
            return [t.strip() for t in v.split(",") if t.strip()]
        return v

    @classmethod
    def load(cls) -> "Settings":
        return cls(
            openai_api_key=os.environ["OPENAI_API_KEY"],
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-2024-11-20"),
            newsapi_key=os.environ["NEWSAPI_KEY"],
            discord_webhook_url=os.environ["DISCORD_WEBHOOK_URL"],
            tickers=os.getenv("TICKERS", "7203,6758,9984,6861,9983"),
            schedule_cron=os.getenv("SCHEDULE_CRON", "30 8,12,16 * * 1-5"),
            db_path=Path(os.getenv("DB_PATH", "./data/alphascope.db")),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            log_file=Path(os.getenv("LOG_FILE", "./logs/alphascope.log")),
        )


settings = Settings.load() if os.getenv("OPENAI_API_KEY") else None

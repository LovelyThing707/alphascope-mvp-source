"""
AlphaScope data models.

Pydantic を使い、各レイヤー間のデータ受け渡しを型安全にする。
OpenAI の structured output もこのスキーマに準拠させる。
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class SentimentLabel(str, Enum):
    POSITIVE = "Positive"
    NEUTRAL = "Neutral"
    NEGATIVE = "Negative"


class NewsArticle(BaseModel):
    """Fetcher が取得する生のニュース記事。"""

    ticker: str
    source: str
    url: str
    title: str
    body: str
    published_at: datetime

    # 重複排除用のハッシュ
    content_hash: Optional[str] = None


class AnalysisResult(BaseModel):
    """Analyzer が返す構造化された分析結果。

    OpenAI の response_format (JSON Schema) と対応。
    """

    ticker: str
    summary: str = Field(
        ...,
        description="ニュースの要点を2-3行で要約。事実ベースで感情的表現を避ける。",
        max_length=400,
    )
    score: int = Field(
        ...,
        ge=0,
        le=100,
        description="株価への影響度。0=極めてネガティブ, 50=中立, 100=極めてポジティブ",
    )
    label: SentimentLabel = Field(
        ...,
        description="スコアに基づくセンチメントラベル。",
    )
    risks: List[str] = Field(
        default_factory=list,
        description="想定されるリスク要因。最大5件、各20文字以内。",
        max_length=5,
    )
    reasoning: str = Field(
        ...,
        description="スコアの根拠。透明性のため必ず含める。",
        max_length=300,
    )


class DispatchPayload(BaseModel):
    """Notifier に渡す配信用ペイロード。"""

    ticker: str
    ticker_name: str
    analysis: AnalysisResult
    source_urls: List[str]
    generated_at: datetime = Field(default_factory=datetime.now)

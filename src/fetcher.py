"""
AlphaScope news fetcher.

複数のニュースソースから記事を並列取得し、重複排除する。
拡張ポイント: 新しいソースは _fetch_xxx メソッドを追加するだけ。
"""
from __future__ import annotations

import asyncio
import hashlib
from datetime import datetime, timedelta
from typing import List

import httpx
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential

from .models import NewsArticle


# 銘柄コード → 検索キーワード マッピング
# 必要に応じて config.py 側に外出しも可能
TICKER_KEYWORDS = {
    "7203": ["トヨタ自動車", "Toyota"],
    "6758": ["ソニーグループ", "Sony"],
    "9984": ["ソフトバンクグループ", "SoftBank"],
    "6861": ["キーエンス", "Keyence"],
    "9983": ["ファーストリテイリング", "Fast Retailing", "ユニクロ"],
}


class NewsFetcher:
    """News sources aggregator."""

    def __init__(self, newsapi_key: str, timeout: float = 15.0):
        self._newsapi_key = newsapi_key
        self._timeout = timeout

    async def fetch_all(self, tickers: List[str]) -> List[NewsArticle]:
        """全銘柄のニュースを並列取得。"""
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            tasks = [self._fetch_for_ticker(client, t) for t in tickers]
            results = await asyncio.gather(*tasks, return_exceptions=True)

        articles: List[NewsArticle] = []
        for ticker, result in zip(tickers, results):
            if isinstance(result, Exception):
                logger.warning(f"[{ticker}] fetch failed: {result}")
                continue
            articles.extend(result)

        deduped = self._dedupe(articles)
        logger.info(f"fetched {len(articles)} articles · {len(deduped)} unique")
        return deduped

    async def _fetch_for_ticker(
        self, client: httpx.AsyncClient, ticker: str
    ) -> List[NewsArticle]:
        keywords = TICKER_KEYWORDS.get(ticker, [ticker])
        articles: List[NewsArticle] = []

        for keyword in keywords:
            try:
                articles.extend(await self._fetch_newsapi(client, ticker, keyword))
            except Exception as e:
                logger.warning(f"[{ticker}/{keyword}] newsapi: {e}")

        return articles

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def _fetch_newsapi(
        self,
        client: httpx.AsyncClient,
        ticker: str,
        keyword: str,
    ) -> List[NewsArticle]:
        """NewsAPI.org から記事取得。"""
        since = (datetime.now() - timedelta(hours=24)).isoformat()
        resp = await client.get(
            "https://newsapi.org/v2/everything",
            params={
                "q": keyword,
                "from": since,
                "sortBy": "publishedAt",
                "language": "jp",
                "pageSize": 10,
                "apiKey": self._newsapi_key,
            },
        )
        resp.raise_for_status()
        data = resp.json()

        return [
            NewsArticle(
                ticker=ticker,
                source=item.get("source", {}).get("name", "unknown"),
                url=item["url"],
                title=item["title"] or "",
                body=(item.get("description") or "") + "\n" + (item.get("content") or ""),
                published_at=datetime.fromisoformat(
                    item["publishedAt"].replace("Z", "+00:00")
                ),
                content_hash=self._hash(item["title"] or "", item.get("description", "")),
            )
            for item in data.get("articles", [])
            if item.get("title")
        ]

    @staticmethod
    def _hash(*parts: str) -> str:
        return hashlib.md5("|".join(parts).encode("utf-8")).hexdigest()

    @staticmethod
    def _dedupe(articles: List[NewsArticle]) -> List[NewsArticle]:
        """content_hash による重複排除。最初に見つかったものを採用。"""
        seen = set()
        unique = []
        for art in articles:
            if art.content_hash in seen:
                continue
            seen.add(art.content_hash)
            unique.append(art)
        return unique

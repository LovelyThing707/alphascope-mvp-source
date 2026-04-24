"""
AlphaScope Discord notifier.

Webhook を使い、Embed 形式で分析結果を配信する。
拡張ポイント: Notifier 基底クラスを切れば Slack / メール等に水平展開可能。
"""
from __future__ import annotations

from typing import List

import httpx
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential

from .models import DispatchPayload, SentimentLabel


TICKER_NAMES = {
    "7203": "トヨタ自動車",
    "6758": "ソニーグループ",
    "9984": "ソフトバンクグループ",
    "6861": "キーエンス",
    "9983": "ファーストリテイリング",
}

DISCLAIMER = (
    "※ 本情報は投資助言ではなく、情報提供を目的としています。"
    "最終的な投資判断はご自身の責任でお願いいたします。"
)


class DiscordNotifier:
    """Discord webhook notifier."""

    # ラベル別の色（Discord Embed用）
    COLORS = {
        SentimentLabel.POSITIVE: 0x4ADE80,  # green
        SentimentLabel.NEUTRAL: 0xF5A623,   # amber
        SentimentLabel.NEGATIVE: 0xF87171,  # red
    }

    def __init__(self, webhook_url: str, timeout: float = 10.0):
        self._url = webhook_url
        self._timeout = timeout

    async def dispatch_all(self, payloads: List[DispatchPayload]) -> int:
        """複数のペイロードを配信。送信成功数を返す。"""
        sent = 0
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            for payload in payloads:
                try:
                    await self._post(client, payload)
                    sent += 1
                except Exception as e:
                    logger.error(f"[{payload.ticker}] dispatch failed: {e}")
        logger.info(f"dispatched {sent}/{len(payloads)} payloads")
        return sent

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=8),
        reraise=True,
    )
    async def _post(self, client: httpx.AsyncClient, payload: DispatchPayload):
        embed = self._build_embed(payload)
        resp = await client.post(
            self._url,
            json={
                "username": "AlphaScope",
                "embeds": [embed],
                "content": None,
            },
        )
        resp.raise_for_status()

    def _build_embed(self, payload: DispatchPayload) -> dict:
        analysis = payload.analysis
        color = self.COLORS.get(analysis.label, 0xF5A623)
        ticker_name = TICKER_NAMES.get(payload.ticker, payload.ticker)

        fields = [
            {
                "name": "Summary",
                "value": analysis.summary,
                "inline": False,
            },
            {
                "name": "Reasoning",
                "value": analysis.reasoning,
                "inline": False,
            },
        ]

        if analysis.risks:
            risks_text = " · ".join(f"`{r}`" for r in analysis.risks)
            fields.append({"name": "Risk Factors", "value": risks_text, "inline": False})

        if payload.source_urls:
            sources_text = "\n".join(
                f"[Source {i + 1}]({url})"
                for i, url in enumerate(payload.source_urls[:3])
            )
            fields.append({"name": "Sources", "value": sources_text, "inline": False})

        return {
            "title": f"{ticker_name}  ({payload.ticker})",
            "description": f"**Score**: `{analysis.score}` / `{analysis.label.value}`",
            "color": color,
            "fields": fields,
            "footer": {
                "text": f"AlphaScope · {DISCLAIMER}",
            },
            "timestamp": payload.generated_at.isoformat(),
        }

"""
AlphaScope AI analyzer.

OpenAI GPT-4o を使い、ニュース記事を要約・スコアリング・リスク抽出する。

設計のポイント:
  - structured output で JSON Schema に強制準拠させ、パース失敗を防ぐ
  - スコアリングロジックはプロンプトで明示（クライアント提示ロジックをここに移植）
  - 出力には必ず reasoning を含め、透明性を担保
  - バリデーションで不自然な出力を検出
"""
from __future__ import annotations

from typing import List

from loguru import logger
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from .models import AnalysisResult, NewsArticle


SYSTEM_PROMPT = """あなたは日本株の情報分析を行うアナリストです。
投資助言は一切行わず、公開情報を客観的に整理することだけが役割です。

以下の観点で記事を分析してください:

1. summary: 記事の要点を2〜3行で要約（事実ベース、感情的表現は避ける）
2. score: 株価への短期的影響度（0-100の整数）
   - 0-30: 業績悪化・重大リスク顕在化
   - 31-49: ややネガティブ
   - 50: 中立 / 影響軽微
   - 51-70: ややポジティブ
   - 71-100: 業績上振れ・構造的成長ドライバー
3. label: Positive / Neutral / Negative のいずれか
4. risks: 想定されるリスク要因（最大5件、各20文字以内）
5. reasoning: スコアの根拠（1〜2文）

重要:
- 投資推奨・売買判断への言及は厳禁
- 憶測ではなく記事の事実に基づいて分析
- 不確実な要素には「観測」「見込み」等の留保を付ける
"""

ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "ticker": {"type": "string"},
        "summary": {"type": "string", "maxLength": 400},
        "score": {"type": "integer", "minimum": 0, "maximum": 100},
        "label": {"type": "string", "enum": ["Positive", "Neutral", "Negative"]},
        "risks": {
            "type": "array",
            "items": {"type": "string", "maxLength": 20},
            "maxItems": 5,
        },
        "reasoning": {"type": "string", "maxLength": 300},
    },
    "required": ["ticker", "summary", "score", "label", "risks", "reasoning"],
    "additionalProperties": False,
}


class Analyzer:
    def __init__(self, api_key: str, model: str = "gpt-4o-2024-11-20"):
        self._client = AsyncOpenAI(api_key=api_key)
        self._model = model

    async def analyze_batch(self, articles: List[NewsArticle]) -> List[AnalysisResult]:
        """銘柄ごとに記事を束ねて分析する。"""
        grouped: dict[str, List[NewsArticle]] = {}
        for art in articles:
            grouped.setdefault(art.ticker, []).append(art)

        results: List[AnalysisResult] = []
        for ticker, group in grouped.items():
            try:
                result = await self._analyze_ticker(ticker, group)
                if self._is_valid(result):
                    results.append(result)
                else:
                    logger.warning(f"[{ticker}] skipped: invalid output")
            except Exception as e:
                logger.error(f"[{ticker}] analysis failed: {e}")

        return results

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def _analyze_ticker(
        self, ticker: str, articles: List[NewsArticle]
    ) -> AnalysisResult:
        user_content = self._build_prompt(ticker, articles)

        response = await self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "analysis_result",
                    "schema": ANALYSIS_SCHEMA,
                    "strict": True,
                },
            },
            temperature=0.3,  # 低めで安定した出力を優先
        )

        raw = response.choices[0].message.content
        return AnalysisResult.model_validate_json(raw)

    @staticmethod
    def _build_prompt(ticker: str, articles: List[NewsArticle]) -> str:
        lines = [f"# 銘柄コード: {ticker}", "", "## 対象記事:"]
        for i, art in enumerate(articles, 1):
            lines.append(f"\n### 記事{i} ({art.source} / {art.published_at:%m-%d %H:%M})")
            lines.append(f"タイトル: {art.title}")
            lines.append(f"本文: {art.body[:800]}")
        lines.append("\n## 指示:")
        lines.append("上記記事を総合的に分析し、指定スキーマで出力してください。")
        return "\n".join(lines)

    @staticmethod
    def _is_valid(result: AnalysisResult) -> bool:
        """バリデーション。不自然な出力を弾く。"""
        if not result.summary.strip() or len(result.summary) < 20:
            return False
        if not result.reasoning.strip():
            return False
        # ラベルとスコアの整合性チェック
        if result.label == "Positive" and result.score < 50:
            return False
        if result.label == "Negative" and result.score > 50:
            return False
        return True

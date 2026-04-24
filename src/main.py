"""
AlphaScope main orchestrator.

3ステージのパイプライン (Fetch → Analyze → Dispatch) を統括し、
スケジューラで定期実行する。

実行方法:
    python -m src.main --once     # 1回だけ実行（動作確認）
    python -m src.main             # スケジュール起動（本番）
"""
from __future__ import annotations

import argparse
import asyncio
import sys

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from loguru import logger

from .analyzer import Analyzer
from .config import settings
from .fetcher import NewsFetcher
from .models import DispatchPayload
from .notifier import DiscordNotifier


def _configure_logging():
    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.log_level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level:8}</level> | {message}",
    )
    settings.log_file.parent.mkdir(parents=True, exist_ok=True)
    logger.add(
        settings.log_file,
        level="DEBUG",
        rotation="10 MB",
        retention="30 days",
    )


async def run_once():
    """パイプラインを1回実行する。"""
    logger.info("=" * 50)
    logger.info("AlphaScope pipeline starting")
    logger.info(f"tickers: {settings.tickers}")

    # 1. FETCH
    fetcher = NewsFetcher(newsapi_key=settings.newsapi_key)
    articles = await fetcher.fetch_all(settings.tickers)
    if not articles:
        logger.warning("no articles fetched, aborting pipeline")
        return

    # 2. ANALYZE
    analyzer = Analyzer(
        api_key=settings.openai_api_key,
        model=settings.openai_model,
    )
    analyses = await analyzer.analyze_batch(articles)
    if not analyses:
        logger.warning("no analyses produced, aborting pipeline")
        return

    # 3. DISPATCH
    # ticker ごとに source urls を集約
    url_map: dict[str, list[str]] = {}
    for art in articles:
        url_map.setdefault(art.ticker, []).append(art.url)

    payloads = [
        DispatchPayload(
            ticker=a.ticker,
            ticker_name=a.ticker,  # Notifier 側で TICKER_NAMES マッピング
            analysis=a,
            source_urls=url_map.get(a.ticker, []),
        )
        for a in analyses
    ]

    notifier = DiscordNotifier(webhook_url=settings.discord_webhook_url)
    sent = await notifier.dispatch_all(payloads)

    logger.info(f"pipeline complete · {sent} dispatched")
    logger.info("=" * 50)


def main():
    parser = argparse.ArgumentParser(description="AlphaScope MVP pipeline")
    parser.add_argument(
        "--once", action="store_true", help="Run pipeline once and exit"
    )
    parser.add_argument(
        "--init", action="store_true", help="Initialize database and exit"
    )
    args = parser.parse_args()

    _configure_logging()

    if args.init:
        settings.db_path.parent.mkdir(parents=True, exist_ok=True)
        logger.info(f"initialized db at {settings.db_path}")
        return

    if args.once:
        asyncio.run(run_once())
        return

    # スケジュール起動
    logger.info(f"starting scheduler · cron: {settings.schedule_cron}")
    scheduler = AsyncIOScheduler(timezone="Asia/Tokyo")
    scheduler.add_job(
        run_once,
        CronTrigger.from_crontab(settings.schedule_cron, timezone="Asia/Tokyo"),
        id="alphascope_pipeline",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()

    try:
        asyncio.get_event_loop().run_forever()
    except (KeyboardInterrupt, SystemExit):
        logger.info("shutting down scheduler")


if __name__ == "__main__":
    main()

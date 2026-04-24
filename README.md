# AlphaScope MVP

AIを活用した投資情報分析パイプライン（最小構成）。
ニュース・決算情報を収集 → LLMで要約・スコアリング・リスク抽出 → Discordへ配信。

> **Note**: 本プロジェクトは投資助言サービスではなく、情報提供を目的とした技術デモです。

---

## アーキテクチャ

```
  ┌──────────┐      ┌──────────┐      ┌──────────┐
  │ Fetcher  │─────▶│ Analyzer │─────▶│ Notifier │
  │ (NewsAPI)│      │ (GPT-4o) │      │(Discord) │
  └──────────┘      └──────────┘      └──────────┘
       │                  │                  │
       ▼                  ▼                  ▼
   SQLite          Pydantic Models      Webhook + Retry
```

各レイヤーは疎結合に構成されており、以下の拡張がコード修正なしで可能です：

- 銘柄追加 → `config.py` に追加するだけ
- AIモデル差し替え → `analyzer.py` の `MODEL` 変更
- 配信先追加 → `notifier.py` に送信先クラスを追加

---

## 処理フロー

1. **Fetcher** — 設定された銘柄のニュース・適時開示を取得、重複排除してDBへ保存
2. **Analyzer** — 未処理の記事をGPT-4o に投入、structured outputで分析結果を取得
3. **Guard** — バリデーション（スコア範囲、空出力の検出）、ディスクレーマー自動付与
4. **Notifier** — Discord Webhook にEmbed形式で配信、失敗時は指数バックオフでリトライ

スケジューラは APScheduler で 1日3回 (08:30 / 12:30 / 16:00 JST) 起動。

---

## セットアップ

```bash
# 依存関係インストール
pip install -r requirements.txt

# 環境変数設定
cp .env.example .env
# .env を編集して各種APIキーを設定

# 初回起動（マイグレーション含む）
python -m src.main --init

# 1回だけ実行（動作確認用）
python -m src.main --once

# スケジュール起動（本番）
python -m src.main
```

---

## 環境変数 (.env.example)

```env
# OpenAI
OPENAI_API_KEY=sk-...

# News Sources
NEWSAPI_KEY=...

# Discord
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...

# Tracking
TICKERS=7203,6758,9984,6861,9983

# Infrastructure
DB_PATH=./data/alphascope.db
LOG_LEVEL=INFO
```

---

## コスト試算 (MVP構成)

| 項目 | 月額 |
|------|------|
| AWS EC2 t3.small | 約 ¥2,400 |
| OpenAI API (GPT-4o, 3回/日 × 5銘柄) | 約 ¥1,200 |
| NewsAPI (Free tier) | ¥0 |
| Discord Webhook | ¥0 |
| **合計** | **約 ¥3,600 / 月** |

---

## 今後の拡張 (β版以降)

- [ ] 全銘柄対応（東証プライム全銘柄）
- [ ] Webダッシュボード（銘柄選択・カスタマイズ）
- [ ] Stripe課金連携
- [ ] 配信チャネル拡充（Slack / メール）
- [ ] 独自AIモデル（金融特化ファインチューニング）
- [ ] ポートフォリオ分析機能

---

## ライセンス

MIT
# alphascope-mvp-source

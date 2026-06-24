# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Swedish energy news ingestion and AI insights pipeline on Databricks. Scrapes 4 Swedish sources → Bronze Delta table → Silver (translated/enriched via Databricks AI SQL functions) → Gold (analyst insights via `ai_query()` + Llama 3).

## Local development commands

```bash
# Install dependencies (Python 3.12, uses uv)
pip install -e .

# Test scrapers locally (no Spark needed — tests discover_article_urls + fetch_article_body)
python test_scrape.py

# Deploy bundle to personal dev sandbox (default target)
databricks bundle deploy --target dev-local

# Deploy to shared dev environment
databricks bundle deploy --target dev

# Run a job
databricks bundle run daily_pipeline --target dev-local
databricks bundle run weekly_insights --target dev-local
databricks bundle run monthly_insights --target dev-local

# One-time table setup (first deploy only)
databricks bundle run setup --target dev-local
```

The Spark-dependent scripts (`01_ingest.py` and above) **cannot run locally** — they require a live Databricks cluster. Only `src/utils/` is importable locally.

## Teams notifications

Each scheduled job sends an Adaptive Card to a Teams channel on success and failure.
The webhook URL is stored as a Databricks secret — set it once per workspace:

```bash
# Create the secret scope (first time only)
databricks secrets create-scope ai-insights

# Store the Teams incoming webhook URL
databricks secrets put-secret ai-insights teams_webhook_url --string-value "https://prod-XX.westeurope.logic.azure.com/..."
```

The webhook URL comes from Teams → channel → **Workflows** app → "Post to a channel when a webhook request is received".
Jobs read the secret at runtime via `TEAMS_WEBHOOK_URL` env var (`{{secrets/ai-insights/teams_webhook_url}}`).
If the secret is missing, the notification is skipped silently and the job still succeeds.

## Architecture

### Medallion pipeline

```
Sources → Bronze (append-only raw) → Silver (MERGE + AI enrichment) → Gold (ai_query insights)
```

Five numbered scripts run in order: `00_setup.py` (DDL, once) → `01_ingest.py` → `02_process_silver.py` → `03_build_daily_gold.py` / `04_build_weekly_gold.py` / `05_build_monthly_gold.py`.

### Source dispatch

All source config lives in `src/config/sources.json`. `01_ingest.py` dispatches on `strategy` at runtime — **no code changes needed to add or fix a source**, only config:

| Strategy | Source | Key fields |
|---|---|---|
| `rss` | SVK Main Site | `rss_url` |
| `hash_scrape` | SVK Ops Report | `url` — single page, change detected via SHA-256 of body |
| `scrape` | Energinyheter, Energimyndigheten | `listing_url`, `article_link_selector`, `max_pages` |

CSS selectors break when sites restructure. When Bronze row counts drop unexpectedly, update the selector in `sources.json`.

### Scraper utilities (`src/utils/scraper.py`)

- `discover_article_urls()` — BeautifulSoup listing-page crawler with pagination
- `fetch_article_body()` — fetches via `requests` (explicit `Accept-Encoding: gzip, deflate` to avoid ZSTD decompression failures in some environments), then passes HTML to `trafilatura.extract()` for boilerplate-free body text

### AI functions (Silver + Gold)

Silver processing uses native Databricks SQL AI functions inline in the MERGE — `ai_translate()`, `ai_summarize()`, `ai_classify()`, `ai_analyze_sentiment()`. These only run on new rows (incremental MERGE condition), so reruns are safe.

Gold uses `ai_query('databricks-meta-llama-3-3-70b-instruct', ...)` with energy analyst prompts via `CONCAT_WS` over `COLLECT_LIST(summary_en)`.

### Catalog targets

| Target | Catalog | Use |
|---|---|---|
| `dev-local` | `databricks_skeleton_ai_sql_insights` | Personal sandbox, schedules paused |
| `dev` | `databricks_skeleton_ai_sql_insights` | Shared integration, runs as service principal |
| `prod` | `databricks_skeleton_ai_sql_insights` | Production (service principal placeholder not yet filled) |

### Data model highlights

- Bronze `partial_content = true` when `body_sv` < 200 chars (paywalled/stub) — still classified by title
- Silver dedup key: `sha2(article_url, 256)` as `article_id`
- SVK Ops Report dedup: `content_hash` (SHA-256 of `body_sv`) — new Bronze row only when hash changes
- Gold: `daily_insights` (per source per day), `weekly_insights` (ISO week, cross-source), `monthly_insights` (topic distribution + sentiment trend)

## Roadmap

**Phase 2 (planned):** Finnish output (`ai_translate(body_sv, 'Finnish')`), `insight_fi` column in Gold, migration to Delta Live Tables, entity extraction, sentiment-shift alerts.

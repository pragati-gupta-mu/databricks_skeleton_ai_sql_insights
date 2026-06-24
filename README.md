# Databricks SQL AI Insights — Skeleton

A reusable Solita template for building **news ingestion and AI insights pipelines** on Databricks.
Implements the Bronze → Silver → Gold medallion pattern using native Databricks SQL AI functions
(`ai_translate`, `ai_summarize`, `ai_classify`, `ai_query`) — no custom ML infrastructure needed.

## What it does

1. **Ingest** — scrapes public web sources (RSS feeds + HTML pages) into a Bronze Delta table
2. **Process** — translates and enriches articles via Databricks AI SQL functions into Silver
3. **Insights** — generates daily, weekly, and monthly AI briefings (Gold) using `ai_query()` + Llama 3
4. **Notify** — sends a rich Microsoft Teams Adaptive Card on each pipeline run

### Teams notification

![Teams Adaptive Card notification](docs/teams-notification.png)

## Architecture

```
Sources → Bronze (append-only raw) → Silver (MERGE + AI enrichment) → Gold (ai_query insights)
```

Five numbered scripts run in order:

| Script | Purpose |
|---|---|
| `src/setup/00_setup.py` | One-time DDL — creates all Delta tables |
| `src/ingestion/01_ingest.py` | Scrape sources → Bronze |
| `src/processing/02_process_silver.py` | Bronze → Silver (translate, summarise, classify, entity match) |
| `src/gold/03_build_daily_gold.py` | Silver → daily Gold insights |
| `src/gold/04_build_weekly_gold.py` | Silver → weekly Gold synthesis |
| `src/gold/05_build_monthly_gold.py` | Silver → monthly Gold analysis |

## Adapting for a new client

### 1. Set your Databricks workspace

In `databricks.yml`, replace the `workspace.host` in all three targets and set your catalog name:

```yaml
targets:
  dev-local:
    workspace:
      host: https://<your-workspace>.azuredatabricks.net
      profile: <your-profile>
    variables:
      catalog_name: <your_catalog>
```

### 2. Configure data sources

Edit `src/config/sources.json`. Each source needs a `strategy`:

| Strategy | When to use | Required fields |
|---|---|---|
| `rss` | Source publishes an RSS/Atom feed | `rss_url`, `base_url` |
| `scrape` | Source has a listing page with article links | `listing_url`, `article_link_selector`, `max_pages` |
| `hash_scrape` | Single page that changes over time | `url` |

### 3. Configure watched entities

Edit `src/config/entities.json` — a flat list of company/entity names to track across articles:

```json
{
  "entities": ["CompanyA", "CompanyB", "CompanyC"]
}
```

Articles mentioning any of these entities are flagged in `gold.flagged_articles` and highlighted in Teams notifications.

### 4. Set up Teams notifications

Create a secret scope and store your Teams incoming webhook URL:

```bash
databricks secrets create-scope ai-insights
databricks secrets put-secret ai-insights teams_webhook_url \
  --string-value "https://prod-XX.westeurope.logic.azure.com/..."
```

The webhook URL comes from Teams → channel → **Workflows** app → "Post to a channel when a webhook request is received". If the secret is missing, notifications are skipped silently.

### 5. Replace placeholder permission groups

In `databricks.yml`, update the `dev` and `prod` targets with your actual group names:

```yaml
permissions:
  - group_name: your_admin_group
    level: CAN_MANAGE
```

## CI/CD (GitHub Actions)

Two workflows under `.github/workflows/`:

| Workflow | Trigger | Environment |
|---|---|---|
| `deploy-dev.yml` | Push to `dev` branch | GitHub Environment: `dev` |
| `deploy-prod.yml` | Push to `main` branch | GitHub Environment: `prod` |

Each workflow: runs pre-commit checks → deploys the bundle → runs the setup job.

### GitHub Environments setup

In your GitHub repo: **Settings → Environments**, create two environments (`dev` and `prod`).

Add these secrets to each environment:

| Secret | Value |
|---|---|
| `DATABRICKS_HOST` | `https://<your-workspace>.azuredatabricks.net` |
| `DATABRICKS_CLIENT_ID` | Service principal application (client) ID |
| `DATABRICKS_CLIENT_SECRET` | Service principal secret |

For `prod`, add a **Required reviewer** protection rule to gate production deploys.

## Local development

```bash
# Install dependencies (Python 3.12, uses uv)
pip install uv
uv sync

# Run tests (no Spark needed — tests cover scrapers and config)
make test

# Deploy to your personal dev sandbox
databricks bundle deploy --target dev-local

# One-time table setup (first deploy only)
databricks bundle run setup --target dev-local

# Run the daily pipeline
databricks bundle run daily_pipeline --target dev-local
```

> The Spark-dependent scripts (`01_ingest.py` and above) **cannot run locally** — they require a live Databricks cluster. Only `src/utils/` is importable locally.

## Medallion data model

### Bronze — `bronze.news_articles_raw`
Append-only raw ingest. `partial_content = true` when article body < 200 chars (paywall/stub).

### Silver — `silver.articles_clean`
Deduplicated and AI-enriched. Dedup key: `sha2(article_url, 256)`.  
AI functions applied: `ai_translate()`, `ai_summarize()`, `ai_classify()`, `ai_analyze_sentiment()`.

### Gold
| Table | Cadence | Content |
|---|---|---|
| `gold.daily_insights` | Daily | Cross-source briefing per day |
| `gold.weekly_insights` | Weekly (Mon) | ISO-week synthesis |
| `gold.monthly_insights` | Monthly (1st) | Topic distribution + sentiment trend |
| `gold.flagged_articles` | Continuous | Articles mentioning watched entities |

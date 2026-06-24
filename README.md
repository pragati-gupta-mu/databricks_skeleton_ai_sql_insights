# Gasum Energy Insights AI

Swedish energy news ingestion and AI insights pipeline on Databricks.

Ingests articles from 4 Swedish energy sources, translates them to English using Databricks AI functions, and synthesises daily, weekly, and monthly analyst insights into Gold Delta tables.

---

## How it works

```
SVK Main Site (RSS)          SVK Ops Report         Energinyheter     Energimyndigheten
feedparser                   trafilatura             BeautifulSoup     BeautifulSoup
       \                          |                       |                  /
        \_________________________|_______________________|_________________/
                                  |
                        Bronze: news_articles_raw
                        (raw, append-only)
                                  |
                    ai_translate · ai_summarize
                    ai_classify · ai_analyze_sentiment
                                  |
                        Silver: articles_clean
                        (translated, enriched, deduped)
                                  |
                          ai_query (Llama 3)
                                  |
               Gold: daily_insights · weekly_insights · monthly_insights
                                  |
                     Databricks SQL / Genie
```

---

## Prerequisites

- Python 3.12+
- [Databricks CLI v0.200+](https://docs.databricks.com/en/dev-tools/cli/install.html) (`databricks` command)
- A Databricks workspace with:
  - Unity Catalog enabled
  - Serverless compute available
  - Databricks AI functions enabled (`ai_translate`, `ai_summarize`, etc.)
- A configured CLI profile pointing to your workspace (see Setup below)

---

## Project structure

```
gasum-energy-insights/
├── databricks.yml              # Databricks Asset Bundle config (targets: dev, prod)
├── pyproject.toml              # Python dependencies
├── resources/
│   ├── catalog_schemas.yml     # Unity Catalog schema definitions
│   └── jobs.yml                # Workflow definitions (4 jobs)
└── src/
    ├── config/
    │   └── sources.json        # Per-source scraping config (URLs, selectors, strategy)
    ├── utils/
    │   ├── spark_session.py    # SparkSession helper
    │   ├── rss_reader.py       # feedparser wrapper
    │   ├── scraper.py          # BeautifulSoup URL discovery + trafilatura body extraction
    │   └── delta_helpers.py    # Bronze append, known-URL lookup, hash lookup
    ├── setup/
    │   └── 00_setup.py         # One-time DDL: creates all Bronze/Silver/Gold tables
    ├── ingestion/
    │   └── 01_ingest.py        # Bronze ingestion — all 4 sources
    ├── processing/
    │   └── 02_process_silver.py # Silver MERGE with AI enrichment
    └── gold/
        ├── 03_build_daily_gold.py
        ├── 04_build_weekly_gold.py
        └── 05_build_monthly_gold.py
```

---

## Setup

### 1. Configure a Databricks CLI profile

The `databricks.yml` dev target uses a profile named `gasum-dev`. Create it:

```bash
databricks configure --profile gasum-dev
```

Enter your workspace URL (`https://adb-xxxx.azuredatabricks.net`) and a personal access token when prompted. Verify it works:

```bash
databricks auth env --profile gasum-dev
```

### 2. Install the Databricks CLI bundle plugin (if needed)

```bash
databricks bundle --help   # confirms bundle subcommand is available
```

### 3. Deploy the bundle to dev

This uploads the Python files and registers the Workflows in your workspace:

```bash
databricks bundle deploy --target dev
```

### 4. Create the tables (run once)

```bash
databricks bundle run setup --target dev
```

This runs `00_setup.py`, which creates all Bronze, Silver, and Gold Delta tables in the `gasum_dev` Unity Catalog catalog.

---

## Running the pipeline

### Trigger manually (recommended for first run)

```bash
# Full daily pipeline: ingest → silver → daily gold
databricks bundle run daily_pipeline --target dev

# Weekly insights (aggregates last 7 days of Silver)
databricks bundle run weekly_insights --target dev

# Monthly insights
databricks bundle run monthly_insights --target dev
```

### Scheduled runs (automatic after deploy)

| Job | Schedule | What it does |
|-----|----------|--------------|
| `daily_pipeline` | Every day at 06:00 Stockholm | Ingest all sources → Silver MERGE → daily Gold |
| `weekly_insights` | Monday at 07:00 Stockholm | Weekly cross-source synthesis |
| `monthly_insights` | 1st of month at 07:00 Stockholm | Monthly trend analysis |

Schedules are paused in `dev` mode by default — toggle them in the Databricks Workflows UI or change `pause_status` in `resources/jobs.yml`.

---

## Deploying to production

Update `databricks.yml` — replace the placeholder service principal:

```yaml
run_as:
  service_principal_name: <gasum_service_principal>   # ← fill this in
```

Then deploy:

```bash
databricks bundle deploy --target prod
databricks bundle run setup --target prod   # first time only
```

Production uses the `gasum` catalog (not `gasum_dev`).

---


## Adding or changing a source

Edit `src/config/sources.json`. Each source needs a `strategy`:

| Strategy | Used by | Key fields |
|----------|---------|------------|
| `rss` | SVK Main Site | `rss_url` |
| `hash_scrape` | SVK Ops Report | `url` |
| `scrape` | Energinyheter, Energimyndigheten | `listing_url`, `article_link_selector`, `max_pages` |

No code changes needed — `01_ingest.py` dispatches on `strategy` at runtime.

---

## Local development

The Python utilities (`src/utils/`) can be imported and tested locally. Install dependencies:

```bash
pip install -e .
```

The Spark-dependent scripts (`01_ingest.py` and above) require a live Databricks cluster and must be run via `databricks bundle run` or the Workflows UI — they cannot run locally.

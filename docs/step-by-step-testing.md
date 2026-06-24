# Step-by-step pipeline testing

Each step runs a single task from the `daily_pipeline` job independently.
Run from the repo root with `DATABRICKS_ENVIRONMENT` set in `.env`.

---

## Prerequisites

Tables must exist before any pipeline step. Run once per environment:

```bash
make run-setup
```

---

## Step 1 — Bronze ingestion

```bash
make run-ingest
```

**What it does**: fetches all 4 sources and appends new rows to
`{catalog}.bronze.news_articles_raw`. Skips already-known URLs (dedup by
`article_url`), and skips SVK Ops Report if the page hash is unchanged.

**Verify in Databricks SQL:**

```sql
-- Row counts per source, most recent run
SELECT
    source_name,
    COUNT(*)          AS total_rows,
    MAX(ingested_at)  AS last_ingested,
    SUM(CASE WHEN partial_content THEN 1 ELSE 0 END) AS partial_count
FROM catalog.bronze.news_articles_raw
GROUP BY source_name
ORDER BY last_ingested DESC;

-- Spot-check a recent article
SELECT source_name, article_url, title_sv, LEFT(body_sv, 300) AS body_preview,
       partial_content, ingested_at
FROM catalog.bronze.news_articles_raw
ORDER BY ingested_at DESC
LIMIT 10;
```

**Expected**: new rows for each active source. `partial_content = true` for
any stubs (< 200 chars) — acceptable, Silver will skip them.

---

## Step 2 — Silver processing

```bash
make run-silver
```

**What it does**: translates new Bronze articles to English, then runs
`ai_summarize`, `ai_classify`, and `ai_analyze_sentiment`. MERGEs into
Silver — idempotent, safe to rerun.

**Verify in Databricks SQL:**

```sql
-- Silver counts vs Bronze (should be close; some Bronze rows are filtered)
SELECT
    s.source_name,
    COUNT(DISTINCT s.article_url) AS silver_count,
    b.bronze_count
FROM catalog.silver.articles_clean s
JOIN (
    SELECT source_name, COUNT(*) AS bronze_count
    FROM catalog.bronze.news_articles_raw
    GROUP BY source_name
) b USING (source_name)
GROUP BY s.source_name, b.bronze_count;

-- Spot-check AI enrichment on a recent article
SELECT
    source_name,
    title_sv,
    title_en,
    summary_en,
    topic,
    sentiment,
    processed_at
FROM catalog.silver.articles_clean
ORDER BY processed_at DESC
LIMIT 5;

-- Check for articles with missing enrichment (partial AI failure)
SELECT article_url, title_sv, processed_at
FROM catalog.silver.articles_clean
WHERE summary_en IS NULL OR topic IS NULL OR sentiment IS NULL;
```

**Expected**: translations look accurate, `topic` is one of
`energy/climate/policy/markets/LNG/other`, `sentiment` is one of
`positive/negative/neutral/mixed`. Zero rows in the missing-enrichment check.

---

## Step 3 — Daily Gold

```bash
make run-gold-daily
```

**What it does**: groups Silver articles by source for all unprocessed dates,
passes per-source summaries to Llama 3.3 70B via `ai_query()`, writes one row
per day to `{catalog}.gold.daily_insights`. Re-processes dates where new Silver
articles arrived after the Gold row was last generated.

**Verify in Databricks SQL:**

```sql
-- Latest daily insights
SELECT
    insight_date,
    article_count,
    sources_covered,
    top_topics,
    LEFT(insight_en, 500) AS insight_preview,
    generated_at
FROM catalog.gold.daily_insights
ORDER BY insight_date DESC
LIMIT 5;
```

**Expected**: one row per date. `insight_en` should read as coherent analyst
bullet points covering each source's focus for that day.

---

## Running the full pipeline at once

Once you've validated each step individually:

```bash
make run-daily
```

This triggers all three tasks in dependency order (`ingest_bronze` →
`process_silver` → `build_daily_gold`) as a single Databricks job run.

---

## Tips

- **Rerunning Silver is safe** — the MERGE on `article_url` is idempotent.
- **Rerunning Gold is safe** — MERGE on `insight_date` updates existing rows.
  Dates with new Silver articles (processed after the Gold row was generated)
  are automatically re-processed.
- **Bronze is append-only** — rerunning ingest won't create duplicates because
  known URLs are filtered before writing.
- **Watching a live run**: Databricks Workflows UI → select the job →
  click the run to see per-task progress and logs in real time.

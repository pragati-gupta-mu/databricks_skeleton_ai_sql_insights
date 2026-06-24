# Troubleshooting

---

## Checking job run status

```bash
# List recent runs for a job
databricks bundle run --target dev daily_pipeline   # re-trigger
databricks jobs list --output json                  # find job IDs
databricks runs list --job-id <id>                  # run history
databricks runs get-output --run-id <id>            # stdout / error
```

From the Databricks UI: **Workflows → [target] AI Insights Daily Pipeline → Runs**.

---

## Bronze ingestion failures

### No new rows written

- Check the job output for `"no new articles found"` — this is normal if sources
  haven't published since the last run.
- For `hash_scrape` (SVK Ops Report): the page is only updated weekly. A hash
  match is expected most days.
- Verify the source URL is still reachable: `curl -I <listing_url>`.

### `trafilatura` returns `None` / empty body

- The article may be behind a soft paywall or require JavaScript rendering.
  `partial_content = true` is set for rows with `len(body_sv) < 200`.
- Check `article_link_selector` in `sources.json` — the selector may need
  updating if the site's HTML structure changed.

### `feedparser` returns 0 entries / SVK RSS `mismatched tag` warning

- The SVK RSS feed (`https://www.svk.se/feed/`) currently has a malformed XML
  tag at position 10:149 that causes feedparser to return 0 entries every run.
- Workaround: switch the SVK source to `strategy: scrape` in `sources.json`
  with an appropriate `article_link_selector`, or contact SVK to fix their feed.
- Check the feed directly: `curl https://www.svk.se/feed/ | head -20`.

---

## Silver processing failures

### `ai_translate` / `ai_summarize` errors

- These are Databricks-managed Foundation Model API calls. Check
  **Machine Learning → Serving → Foundation Model API** for quota or
  availability issues.
- If a single article causes a persistent error, it will block the entire
  MERGE. Identify it by running the translated CTE interactively in a notebook
  against the suspect `article_url`.

### MERGE produces 0 new Silver rows despite new Bronze rows

- The LEFT ANTI JOIN filters out articles already in Silver. If an article
  was partially processed before a failure, its `article_url` may already exist
  in Silver with NULL enrichment columns.
- Fix: delete the incomplete Silver row, then re-run `02_process_silver.py`.

```sql
DELETE FROM {catalog}.silver.articles_clean WHERE article_url = '<url>';
```

---

## Gold insight failures

### `ai_query()` timeout or empty result

- `ai_query()` calls a Foundation Model synchronously inside a Spark SQL
  aggregation. Long `summaries_joined` strings (many articles) can hit
  context limits.
- Mitigation: add a row limit inside the ordered subquery:
  ```sql
  SELECT * FROM {silver_table}
  WHERE ...
  ORDER BY published_at
  LIMIT 50   -- ← add this
  ```

### Gold table shows duplicate rows

- The MERGE key for `daily_insights` is `insight_date` (one row per day).
  Reruns update existing rows (WHEN MATCHED → UPDATE SET *), so duplicates
  should not appear unless the table was manually modified.
- Check for rows with a NULL `insight_date` caused by articles with a NULL
  `published_at` in Silver.

---

## Bundle / deployment issues

### `databricks bundle validate` fails with "client version required"

The `resources/jobs.yml` anchor `pipeline-env-anchor` must include
`client: "4"` under the environment spec. This is already present — if you
see this error after editing the file, verify the anchor syntax is intact.

### `bundle deploy` uploads but job does not appear in Workflows UI

- In `dev-local` mode, Databricks prefixes job names with `[dev <username>]`.
  Search for your username in the Workflows list.
- Verify the target: `databricks bundle deploy --target dev-local` vs `--target dev`.

### `DATABRICKS_ENVIRONMENT` not set (Makefile targets fail)

Copy `.env.example` to `.env` and set the variable:

```bash
cp .env.example .env
# edit .env: DATABRICKS_ENVIRONMENT=dev-local
```

---

## Querying the tables directly

```sql
-- Bronze: recent ingestions
SELECT source_name, COUNT(*) AS n, MAX(ingested_at) AS last_ingest
FROM {catalog}.bronze.news_articles_raw
GROUP BY source_name ORDER BY last_ingest DESC;

-- Silver: articles missing enrichment (partial AI failure)
SELECT article_url, title_sv, processed_at
FROM {catalog}.silver.articles_clean
WHERE summary_en IS NULL OR topic IS NULL;

-- Gold: check last generated daily insight
SELECT insight_date, sources_covered, article_count, generated_at
FROM {catalog}.gold.daily_insights
ORDER BY insight_date DESC
LIMIT 5;
```

# AI Functions Reference

Databricks AI SQL functions used across the Silver and Gold layers.
All calls are made inside Spark SQL — no external API keys required.

---

## Silver — per-article enrichment (`02_process_silver.py`)

Each new Bronze article goes through four AI calls in a single MERGE statement.
Translation runs once in a CTE; the enrichment CTE references those translated
columns so `ai_translate` is never called twice per article.

| Call | Input | Output column |
|------|-------|---------------|
| `ai_translate(title_sv, 'English')` | Swedish title | `title_en` |
| `ai_translate(body_sv, 'English')` | Swedish body | `body_en` |
| `ai_summarize(body_en, 100)` | English body | `summary_en` |
| `ai_classify(title_en, array(...))` | English title | `topic` |
| `ai_analyze_sentiment(title_en)` | English title | `sentiment` |
| ILIKE string match (no AI) | `title_en \|\| body_en` | `mentioned_entities` |

**Topic classes** (in priority order passed to `ai_classify`):
`energy`, `climate`, `policy`, `markets`, `LNG`, `other`

**Sentiment values** returned by `ai_analyze_sentiment`:
`positive`, `negative`, `neutral`, `mixed`

**Entity detection** (`mentioned_entities ARRAY<STRING>`): no AI call — entity names
from `src/config/entities.json` are matched via `LOWER(...) LIKE '%name%'` against
the concatenation of `title_en` and `body_en`. Returns an array of matched names
(e.g. `["Gasum", "Vattenfall"]`) or an empty array. Rows with at least one match
are also written to `gold.flagged_articles` for competitive intelligence queries.

Entity watchlist (`src/config/entities.json`):
```json
{
  "own_company": "Gasum",
  "competitors": ["Vattenfall", "Fortum"]
}
```
Adding a competitor requires only a config change — no code changes.

---

## Gold — synthesis via `ai_query()` (Llama 3.3 70B)

All Gold insights use `databricks-meta-llama-3-3-70b-instruct`.
Inputs are pre-aggregated using `array_sort` on `struct(published_at, summary_en)`,
guaranteeing chronological order regardless of Spark's internal shuffle order.

### Daily insights (`03_build_daily_gold.py`)

One row per day, all sources combined. Summaries are grouped by source in the prompt
so the output naturally describes what each source covered and highlights cross-source themes.

```
You are an energy industry analyst covering Sweden and the Nordic energy market.
Below are yesterday's energy news summaries grouped by source.
Write 3-5 concise bullet points describing what each source focused on and highlight
any cross-source themes or important developments.
Be specific — mention companies, policy actions, or grid events where relevant.

{Energimyndigheten}:
- {summaries}

{Energinyheter}:
- {summaries}
```

**Entity highlights** (`entity_highlights` column) — only populated when at least one
article that day mentions Gasum or a competitor; `NULL` otherwise:
```
You are an energy industry analyst working at Gasum.
Review these article summaries and provide two things:
1. How is Gasum covered — what actions, statements, or developments are attributed to us?
2. What are our competitors doing — summarize any notable moves by Vattenfall, Fortum.
Be specific. Skip a section if it has no relevant mentions.

Summaries:
- {entity_flagged_summaries}
```

### Weekly insights (`04_build_weekly_gold.py`)

One row per ISO week, all sources combined. Three `ai_query()` calls:

**Cross-source themes** — identifies overlap across sources:
```
You are an energy industry analyst. The following summaries span multiple Swedish
energy news sources for the week of {iso_week}. Identify 2-3 themes that appeared
across more than one source and explain their significance.
```

**Weekly synthesis** — broader narrative:
```
You are a senior energy analyst covering Sweden and Nordic markets.
Write a comprehensive weekly synthesis (5-7 bullet points) of the most important
energy news developments from the week of {iso_week}.
Group related themes, note policy or market shifts, and highlight anything unusual.
```

**Entity highlights** (`entity_highlights` column) — same prompt pattern as daily,
scoped to the week's entity-flagged articles. `NULL` if no mentions that week.

### Monthly insights (`05_build_monthly_gold.py`)

One row per calendar month. Three `ai_query()` calls:

**Sentiment trend** — compares positive/negative/neutral counts to the prior month.
Prior-month counts are joined per `report_month` (not a fixed date offset), so
multi-month backfill runs produce correct comparisons for each month:
```
You are a senior energy analyst. Compare the sentiment distribution of energy news
for {report_month} vs the prior month.
This month: positive={pos_count}, negative={neg_count}, neutral={neu_count}.
Prior month: positive={prior_pos}, negative={prior_neg}, neutral={prior_neu}.
Describe the overall shift in 1-2 sentences.
```

**Deep-dive analysis**:
```
You are a senior energy industry analyst covering Sweden and Nordic markets.
Write a deep-dive monthly analysis (7-10 bullet points) of energy sector developments
for {report_month}. Cover: dominant themes, policy changes, market movements,
grid events, and any notable shifts in sentiment or topics vs typical months.
```

**Entity highlights** (`entity_highlights` column) — same prompt pattern as daily/weekly,
scoped to the month's entity-flagged articles. `NULL` if no mentions that month.

---

## Alert table — `gold.flagged_articles`

Written by `02_process_silver.py` at the end of each Silver MERGE run. Contains every
article where `size(mentioned_entities) > 0`. Deduped on `article_id` — safe to rerun.

| Column | Type | Description |
|--------|------|-------------|
| `article_id` | STRING | SHA-256 of article_url |
| `source_name` | STRING | Source identifier |
| `published_at` | TIMESTAMP | Original publication timestamp |
| `title_en` | STRING | English title |
| `summary_en` | STRING | English summary |
| `mentioned_entities` | ARRAY\<STRING\> | Matched entity names, e.g. `["Gasum", "Vattenfall"]` |
| `flagged_at` | TIMESTAMP | When written to this table |

Query example — recent Gasum mentions across all sources:
```sql
SELECT published_at, source_name, title_en, summary_en
FROM swedish_ai_insights_dev.gold.flagged_articles
WHERE array_contains(mentioned_entities, 'Gasum')
ORDER BY published_at DESC
LIMIT 20
```

---

## Tuning notes

- **Prompt length**: `concat_ws('\n- ', collect_list(summary_en))` can produce very
  long strings on high-volume days. If you hit token limits, add a `LIMIT` inside
  the ordered subquery or switch to `slice(collect_list(...), 1, N)`.
- **Model swap**: replace `'databricks-meta-llama-3-3-70b-instruct'` with any
  Foundation Model endpoint name — e.g. `'databricks-dbrx-instruct'` or a
  custom fine-tuned endpoint registered in Model Serving.
- **Topic taxonomy**: changing the label list in `ai_classify` does not require
  schema changes — `topic` is a free-text STRING column.

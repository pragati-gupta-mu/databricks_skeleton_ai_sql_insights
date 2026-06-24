"""One-time setup script: create catalog schemas and Delta tables.

Run via:
    databricks bundle run setup --target dev
    databricks bundle run setup --target prod
"""

import argparse
import logging
import sys

from pathlib import Path

_SCRIPT_DIR = Path(sys.argv[0]).resolve().parent
sys.path.insert(0, str(_SCRIPT_DIR.parent))
from utils.spark_session import get_spark

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

parser = argparse.ArgumentParser()
parser.add_argument("--catalog", required=True, help="Unity Catalog catalog name")
parser.add_argument("--bronze-schema", default="bronze")
parser.add_argument("--silver-schema", default="silver")
parser.add_argument("--gold-schema", default="gold")
args = parser.parse_args()

catalog = args.catalog
bronze_schema = args.bronze_schema
silver_schema = args.silver_schema
gold_schema = args.gold_schema
spark = get_spark()

logger.info("Setting up tables in catalog: %s", catalog)


def run_ddl(sql: str) -> None:
    logger.info("Running: %s", sql.strip().splitlines()[0])
    spark.sql(sql)


def add_column_if_missing(table: str, col: str, dtype: str, comment: str = "") -> None:
    existing = {f.name.lower() for f in spark.table(table).schema.fields}
    if col.lower() not in existing:
        comment_sql = f" COMMENT '{comment}'" if comment else ""
        run_ddl(f"ALTER TABLE {table} ADD COLUMN {col} {dtype}{comment_sql}")


# ── Bronze ────────────────────────────────────────────────────────────────────
run_ddl(f"""
CREATE TABLE IF NOT EXISTS {catalog}.{bronze_schema}.news_articles_raw (
    ingest_id       STRING       NOT NULL COMMENT 'UUID primary key, generated on ingest',
    source_name     STRING       COMMENT 'Human-readable source name',
    source_url      STRING       COMMENT 'Listing/feed URL used for article discovery',
    article_url     STRING       COMMENT 'Canonical article URL — dedup key in Silver',
    source_type     STRING       COMMENT 'article or weekly_report',
    title_sv        STRING       COMMENT 'Swedish title extracted from article',
    body_sv         STRING       COMMENT 'Full body text in Swedish',
    content_hash    STRING       COMMENT 'SHA-256 of body_sv — used for SVK change detection',
    published_at    TIMESTAMP    COMMENT 'Publication timestamp from source',
    ingested_at     TIMESTAMP    COMMENT 'Pipeline ingest timestamp',
    partial_content BOOLEAN      COMMENT 'True when body_sv < 200 chars (paywall / stub)'
)
USING DELTA
COMMENT 'Raw ingested articles — append-only, never modified after write'
""")

# ── Silver ────────────────────────────────────────────────────────────────────
run_ddl(f"""
CREATE TABLE IF NOT EXISTS {catalog}.{silver_schema}.articles_clean (
    article_id      STRING       NOT NULL COMMENT 'SHA-256 of article_url — stable dedup key',
    source_name     STRING       COMMENT 'Source identifier',
    article_url     STRING       COMMENT 'Canonical article URL',
    published_at    TIMESTAMP    COMMENT 'Original publication timestamp',
    title_sv        STRING       COMMENT 'Original Swedish title',
    body_sv         STRING       COMMENT 'Original Swedish body',
    title_en        STRING       COMMENT 'English translation of title',
    body_en         STRING       COMMENT 'English translation of body',
    summary_en      STRING       COMMENT 'Concise English summary',
    topic           STRING       COMMENT 'Classified topic: energy/climate/policy/markets/LNG/other',
    sentiment       STRING       COMMENT 'Sentiment: positive/negative/neutral/mixed',
    processed_at    TIMESTAMP    COMMENT 'Silver processing timestamp',
    mentioned_entities ARRAY<STRING> COMMENT 'Gasum or competitor names found via ILIKE string match'
)
USING DELTA
COMMENT 'Deduplicated, translated, and AI-enriched articles'
""")

# ── Gold: daily_insights ──────────────────────────────────────────────────────
run_ddl(f"""
CREATE TABLE IF NOT EXISTS {catalog}.{gold_schema}.daily_insights (
    insight_date     DATE          NOT NULL COMMENT 'Date this insight covers — one row per day',
    article_count    INT           COMMENT 'Total articles across all sources that day',
    top_topics       ARRAY<STRING> COMMENT 'Top 5 topics by frequency across all sources',
    sources_covered  ARRAY<STRING> COMMENT 'Sources that had articles that day',
    insight_en       STRING        COMMENT 'AI-generated cross-source daily briefing',
    generated_at     TIMESTAMP     COMMENT 'Insight generation timestamp',
    entity_highlights STRING       COMMENT 'AI summary of Gasum coverage and competitor activity; NULL when no entities mentioned'
)
USING DELTA
COMMENT 'Daily energy insights — one row per day combining all sources'
""")

# ── Gold: weekly_insights ─────────────────────────────────────────────────────
run_ddl(f"""
CREATE TABLE IF NOT EXISTS {catalog}.{gold_schema}.weekly_insights (
    iso_week            STRING    NOT NULL COMMENT 'ISO week, e.g. 2026-W22',
    article_count       INT       COMMENT 'Total articles across all sources',
    sources_covered     ARRAY<STRING> COMMENT 'Active sources this week',
    cross_source_themes STRING    COMMENT 'Themes recurring across multiple sources',
    insight_en          STRING    COMMENT 'AI-generated cross-source weekly synthesis',
    generated_at        TIMESTAMP COMMENT 'Insight generation timestamp',
    entity_highlights   STRING    COMMENT 'AI summary of Gasum coverage and competitor activity; NULL when no entities mentioned'
)
USING DELTA
COMMENT 'Weekly cross-source energy insights'
""")

# ── Gold: monthly_insights ────────────────────────────────────────────────────
run_ddl(f"""
CREATE TABLE IF NOT EXISTS {catalog}.{gold_schema}.monthly_insights (
    report_month        STRING              NOT NULL COMMENT 'Month, e.g. 2026-05',
    article_count       INT                 COMMENT 'Total articles this month',
    topic_distribution  MAP<STRING, INT>    COMMENT 'Topic -> article count',
    sentiment_trend     STRING              COMMENT 'Sentiment shift vs prior month',
    insight_en          STRING              COMMENT 'AI-generated monthly deep-dive analysis',
    generated_at        TIMESTAMP           COMMENT 'Insight generation timestamp',
    entity_highlights   STRING              COMMENT 'AI summary of Gasum coverage and competitor activity; NULL when no entities mentioned'
)
USING DELTA
COMMENT 'Monthly energy trend analysis'
""")

# ── Gold: flagged_articles ────────────────────────────────────────────────────
run_ddl(f"""
CREATE TABLE IF NOT EXISTS {catalog}.{gold_schema}.flagged_articles (
    article_id         STRING     NOT NULL COMMENT 'SHA-256 of article_url — dedup key',
    source_name        STRING     COMMENT 'Source identifier',
    published_at       TIMESTAMP  COMMENT 'Original publication timestamp',
    title_en           STRING     COMMENT 'English title',
    summary_en         STRING     COMMENT 'English summary',
    mentioned_entities ARRAY<STRING> COMMENT 'Which entities were matched',
    flagged_at         TIMESTAMP  COMMENT 'When this row was written'
)
USING DELTA
COMMENT 'Articles mentioning Gasum or watched competitors — queryable alert table'
""")

# ── Migrations: idempotent column additions for existing deployments ──────────
logger.info("Running column migrations")
add_column_if_missing(
    f"{catalog}.{silver_schema}.articles_clean",
    "mentioned_entities",
    "ARRAY<STRING>",
    "Gasum or competitor names found via ILIKE string match",
)
for gold_tbl, col_comment in [
    (
        f"{catalog}.{gold_schema}.daily_insights",
        "AI summary of Gasum coverage and competitor activity; NULL when no entities mentioned",
    ),
    (
        f"{catalog}.{gold_schema}.weekly_insights",
        "AI summary of Gasum coverage and competitor activity; NULL when no entities mentioned",
    ),
    (
        f"{catalog}.{gold_schema}.monthly_insights",
        "AI summary of Gasum coverage and competitor activity; NULL when no entities mentioned",
    ),
]:
    add_column_if_missing(gold_tbl, "entity_highlights", "STRING", col_comment)
logger.info("Migrations complete")

logger.info("Setup complete. All tables created in catalog: %s", catalog)

"""Build weekly Gold insights — one row per ISO week, all sources combined.

Reads the prior calendar week's Silver articles (Mon–Sun), produces:
  - A cross-source synthesis via ai_query() as insight_en
  - A second ai_query() call identifying themes that appeared in 2+ sources
    as cross_source_themes

Run via:
    databricks bundle run weekly_insights --target dev
"""

import argparse
import json
import logging
import sys

from pathlib import Path

_SCRIPT_DIR = Path(sys.argv[0]).resolve().parent
sys.path.insert(0, str(_SCRIPT_DIR.parent))
from utils.spark_session import get_spark

_CONFIG_DIR = _SCRIPT_DIR.parent / "config"
with open(_CONFIG_DIR / "entities.json") as f:
    _entities_cfg = json.load(f)
_own_company = _entities_cfg["own_company"].replace("'", "''")
_competitor_list = ", ".join(c.replace("'", "''") for c in _entities_cfg["competitors"])

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

parser = argparse.ArgumentParser()
parser.add_argument("--catalog", required=True, help="Unity Catalog catalog name")
parser.add_argument("--silver-schema", default="silver")
parser.add_argument("--gold-schema", default="gold")
args = parser.parse_args()

catalog = args.catalog
silver_table = f"{catalog}.{args.silver_schema}.articles_clean"
gold_table = f"{catalog}.{args.gold_schema}.weekly_insights"

spark = get_spark()

insight_sql = f"""
SELECT
    iso_week,
    article_count,
    sources_covered,
    ai_query(
        'databricks-meta-llama-3-3-70b-instruct',
        CONCAT(
            'You are an energy industry analyst. The following summaries span multiple Swedish ',
            'energy news sources for the week of ', iso_week, '. ',
            'Identify 2-3 themes that appeared across more than one source and explain their significance.\\n\\n',
            'Summaries:\\n- ',
            summaries_joined
        )
    ) AS cross_source_themes,
    ai_query(
        'databricks-meta-llama-3-3-70b-instruct',
        CONCAT(
            'You are a senior energy analyst covering Sweden and Nordic markets. ',
            'Write a comprehensive weekly synthesis (5-7 bullet points) of the most important ',
            'energy news developments from the week of ', iso_week, '. ',
            'Group related themes, note policy or market shifts, and highlight anything unusual.\\n\\n',
            'Article summaries:\\n- ',
            summaries_joined
        )
    ) AS insight_en,
    CASE
        WHEN size(entity_summaries) > 0
        THEN ai_query(
            'databricks-meta-llama-3-3-70b-instruct',
            CONCAT(
                'You are an energy industry analyst working at {_own_company}. ',
                'Review these article summaries and provide two things:\\n',
                '1. How is {_own_company} covered — what actions, statements, or developments ',
                'are attributed to us?\\n',
                '2. What are our competitors doing — summarize any notable moves ',
                'by {_competitor_list}.\\n',
                'Be specific. Skip a section if it has no relevant mentions.\\n\\n',
                'Summaries:\\n- ',
                concat_ws('\\n- ', entity_summaries)
            )
        )
        ELSE NULL
    END                                                                   AS entity_highlights,
    current_timestamp() AS generated_at
FROM (
    SELECT
        concat(year(date_trunc('week', published_at)), '-W', lpad(weekofyear(published_at), 2, '0')) AS iso_week,
        COUNT(*)                                                          AS article_count,
        collect_set(source_name)                                          AS sources_covered,
        concat_ws('\\n- ', transform(
            array_sort(
                collect_list(struct(published_at AS ts, summary_en AS s)),
                (a, b) -> CASE WHEN a.ts < b.ts THEN -1 WHEN a.ts > b.ts THEN 1 ELSE 0 END
            ),
            x -> x.s
        ))                                                                AS summaries_joined,
        array_compact(collect_list(
            CASE WHEN size(mentioned_entities) > 0 THEN summary_en END
        ))                                                                AS entity_summaries
    FROM (
        SELECT * FROM {silver_table}
        WHERE summary_en IS NOT NULL
          AND (
              concat(year(date_trunc('week', published_at)), '-W', lpad(weekofyear(published_at), 2, '0')) NOT IN (
                  SELECT iso_week FROM {gold_table}
              )
              OR concat(year(date_trunc('week', published_at)), '-W', lpad(weekofyear(published_at), 2, '0')) IN (
                  SELECT concat(year(date_trunc('week', s.published_at)), '-W', lpad(weekofyear(s.published_at), 2, '0'))
                  FROM {silver_table} s
                  JOIN {gold_table} g ON concat(year(date_trunc('week', s.published_at)), '-W', lpad(weekofyear(s.published_at), 2, '0')) = g.iso_week
                  WHERE s.processed_at > g.generated_at
              )
          )
        ORDER BY published_at
    )
    GROUP BY concat(year(date_trunc('week', published_at)), '-W', lpad(weekofyear(published_at), 2, '0'))
)
"""

logger.info("Building weekly Gold insights for all unprocessed Silver weeks")
df = spark.sql(insight_sql)

df.createOrReplaceTempView("weekly_insights_new")
count = spark.sql("SELECT COUNT(*) AS n FROM weekly_insights_new").collect()[0]["n"]
spark.sql(f"""
MERGE INTO {gold_table} AS target
USING weekly_insights_new AS source
    ON target.iso_week = source.iso_week
WHEN MATCHED     THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *
""")

logger.info("Weekly Gold complete: %d row(s) written to %s", count, gold_table)

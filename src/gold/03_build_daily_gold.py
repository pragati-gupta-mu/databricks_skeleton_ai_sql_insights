"""Build daily Gold insights — one row per day, all sources combined.

Reads yesterday's Silver articles, groups summaries by source, then generates
a single cross-source analyst briefing via ai_query() using Llama 3.3 70B.
The prompt presents each source's summaries separately so the output naturally
describes what each source covered and highlights cross-source themes.

Run via:
    databricks bundle run daily_pipeline --target dev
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
gold_table = f"{catalog}.{args.gold_schema}.daily_insights"

spark = get_spark()

insight_sql = f"""
WITH base AS (
    SELECT * FROM {silver_table}
    WHERE summary_en IS NOT NULL
      AND (
          DATE(published_at) NOT IN (SELECT insight_date FROM {gold_table})
          OR DATE(published_at) IN (
              SELECT DATE(s.published_at)
              FROM {silver_table} s
              JOIN {gold_table} g ON DATE(s.published_at) = g.insight_date
              WHERE s.processed_at > g.generated_at
          )
      )
),
per_source AS (
    SELECT
        DATE(published_at)                               AS insight_date,
        source_name,
        concat_ws('\\n- ', transform(
            array_sort(
                collect_list(struct(published_at AS ts, summary_en AS s)),
                (a, b) -> CASE WHEN a.ts < b.ts THEN -1 WHEN a.ts > b.ts THEN 1 ELSE 0 END
            ),
            x -> x.s
        ))                                               AS source_summaries
    FROM base
    GROUP BY DATE(published_at), source_name
),
daily_totals AS (
    SELECT
        DATE(published_at)                               AS insight_date,
        COUNT(*)                                         AS article_count,
        slice(
            transform(
                array_sort(
                    map_entries(
                        aggregate(
                            collect_list(topic),
                            cast(map() AS MAP<STRING, INT>),
                            (acc, t) -> map_concat(map_filter(acc, (k, v) -> k != t), map(t, coalesce(acc[t], 0) + 1))
                        )
                    ),
                    (a, b) -> cast(b.value - a.value AS INT)
                ),
                e -> e.key
            ),
            1, 5
        )                                                AS top_topics,
        array_compact(collect_list(
            CASE WHEN size(mentioned_entities) > 0 THEN summary_en END
        ))                                               AS entity_summaries
    FROM base
    GROUP BY DATE(published_at)
)
SELECT
    d.insight_date,
    d.article_count,
    d.top_topics,
    collect_set(p.source_name)                           AS sources_covered,
    ai_query(
        'databricks-meta-llama-3-3-70b-instruct',
        CONCAT(
            'You are an energy industry analyst covering Sweden and the Nordic energy market. ',
            'Below are energy news summaries for ', CAST(d.insight_date AS STRING), ' grouped by source. ',
            'Write 3-5 concise bullet points describing what each source focused on and highlight ',
            'any cross-source themes or important developments. ',
            'Be specific — mention companies, policy actions, or grid events where relevant.\\n\\n',
            concat_ws('\\n\\n', collect_list(CONCAT(p.source_name, ':\\n- ', p.source_summaries)))
        )
    ) AS insight_en,
    CASE
        WHEN size(d.entity_summaries) > 0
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
                concat_ws('\\n- ', d.entity_summaries)
            )
        )
        ELSE NULL
    END                                                  AS entity_highlights,
    current_timestamp() AS generated_at
FROM daily_totals d
JOIN per_source p ON d.insight_date = p.insight_date
GROUP BY d.insight_date, d.article_count, d.top_topics, d.entity_summaries
"""

logger.info("Building daily Gold insights for all unprocessed Silver dates")
df = spark.sql(insight_sql)

# MERGE so reruns are idempotent
df.createOrReplaceTempView("daily_insights_new")
count = spark.sql("SELECT COUNT(*) AS n FROM daily_insights_new").collect()[0]["n"]
spark.sql(f"""
MERGE INTO {gold_table} AS target
USING daily_insights_new AS source
    ON target.insight_date = source.insight_date
WHEN MATCHED     THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *
""")

logger.info("Daily Gold complete: %d row(s) written to %s", count, gold_table)

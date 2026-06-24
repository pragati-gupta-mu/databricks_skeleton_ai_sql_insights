"""Build monthly Gold insights — one row per calendar month.

Reads the prior month's Silver articles and produces:
  - topic_distribution: MAP<topic, article_count>
  - sentiment_trend: qualitative shift vs prior month
  - insight_en: deep-dive monthly analysis via ai_query()

Run via:
    databricks bundle run monthly_insights --target dev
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
gold_table = f"{catalog}.{args.gold_schema}.monthly_insights"

spark = get_spark()

insight_sql = f"""
WITH current_month AS (
    SELECT * FROM {silver_table}
    WHERE summary_en IS NOT NULL
      AND (
          date_format(published_at, 'yyyy-MM') NOT IN (
              SELECT report_month FROM {gold_table}
          )
          OR date_format(published_at, 'yyyy-MM') IN (
              SELECT date_format(s.published_at, 'yyyy-MM')
              FROM {silver_table} s
              JOIN {gold_table} g ON date_format(s.published_at, 'yyyy-MM') = g.report_month
              WHERE s.processed_at > g.generated_at
          )
      )
),
prior_month_sentiment AS (
    SELECT
        date_format(add_months(to_date(concat(date_format(published_at, 'yyyy-MM'), '-01')), 1), 'yyyy-MM') AS next_month,
        SUM(CASE WHEN sentiment = 'positive' THEN 1 ELSE 0 END) AS prior_pos,
        SUM(CASE WHEN sentiment = 'negative' THEN 1 ELSE 0 END) AS prior_neg,
        SUM(CASE WHEN sentiment = 'neutral'  THEN 1 ELSE 0 END) AS prior_neu
    FROM {silver_table}
    GROUP BY date_format(add_months(to_date(concat(date_format(published_at, 'yyyy-MM'), '-01')), 1), 'yyyy-MM')
)
SELECT
    report_month,
    article_count,
    topic_distribution,
    ai_query(
        'databricks-meta-llama-3-3-70b-instruct',
        CONCAT(
            'You are a senior energy analyst. Compare the sentiment distribution of energy news ',
            'for ', report_month, ' vs the prior month. ',
            'This month: positive=', pos_count, ', negative=', neg_count, ', neutral=', neu_count, '. ',
            'Prior month: positive=', COALESCE(prior_pos, 0), ', negative=', COALESCE(prior_neg, 0), ', neutral=', COALESCE(prior_neu, 0), '. ',
            'Describe the overall shift in 1-2 sentences.'
        )
    ) AS sentiment_trend,
    ai_query(
        'databricks-meta-llama-3-3-70b-instruct',
        CONCAT(
            'You are a senior energy industry analyst covering Sweden and Nordic markets. ',
            'Write a deep-dive monthly analysis (7-10 bullet points) of energy sector developments ',
            'for ', report_month, '. Cover: dominant themes, policy changes, market movements, ',
            'grid events, and any notable shifts in sentiment or topics vs typical months.\\n\\n',
            'Article summaries (chronological):\\n- ',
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
    END                                                      AS entity_highlights,
    current_timestamp() AS generated_at
FROM (
    SELECT
        date_format(published_at, 'yyyy-MM')               AS report_month,
        COUNT(*)                                            AS article_count,
        aggregate(
            collect_list(topic),
            cast(map() AS MAP<STRING, INT>),
            (acc, t) -> map_concat(map_filter(acc, (k, v) -> k != t), map(t, coalesce(acc[t], 0) + 1))
        )                                                   AS topic_distribution,
        SUM(CASE WHEN sentiment = 'positive' THEN 1 ELSE 0 END) AS pos_count,
        SUM(CASE WHEN sentiment = 'negative' THEN 1 ELSE 0 END) AS neg_count,
        SUM(CASE WHEN sentiment = 'neutral'  THEN 1 ELSE 0 END) AS neu_count,
        concat_ws('\\n- ', transform(
            array_sort(
                collect_list(struct(published_at AS ts, summary_en AS s)),
                (a, b) -> CASE WHEN a.ts < b.ts THEN -1 WHEN a.ts > b.ts THEN 1 ELSE 0 END
            ),
            x -> x.s
        ))                                                   AS summaries_joined,
        array_compact(collect_list(
            CASE WHEN size(mentioned_entities) > 0 THEN summary_en END
        ))                                                   AS entity_summaries
    FROM current_month
    GROUP BY date_format(published_at, 'yyyy-MM')
)
LEFT JOIN prior_month_sentiment ON prior_month_sentiment.next_month = report_month
"""

logger.info("Building monthly Gold insights for all unprocessed Silver months")
df = spark.sql(insight_sql)

df.createOrReplaceTempView("monthly_insights_new")
count = spark.sql("SELECT COUNT(*) AS n FROM monthly_insights_new").collect()[0]["n"]
spark.sql(f"""
MERGE INTO {gold_table} AS target
USING monthly_insights_new AS source
    ON target.report_month = source.report_month
WHEN MATCHED     THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *
""")

logger.info("Monthly Gold complete: %d row(s) written to %s", count, gold_table)

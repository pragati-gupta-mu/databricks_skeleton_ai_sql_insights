"""Silver processing — translate, enrich, and MERGE new Bronze articles into Silver.

AI function pattern:
  - CTE 'translated': calls ai_translate() ONCE per article for title and body.
  - CTE 'enriched': calls ai_summarize/ai_classify/ai_analyze_sentiment using
    the already-translated columns — no duplicate translation calls.
  - LEFT ANTI JOIN used instead of NOT IN for performance at scale.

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
_all_entities = [_entities_cfg["own_company"]] + _entities_cfg["competitors"]
_entity_cases = ",\n            ".join(
    f"IF(LOWER(COALESCE(title_en,'') || ' ' || COALESCE(body_en,'')) LIKE '%{e.lower().replace(chr(39), chr(39)+chr(39))}%', '{e.replace(chr(39), chr(39)+chr(39))}', NULL)"
    for e in _all_entities
)
_mentioned_entities_expr = f"array_compact(array(\n            {_entity_cases}\n        ))"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

parser = argparse.ArgumentParser()
parser.add_argument("--catalog", required=True, help="Unity Catalog catalog name")
parser.add_argument("--bronze-schema", default="bronze")
parser.add_argument("--silver-schema", default="silver")
parser.add_argument("--gold-schema", default="gold")
args = parser.parse_args()

catalog = args.catalog
bronze_table = f"{catalog}.{args.bronze_schema}.news_articles_raw"
silver_table = f"{catalog}.{args.silver_schema}.articles_clean"

spark = get_spark()

merge_sql = f"""
MERGE INTO {silver_table} AS target
USING (
    WITH translated AS (
        SELECT
            b.source_name,
            b.article_url,
            b.published_at,
            b.title_sv,
            b.body_sv,
            COALESCE(ai_translate(b.title_sv, 'English'), b.title_sv)               AS title_en,
            COALESCE(ai_translate(b.body_sv,  'English'), b.body_sv)                AS body_en
        FROM {bronze_table} b
        LEFT ANTI JOIN {silver_table} s
            ON b.article_url = s.article_url
        WHERE b.body_sv IS NOT NULL
          AND b.body_sv != ''
    ),
    enriched AS (
        SELECT
            sha2(article_url, 256)                                                   AS article_id,
            source_name,
            article_url,
            published_at,
            title_sv,
            body_sv,
            title_en,
            body_en,
            COALESCE(ai_summarize(body_en, 100), LEFT(body_en, 200))                AS summary_en,
            COALESCE(
                ai_classify(
                    title_en,
                    array('energy', 'climate', 'policy', 'markets', 'LNG', 'other')
                ), 'other')                                                          AS topic,
            COALESCE(ai_analyze_sentiment(title_en), 'neutral')                     AS sentiment,
            {_mentioned_entities_expr}                                               AS mentioned_entities,
            current_timestamp()                                                      AS processed_at
        FROM translated
    )
    SELECT * FROM enriched
) AS source
ON target.article_url = source.article_url
WHEN NOT MATCHED THEN INSERT *
"""

logger.info("Running Silver MERGE from %s -> %s", bronze_table, silver_table)
spark.sql(merge_sql)

count = spark.sql(f"SELECT COUNT(*) AS n FROM {silver_table}").collect()[0]["n"]
logger.info("Silver processing complete. Total rows in Silver: %d", count)

gold_flagged_table = f"{catalog}.{args.gold_schema}.flagged_articles"
# NOTE: Silver MERGE is insert-only — pre-existing articles keep their mentioned_entities
# value permanently. If entities.json gains new entries, historical articles will not be
# retroactively flagged. A manual backfill UPDATE on Silver is needed to cover prior articles.
spark.sql(f"""
MERGE INTO {gold_flagged_table} AS target
USING (
    SELECT article_id, source_name, published_at, title_en, summary_en,
           mentioned_entities, current_timestamp() AS flagged_at
    FROM {silver_table}
    WHERE size(mentioned_entities) > 0
) AS source
ON target.article_id = source.article_id
WHEN NOT MATCHED THEN INSERT *
""")
flagged_count = spark.sql(f"SELECT COUNT(*) AS n FROM {gold_flagged_table}").collect()[0]["n"]
logger.info("Flagged articles table updated. Total flagged: %d", flagged_count)

"""Post-pipeline SQL validation — asserts data quality after each pipeline stage.

Raises ValueError on any failed check so Databricks Workflows marks the task red.

Run via:
    databricks bundle run daily_pipeline --only validate --target dev-local
    databricks bundle run weekly_insights --only validate --target dev-local
    databricks bundle run monthly_insights --only validate --target dev-local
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
parser.add_argument("--catalog", required=True)
parser.add_argument("--bronze-schema", default="bronze")
parser.add_argument("--silver-schema", default="silver")
parser.add_argument("--gold-schema", default="gold")
parser.add_argument("--stage", required=True, choices=["daily", "weekly", "monthly"])
args = parser.parse_args()

catalog = args.catalog
bronze = f"{catalog}.{args.bronze_schema}.news_articles_raw"
silver = f"{catalog}.{args.silver_schema}.articles_clean"
daily_gold = f"{catalog}.{args.gold_schema}.daily_insights"
weekly_gold = f"{catalog}.{args.gold_schema}.weekly_insights"
monthly_gold = f"{catalog}.{args.gold_schema}.monthly_insights"

spark = get_spark()


def _count(table: str, where: str) -> int:
    return spark.sql(f"SELECT COUNT(*) AS n FROM {table} WHERE {where}").collect()[0]["n"]


def assert_min_rows(table: str, where: str, min_count: int, message: str) -> None:
    n = _count(table, where)
    if n < min_count:
        raise ValueError(
            f"VALIDATION FAILED [{table.split('.')[-1]}]: {message} " f"(got {n}, expected >= {min_count})"
        )
    logger.info("OK [%s] %s — %d row(s)", table.split(".")[-1], message, n)


def assert_no_nulls(table: str, where: str, columns: list[str], message: str) -> None:
    null_checks = " OR ".join(f"{c} IS NULL" for c in columns)
    n = _count(table, f"({where}) AND ({null_checks})")
    if n > 0:
        raise ValueError(f"VALIDATION FAILED [{table.split('.')[-1]}]: {message} ({n} affected row(s))")
    logger.info("OK [%s] %s — no nulls", table.split(".")[-1], message)


def assert_valid_values(table: str, where: str, column: str, allowed: list[str]) -> None:
    quoted = ", ".join(f"'{v}'" for v in allowed)
    n = _count(table, f"({where}) AND {column} NOT IN ({quoted})")
    if n > 0:
        raise ValueError(
            f"VALIDATION FAILED [{table.split('.')[-1]}]: {column} has {n} row(s) "
            f"with unexpected values (allowed: {allowed})"
        )
    logger.info("OK [%s] %s values valid", table.split(".")[-1], column)


logger.info("Running '%s' validation against catalog: %s", args.stage, catalog)

if args.stage == "daily":
    assert_min_rows(
        bronze,
        "DATE(ingested_at) = CURRENT_DATE()",
        1,
        "No articles ingested today",
    )
    assert_no_nulls(
        silver,
        "DATE(processed_at) = CURRENT_DATE()",
        ["title_en", "summary_en", "topic", "sentiment"],
        "Silver enrichment incomplete for today's articles",
    )
    assert_no_nulls(
        silver,
        "DATE(processed_at) = CURRENT_DATE()",
        ["mentioned_entities"],
        "mentioned_entities is NULL — should be [] not NULL",
    )
    assert_valid_values(
        silver,
        "DATE(processed_at) = CURRENT_DATE()",
        "sentiment",
        ["positive", "negative", "neutral", "mixed"],
    )
    assert_no_nulls(
        daily_gold,
        "insight_date = CURRENT_DATE() - INTERVAL 1 DAY",
        ["insight_en"],
        "Daily Gold insight_en missing for yesterday",
    )

elif args.stage == "weekly":
    iso_week = spark.sql(
        "SELECT concat("
        "  year(date_trunc('week', current_date() - INTERVAL 7 DAYS)), '-W',"
        "  lpad(weekofyear(current_date() - INTERVAL 7 DAYS), 2, '0')"
        ") AS w"
    ).collect()[0]["w"]
    assert_min_rows(
        weekly_gold,
        f"iso_week = '{iso_week}'",
        1,
        f"No weekly Gold row for {iso_week}",
    )
    assert_no_nulls(
        weekly_gold,
        f"iso_week = '{iso_week}'",
        ["insight_en"],
        f"Weekly Gold insight_en missing for {iso_week}",
    )

elif args.stage == "monthly":
    report_month = spark.sql("SELECT date_format(add_months(current_date(), -1), 'yyyy-MM') AS m").collect()[0]["m"]
    assert_min_rows(
        monthly_gold,
        f"report_month = '{report_month}'",
        1,
        f"No monthly Gold row for {report_month}",
    )
    assert_no_nulls(
        monthly_gold,
        f"report_month = '{report_month}'",
        ["insight_en"],
        f"Monthly Gold insight_en missing for {report_month}",
    )

logger.info("All '%s' validation checks passed.", args.stage)

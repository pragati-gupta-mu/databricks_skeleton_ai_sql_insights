from __future__ import annotations

import logging

from pyspark.sql import SparkSession
from pyspark.sql.types import (
    BooleanType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)

logger = logging.getLogger(__name__)

BRONZE_SCHEMA = StructType(
    [
        StructField("ingest_id", StringType(), nullable=False),
        StructField("source_name", StringType(), nullable=True),
        StructField("source_url", StringType(), nullable=True),
        StructField("article_url", StringType(), nullable=True),
        StructField("source_type", StringType(), nullable=True),
        StructField("title_sv", StringType(), nullable=True),
        StructField("body_sv", StringType(), nullable=True),
        StructField("content_hash", StringType(), nullable=True),
        StructField("published_at", TimestampType(), nullable=True),
        StructField("ingested_at", TimestampType(), nullable=True),
        StructField("partial_content", BooleanType(), nullable=True),
    ]
)


def get_known_urls(spark: SparkSession, table: str) -> set[str]:
    """Return the set of article_url values already in a Delta table.

    Returns an empty set if the table does not yet exist.
    """
    try:
        rows = spark.sql(f"SELECT DISTINCT article_url FROM {table}").collect()
        return {r["article_url"] for r in rows if r["article_url"]}
    except Exception as e:
        logger.warning("Could not read known URLs from %s: %s", table, e)
        return set()


def get_latest_hash(spark: SparkSession, table: str, source_name: str) -> str | None:
    """Return the most recent content_hash for a given source (used by hash_scrape)."""
    try:
        rows = spark.sql(
            f"""
            SELECT content_hash
            FROM {table}
            WHERE source_name = '{source_name}'
            ORDER BY ingested_at DESC
            LIMIT 1
            """
        ).collect()
        return rows[0]["content_hash"] if rows else None
    except Exception as e:
        logger.warning("Could not read latest hash from %s: %s", table, e)
        return None


def append_to_bronze(spark: SparkSession, rows: list[dict], table: str) -> None:
    """Append a list of row dicts to the Bronze Delta table."""
    if not rows:
        logger.info("No rows to append to %s", table)
        return

    df = spark.createDataFrame(rows, schema=BRONZE_SCHEMA)
    df.write.mode("append").saveAsTable(table)
    logger.info("Appended %d rows to %s", len(rows), table)

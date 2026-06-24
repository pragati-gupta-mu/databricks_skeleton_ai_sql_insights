"""Bronze ingestion — all 4 sources.

Strategies:
  rss         — SVK main site: feedparser, then trafilatura for full body
  hash_scrape — SVK ops report: trafilatura, SHA-256 change detection
  scrape      — Energinyheter, Energimyndigheten: BeautifulSoup + trafilatura

Run via:
    databricks bundle run daily_pipeline --target dev
"""

import argparse
import hashlib
import json
import logging
import sys
import time
import uuid
from datetime import datetime, timezone

from pathlib import Path

_SCRIPT_DIR = Path(sys.argv[0]).resolve().parent
sys.path.insert(0, str(_SCRIPT_DIR.parent))
from utils.delta_helpers import append_to_bronze, get_known_urls, get_latest_hash
from utils.rss_reader import fetch_rss_entries
from utils.scraper import (
    discover_article_urls,
    fetch_article_body,
    fetch_article_content,
)
from utils.spark_session import get_spark

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

parser = argparse.ArgumentParser()
parser.add_argument("--catalog", required=True, help="Unity Catalog catalog name")
parser.add_argument("--bronze-schema", default="bronze")
args = parser.parse_args()

catalog = args.catalog
bronze_table = f"{catalog}.{args.bronze_schema}.news_articles_raw"

spark = get_spark()

# Load source configs
config_path = str(_SCRIPT_DIR.parent / "config" / "sources.json")
with open(config_path) as f:
    sources = json.load(f)["sources"]

known_urls = get_known_urls(spark, bronze_table)
logger.info("Known URLs in Bronze: %d", len(known_urls))

rows = []
now = datetime.now(tz=timezone.utc)


def _make_row(
    source: dict,
    article_url: str,
    title_sv: str,
    body_sv: str,
    published_at: datetime,
) -> dict:
    body = body_sv or ""
    return {
        "ingest_id": str(uuid.uuid4()),
        "source_name": source["name"],
        "source_url": source.get("rss_url") or source.get("listing_url") or source.get("url", ""),
        "article_url": article_url,
        "source_type": source["source_type"],
        "title_sv": title_sv,
        "body_sv": body,
        "content_hash": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        "published_at": published_at,
        "ingested_at": now,
        "partial_content": len(body) < 200,
    }


for source in sources:
    strategy = source["strategy"]
    logger.info("Processing source: %s (%s)", source["name"], strategy)

    # ── RSS (SVK main site) ───────────────────────────────────────────────────
    if strategy == "rss":
        entries = fetch_rss_entries(source["rss_url"])
        new_entries = [e for e in entries if e["url"] not in known_urls]
        logger.info("%s: %d new entries", source["name"], len(new_entries))

        for entry in new_entries:
            body = fetch_article_body(entry["url"])
            rows.append(
                _make_row(
                    source=source,
                    article_url=entry["url"],
                    title_sv=entry["title"],
                    body_sv=body or "",
                    published_at=entry["published_at"],
                )
            )
            time.sleep(1.0)

    # ── Hash-based scrape (SVK operations report) ─────────────────────────────
    elif strategy == "hash_scrape":
        body = fetch_article_body(source["url"])
        if body is None:
            logger.warning("%s: could not fetch page, skipping", source["name"])
            continue

        content_hash = hashlib.sha256(body.encode("utf-8")).hexdigest()
        latest_hash = get_latest_hash(spark, bronze_table, source["name"])

        if latest_hash == content_hash:
            logger.info("%s: page unchanged (hash match), skipping", source["name"])
            continue

        rows.append(
            _make_row(
                source=source,
                article_url=source["url"],
                title_sv=source["name"],
                body_sv=body,
                published_at=now,
            )
        )
        logger.info("%s: page changed, ingesting new version", source["name"])

    # ── Listing-page scrape (Energinyheter, Energimyndigheten) ────────────────
    elif strategy == "scrape":
        new_urls = discover_article_urls(source, known_urls)
        logger.info("%s: %d new article URLs", source["name"], len(new_urls))

        for url in new_urls:
            title, body, pub_date = fetch_article_content(url)
            rows.append(
                _make_row(
                    source=source,
                    article_url=url,
                    title_sv=title or "",
                    body_sv=body or "",
                    published_at=pub_date or now,
                )
            )
            time.sleep(1.5)

    else:
        logger.warning("Unknown strategy '%s' for source %s", strategy, source["name"])

# ── Write to Bronze ───────────────────────────────────────────────────────────
if rows:
    append_to_bronze(spark, rows, bronze_table)
    logger.info("Ingestion complete: %d new rows written to %s", len(rows), bronze_table)
else:
    logger.info("Ingestion complete: no new articles found")

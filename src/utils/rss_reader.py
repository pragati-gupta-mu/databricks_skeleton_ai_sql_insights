from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

import feedparser

logger = logging.getLogger(__name__)


def fetch_rss_entries(rss_url: str) -> list[dict[str, Any]]:
    """Parse an RSS feed and return a list of article dicts.

    Each dict has: url, title, published_at.
    """
    feed = feedparser.parse(rss_url)

    if feed.bozo:
        logger.warning("RSS parse warning for %s: %s", rss_url, feed.bozo_exception)

    entries = []
    for entry in feed.entries:
        url = entry.get("link", "").strip()
        if not url:
            continue

        title = entry.get("title", "").strip()

        published_at = None
        if hasattr(entry, "published_parsed") and entry.published_parsed:
            try:
                published_at = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
            except Exception:
                pass
        if published_at is None:
            published_at = datetime.now(tz=timezone.utc)

        entries.append({"url": url, "title": title, "published_at": published_at})

    logger.info("Fetched %d entries from %s", len(entries), rss_url)
    return entries

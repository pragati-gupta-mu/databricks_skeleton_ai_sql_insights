from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
import trafilatura
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

HEADERS = {"User-Agent": ("GasumEnergyInsightsBot/1.0 " "(research pipeline; contact: pragati.gupta@solita.fi)")}
REQUEST_TIMEOUT = 15


def discover_article_urls(
    source_cfg: dict[str, Any],
    known_urls: set[str],
) -> list[str]:
    """Discover new article URLs from a listing page.

    Paginates until max_pages is reached or no new URLs are found on a page.
    Returns URLs not already present in known_urls.
    """
    listing_url: str = source_cfg["listing_url"]
    selector: str = source_cfg["article_link_selector"]
    pagination_param: str = source_cfg.get("pagination_param", "page")
    max_pages: int = source_cfg.get("max_pages", 5)
    base_url = f"{urlparse(listing_url).scheme}://{urlparse(listing_url).netloc}"

    new_urls: list[str] = []

    for page_num in range(1, max_pages + 1):
        url = listing_url if page_num == 1 else f"{listing_url}?{pagination_param}={page_num}"
        try:
            resp = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
        except requests.RequestException as e:
            logger.warning("Failed to fetch listing page %s: %s", url, e)
            break

        soup = BeautifulSoup(resp.text, "lxml")
        links = soup.select(selector)
        page_new = []

        for tag in links:
            href = tag.get("href", "").strip()
            if not href:
                continue
            full_url = href if href.startswith("http") else urljoin(base_url, href)
            if full_url not in known_urls and full_url not in new_urls:
                page_new.append(full_url)

        if not page_new:
            break

        new_urls.extend(page_new)
        logger.debug("Page %d: found %d new URLs from %s", page_num, len(page_new), url)

    logger.info("Discovered %d new article URLs from %s", len(new_urls), listing_url)
    return new_urls


def _parse_date_from_url(url: str) -> datetime | None:
    """Try to extract a publication date from common URL patterns."""
    # YYYYMMDD  e.g. /20240610/
    m = re.search(r"/(\d{4})(\d{2})(\d{2})/", url)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=timezone.utc)
        except ValueError:
            pass
    # YYYY/MM/DD  e.g. /2024/06/10/
    m = re.search(r"/(\d{4})/(\d{2})/(\d{2})/", url)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=timezone.utc)
        except ValueError:
            pass
    return None


def _parse_date_from_html(soup: BeautifulSoup) -> datetime | None:
    """Try to extract a publication date from <time> or Open Graph meta tags."""
    tag = soup.find("time", attrs={"datetime": True})
    if tag:
        try:
            return datetime.fromisoformat(tag["datetime"].replace("Z", "+00:00"))
        except (ValueError, TypeError):
            pass
    meta = soup.find("meta", attrs={"property": "article:published_time"})
    if meta and meta.get("content"):
        try:
            return datetime.fromisoformat(meta["content"].replace("Z", "+00:00"))
        except (ValueError, TypeError):
            pass
    return None


def fetch_article_content(url: str) -> tuple[str | None, str | None, datetime | None]:
    """Fetch title, body, and publication date from an article URL in a single request.

    Returns (title_sv, body_sv, published_at). Any value may be None on failure.
    published_at is parsed from the URL or HTML; caller should fall back to ingestion time.
    """
    try:
        resp = requests.get(
            url,
            headers={**HEADERS, "Accept-Encoding": "gzip, deflate"},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        html = resp.text

        body = trafilatura.extract(html, include_comments=False, include_tables=False)
        if not body:
            body = trafilatura.extract(html, include_comments=False, include_tables=True, favor_recall=True)

        soup = BeautifulSoup(html, "lxml")
        h1 = soup.find("h1")
        title = h1.get_text(strip=True) if h1 else None
        if not title:
            tag = soup.find("title")
            title = tag.get_text(strip=True) if tag else None

        published_at = _parse_date_from_url(url) or _parse_date_from_html(soup)

        return title, body.strip() if body else None, published_at
    except Exception as e:
        logger.warning("fetch_article_content failed for %s: %s", url, e)
        return None, None, None


def fetch_article_body(url: str) -> str | None:
    """Fetch and extract the main body text from a URL using trafilatura.

    Returns None if extraction fails.
    """
    try:
        # Fetch with requests to avoid ZSTD decompression issues in some environments
        resp = requests.get(
            url,
            headers={**HEADERS, "Accept-Encoding": "gzip, deflate"},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        html = resp.text
        text = trafilatura.extract(html, include_comments=False, include_tables=False)
        if text:
            return text.strip()
        # favor_recall=True for pages trafilatura is cautious about (e.g. SVK ops report)
        text = trafilatura.extract(html, include_comments=False, include_tables=True, favor_recall=True)
        if text:
            return text.strip()
        logger.warning("trafilatura: no text extracted from %s", url)
        return None
    except Exception as e:
        logger.warning("fetch_article_body failed for %s: %s", url, e)
        return None

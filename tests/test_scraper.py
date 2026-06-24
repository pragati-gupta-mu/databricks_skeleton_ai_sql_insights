from datetime import timezone

import responses as responses_lib

from src.utils.scraper import (
    discover_article_urls,
    fetch_article_body,
    fetch_article_content,
)

# ── discover_article_urls ────────────────────────────────────────────────────


@responses_lib.activate
def test_discover_finds_new_article_links():
    source_cfg = {
        "listing_url": "https://example.com/news/",
        "article_link_selector": "a[href*='/20']",
        "max_pages": 1,
    }
    html = "<html><body>" '<a href="/20240610/article-1">A1</a>' '<a href="/20240611/article-2">A2</a>' "</body></html>"
    responses_lib.add(responses_lib.GET, "https://example.com/news/", body=html, status=200)

    result = discover_article_urls(source_cfg, set())

    assert "https://example.com/20240610/article-1" in result
    assert "https://example.com/20240611/article-2" in result
    assert len(result) == 2


@responses_lib.activate
def test_discover_skips_known_urls():
    source_cfg = {
        "listing_url": "https://example.com/news/",
        "article_link_selector": "a[href*='/20']",
        "max_pages": 1,
    }
    html = "<html><body>" '<a href="/20240610/article-1">A1</a>' '<a href="/20240611/article-2">A2</a>' "</body></html>"
    responses_lib.add(responses_lib.GET, "https://example.com/news/", body=html, status=200)

    result = discover_article_urls(source_cfg, {"https://example.com/20240610/article-1"})

    assert len(result) == 1
    assert "https://example.com/20240611/article-2" in result


@responses_lib.activate
def test_discover_stops_and_returns_empty_on_http_error():
    source_cfg = {
        "listing_url": "https://example.com/news/",
        "article_link_selector": "a[href*='/20']",
        "max_pages": 3,
    }
    responses_lib.add(responses_lib.GET, "https://example.com/news/", status=500)

    result = discover_article_urls(source_cfg, set())

    assert result == []


@responses_lib.activate
def test_discover_stops_when_page_yields_no_new_urls():
    source_cfg = {
        "listing_url": "https://example.com/news/",
        "article_link_selector": "a[href*='/20']",
        "max_pages": 3,
    }
    html_p1 = "<html><body><a href='/20240610/a1'>A1</a></body></html>"
    html_p2 = "<html><body><a href='/20240610/a1'>A1</a></body></html>"  # same URL — no new
    responses_lib.add(responses_lib.GET, "https://example.com/news/", body=html_p1, status=200)
    responses_lib.add(responses_lib.GET, "https://example.com/news/?page=2", body=html_p2, status=200)

    result = discover_article_urls(source_cfg, set())

    assert len(result) == 1
    assert "https://example.com/20240610/a1" in result


# ── fetch_article_body ───────────────────────────────────────────────────────


@responses_lib.activate
def test_fetch_article_body_returns_text():
    html = """
    <html><body>
    <article>
    <h1>Sweden announces new energy policy changes</h1>
    <p>Sweden has announced sweeping new energy policy changes that will significantly affect grid
    operations across the entire Nordic region. The new regulations set strict requirements for
    renewable energy integration and mandate modernisation of aging transmission infrastructure.</p>
    <p>The policy covers both onshore and offshore wind expansion, targeting a doubling of installed
    capacity by 2030. Grid operators will be required to publish real-time balancing data and
    cooperate with neighbouring countries on cross-border capacity allocation.</p>
    <p>Industry stakeholders welcomed the long-term certainty the policy provides, while raising
    concerns about the pace of permitting reform. Environmental groups praised the renewable targets
    but called for stronger protections around sensitive ecological areas during construction.</p>
    <p>The Swedish Energy Markets Inspectorate will oversee implementation and publish annual
    progress reports starting in 2025, with binding milestones reviewed every two years.</p>
    </article>
    </body></html>
    """
    responses_lib.add(responses_lib.GET, "https://example.com/article-1", body=html, status=200)

    result = fetch_article_body("https://example.com/article-1")

    assert result is not None
    assert len(result) > 0


@responses_lib.activate
def test_fetch_article_body_returns_none_on_http_error():
    responses_lib.add(responses_lib.GET, "https://example.com/article-bad", status=404)

    result = fetch_article_body("https://example.com/article-bad")

    assert result is None


# ── fetch_article_content ────────────────────────────────────────────────────


@responses_lib.activate
def test_fetch_article_content_extracts_title_body_and_date_from_url():
    html = """
    <html><head><title>Energy news</title></head><body>
    <h1>New energy policy announced</h1>
    <article>
    <p>Sweden has announced a comprehensive new energy policy that will reshape grid operations and
    renewable energy investment across the Nordic region for the next decade. The announcement came
    after months of stakeholder consultation involving utilities, regulators, and environmental groups.</p>
    <p>The policy covers renewable energy targets, grid stability obligations, and cross-border
    capacity agreements with Norway, Finland, and Denmark. Transmission system operators must
    publish detailed annual investment plans aligned with the new targets.</p>
    <p>Financial incentives for battery storage and demand response programs are included in the
    package, with a dedicated funding envelope of several billion kronor over five years. The
    government expects private investment to follow as regulatory certainty improves.</p>
    <p>Implementation will be phased, with the first set of obligations taking effect in early 2025
    and the full framework in force by 2027. The Swedish Energy Markets Inspectorate will monitor
    compliance and has the authority to impose penalties for persistent non-compliance.</p>
    </article>
    </body></html>
    """
    responses_lib.add(responses_lib.GET, "https://example.com/20240610/policy-article", body=html, status=200)

    title, body, published_at = fetch_article_content("https://example.com/20240610/policy-article")

    assert title == "New energy policy announced"
    assert body is not None and len(body) > 0
    assert published_at is not None
    assert published_at.year == 2024
    assert published_at.month == 6
    assert published_at.day == 10
    assert published_at.tzinfo == timezone.utc


@responses_lib.activate
def test_fetch_article_content_returns_nones_on_http_error():
    responses_lib.add(responses_lib.GET, "https://example.com/bad-article", status=500)

    title, body, published_at = fetch_article_content("https://example.com/bad-article")

    assert title is None
    assert body is None
    assert published_at is None

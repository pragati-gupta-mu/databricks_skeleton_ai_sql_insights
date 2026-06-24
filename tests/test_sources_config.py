import json
from pathlib import Path

_SOURCES_PATH = Path(__file__).parent.parent / "src" / "config" / "sources.json"
_VALID_STRATEGIES = {"rss", "scrape", "hash_scrape"}
_VALID_SOURCE_TYPES = {"article", "weekly_report"}
_SCRAPE_REQUIRED = {"listing_url", "article_link_selector", "max_pages"}


def _load():
    with open(_SOURCES_PATH) as f:
        return json.load(f)["sources"]


def test_sources_json_loads_and_is_non_empty():
    assert len(_load()) > 0


def test_all_sources_have_top_level_fields():
    for source in _load():
        assert "name" in source, f"missing 'name' in {source}"
        assert "strategy" in source, f"missing 'strategy' in {source['name']}"
        assert "source_type" in source, f"missing 'source_type' in {source['name']}"


def test_all_strategies_are_recognised():
    for source in _load():
        assert source["strategy"] in _VALID_STRATEGIES, f"{source['name']} has unknown strategy '{source['strategy']}'"


def test_all_source_types_are_recognised():
    for source in _load():
        assert (
            source["source_type"] in _VALID_SOURCE_TYPES
        ), f"{source['name']} has unknown source_type '{source['source_type']}'"


def test_rss_sources_have_rss_url():
    for source in _load():
        if source["strategy"] == "rss":
            assert "rss_url" in source, f"{source['name']} missing rss_url"


def test_scrape_sources_have_required_fields():
    for source in _load():
        if source["strategy"] == "scrape":
            for field in _SCRAPE_REQUIRED:
                assert field in source, f"{source['name']} missing '{field}'"
            assert isinstance(source["max_pages"], int) and source["max_pages"] > 0


def test_hash_scrape_sources_have_url():
    for source in _load():
        if source["strategy"] == "hash_scrape":
            assert "url" in source, f"{source['name']} missing url"

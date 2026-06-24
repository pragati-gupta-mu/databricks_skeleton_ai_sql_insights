import json
from pathlib import Path

_ENTITIES_PATH = Path(__file__).parent.parent / "src" / "config" / "entities.json"


def _load():
    with open(_ENTITIES_PATH) as f:
        return json.load(f)


def _build_ilike_expr(cfg: dict) -> str:
    all_entities = [cfg["own_company"]] + cfg["competitors"]
    cases = [
        f"IF(LOWER(COALESCE(title_en,'') || ' ' || COALESCE(body_en,'')) "
        f"LIKE '%{e.lower().replace(chr(39), chr(39) * 2)}%', "
        f"'{e.replace(chr(39), chr(39) * 2)}', NULL)"
        for e in all_entities
    ]
    return "array_compact(array(\n    " + ",\n    ".join(cases) + "\n))"


def test_entities_config_loads():
    assert isinstance(_load(), dict)


def test_entities_config_has_exactly_two_keys():
    assert set(_load().keys()) == {"own_company", "competitors"}


def test_own_company_is_non_empty_string():
    cfg = _load()
    assert isinstance(cfg["own_company"], str) and len(cfg["own_company"]) > 0


def test_competitors_is_non_empty_list_of_strings():
    cfg = _load()
    assert isinstance(cfg["competitors"], list) and len(cfg["competitors"]) > 0
    for c in cfg["competitors"]:
        assert isinstance(c, str) and len(c) > 0


def test_ilike_expr_contains_own_company():
    cfg = _load()
    expr = _build_ilike_expr(cfg)
    assert cfg["own_company"].lower() in expr.lower()


def test_ilike_expr_contains_all_competitors():
    cfg = _load()
    expr = _build_ilike_expr(cfg)
    for c in cfg["competitors"]:
        assert c.lower() in expr.lower(), f"'{c}' missing from ILIKE expr"


def test_ilike_expr_uses_lower_coalesce_pattern():
    cfg = _load()
    expr = _build_ilike_expr(cfg)
    assert "LOWER(COALESCE" in expr
    assert "array_compact(array(" in expr

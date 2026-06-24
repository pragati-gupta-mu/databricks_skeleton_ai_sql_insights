import json
from pathlib import Path

_ENTITIES_PATH = Path(__file__).parent.parent / "src" / "config" / "entities.json"


def _load():
    with open(_ENTITIES_PATH) as f:
        return json.load(f)


def _build_ilike_expr(cfg: dict) -> str:
    all_entities = cfg["entities"]
    cases = [
        f"IF(LOWER(COALESCE(title_en,'') || ' ' || COALESCE(body_en,'')) "
        f"LIKE '%{e.lower().replace(chr(39), chr(39) * 2)}%', "
        f"'{e.replace(chr(39), chr(39) * 2)}', NULL)"
        for e in all_entities
    ]
    return "array_compact(array(\n    " + ",\n    ".join(cases) + "\n))"


def test_entities_config_loads():
    assert isinstance(_load(), dict)


def test_entities_config_has_entities_key():
    assert set(_load().keys()) == {"entities"}


def test_entities_is_non_empty_list_of_strings():
    cfg = _load()
    assert isinstance(cfg["entities"], list) and len(cfg["entities"]) > 0
    for e in cfg["entities"]:
        assert isinstance(e, str) and len(e) > 0


def test_ilike_expr_contains_all_entities():
    cfg = _load()
    expr = _build_ilike_expr(cfg)
    for e in cfg["entities"]:
        assert e.lower() in expr.lower(), f"'{e}' missing from ILIKE expr"


def test_ilike_expr_uses_lower_coalesce_pattern():
    cfg = _load()
    expr = _build_ilike_expr(cfg)
    assert "LOWER(COALESCE" in expr
    assert "array_compact(array(" in expr

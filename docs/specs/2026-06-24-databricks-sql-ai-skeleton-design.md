---
name: databricks-sql-ai-skeleton
description: Design spec for creating a reusable Solita skeleton project based on gasum-databricks-ai-insights — generic Databricks medallion pipeline with SQL AI functions, GitHub Actions CI/CD, and Teams notifications
metadata:
  type: project
---

# databricks-sql-ai-skeleton — Design Spec

**Date:** 2026-06-24
**Source project:** `gasum-databricks-ai-insights`
**Target location:** `/Users/pragati.gupta/Projects/databricks-sql-ai-skeleton`

## Goal

Create a reusable internal Solita template by copying `gasum-databricks-ai-insights` and making targeted changes to strip client-specific branding, swap CI/CD from Azure Pipelines to GitHub Actions, and update Databricks workspace configuration. The pipeline logic, scraper utilities, Silver/Gold SQL AI functions, tests, and tooling remain unchanged.

## Approach

Direct copy + surgical find-replace (Option A). No rewrite — the gasum code is proven; the skeleton is a clean version of it.

## Repository

- **Name:** `databricks-sql-ai-skeleton`
- **Location:** `/Users/pragati.gupta/Projects/databricks-sql-ai-skeleton`
- **Python package name:** `databricks-sql-ai-insights`

## Structure

```
databricks-sql-ai-skeleton/
├── .github/
│   └── workflows/
│       ├── deploy-dev.yml
│       └── deploy-prod.yml
├── resources/
│   ├── catalog_schemas.yml
│   ├── experiments.yml
│   └── jobs.yml
├── src/
│   ├── config/
│   │   ├── sources.json
│   │   └── entities.json
│   ├── setup/00_setup.py
│   ├── ingestion/01_ingest.py
│   ├── processing/02_process_silver.py
│   ├── gold/
│   │   ├── 03_build_daily_gold.py
│   │   ├── 04_build_weekly_gold.py
│   │   └── 05_build_monthly_gold.py
│   ├── validation/validate_pipeline.py
│   └── utils/
│       ├── scraper.py
│       ├── rss_reader.py
│       ├── delta_helpers.py
│       ├── spark_session.py
│       └── teams_notify.py
├── tests/
├── docs/
├── databricks.yml
├── pyproject.toml
├── Makefile
├── .pre-commit-config.yaml
├── .env.example
├── .gitignore
└── README.md
```

Files **not copied**: `.azure/`, `.databricks/`, `.venv/`, `.playwright-mcp/`, `.pytest_cache/`, `.ruff_cache/`, `uv.lock`, `.env`, `.claude/`, `skills-lock.json`, `source_links.txt`, `docs/architecture.html`.

## Changes vs gasum

### `databricks.yml`
| Field | From | To |
|---|---|---|
| Bundle name | `gasum-energy-insights` | `databricks-sql-ai-insights` |
| All workspace hosts | `https://adb-2379024832686515.15.azuredatabricks.net` | `https://adb-7405609163114833.13.azuredatabricks.net` |
| Dev profile | `gasum-dev` | `databricks-dev` |
| Catalog variable (all targets) | `swedish_ai_insights_dev` | `databricks_skeleton_ai_sql_insights` |
| Service principal | `<gasum_service_principal>` | `<your_service_principal>` |
| Prod permission group | `gasum_team` | `<your_team_group>` |
| Dev admin group | `sec_databricks_common_dev_admins` | `<your_admin_group>` |

### `resources/jobs.yml`
- All job display names: `Gasum` prefix → `AI Insights` (e.g. `[dev] AI Insights Daily Pipeline`)

### `src/config/entities.json`
```json
{
  "entities": ["Vattenfall", "Fortum", "E.ON", "Equinor"]
}
```
- Remove `own_company` / `competitors` distinction
- All pipeline code that reads this config becomes a single loop over `entities`

### `src/setup/00_setup.py`
- Column/table comments: `"Gasum or competitor names"` → `"Watched entity names"`
- `"Articles mentioning Gasum or watched competitors"` → `"Articles mentioning watched entities"`

### `pyproject.toml`
- `name`: `gasum-energy-insights-ai` → `databricks-sql-ai-insights`
- `description`: updated to generic Databricks/AI description

### `.env.example`
- `DATABRICKS_HOST` → `https://adb-7405609163114833.13.azuredatabricks.net`

### `README.md`
- Full rewrite: Solita-branded, generic domain
- Includes Teams Adaptive Card screenshot (`docs/teams-notification.png`)
- Explains medallion architecture, how to adapt `sources.json` and `entities.json` for a new client
- Documents GitHub Environments secrets setup

### `.github/workflows/deploy-dev.yml`
Triggers on push to `dev` branch. Steps:
1. Checkout
2. Set up Python 3.12
3. Install uv
4. Cache uv dependencies
5. Cache pre-commit hooks
6. `uv sync`
7. `make pre-commit`
8. Install Databricks CLI
9. `databricks bundle validate -t dev`
10. `databricks bundle deploy -t dev --force-lock`
11. `databricks bundle run setup -t dev`

Uses `environment: dev` — secrets `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID`, `DATABRICKS_CLIENT_SECRET` scoped to the GitHub `dev` environment.

### `.github/workflows/deploy-prod.yml`
Triggers on push to `main` branch. Identical steps targeting `prod`. Uses `environment: prod`.

### `src/processing/02_process_silver.py`
- `_all_entities = [_entities_cfg["own_company"]] + _entities_cfg["competitors"]` → `_all_entities = _entities_cfg["entities"]`

### `tests/test_entities.py`
- `_build_ilike_expr` helper: same change — `[cfg["own_company"]] + cfg["competitors"]` → `cfg["entities"]`
- `test_entities_config_has_exactly_two_keys` → `test_entities_config_has_entities_key` (checks `{"entities"}`)
- `test_own_company_is_non_empty_string` → removed (concept gone)
- `test_competitors_is_non_empty_list_of_strings` → `test_entities_is_non_empty_list_of_strings` (checks `entities` key)
- `test_ilike_expr_contains_own_company` → removed
- `test_ilike_expr_contains_all_competitors` → `test_ilike_expr_contains_all_entities`

## What does NOT change

- `src/ingestion/01_ingest.py`, `src/gold/` scripts, `src/validation/validate_pipeline.py`
- `src/utils/` — scraper, RSS reader, delta helpers, spark session, teams notifier
- `src/config/sources.json` — same 4 public Swedish energy sources kept as working examples
- `tests/test_scraper.py`, `tests/test_sources_config.py`
- `Makefile`
- `.pre-commit-config.yaml`
- `resources/catalog_schemas.yml`, `resources/experiments.yml`

## GitHub Environments setup (documented in README)

Clients must create two GitHub Environments (`dev`, `prod`) in repo Settings → Environments, each with:
- `DATABRICKS_HOST`
- `DATABRICKS_CLIENT_ID`
- `DATABRICKS_CLIENT_SECRET`

Prod environment should have a required reviewer protection rule.

## Teams notification

The Teams Adaptive Card is kept as-is. A screenshot is included in `docs/teams-notification.png` and referenced in `README.md` to show what the notification looks like when the pipeline runs.

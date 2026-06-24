# databricks-sql-ai-skeleton Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create `/Users/pragati.gupta/Projects/databricks-sql-ai-skeleton` — a reusable Solita template copied from `gasum-databricks-ai-insights` with client branding removed, GitHub Actions CI/CD added, and a flat entity-watching model.

**Architecture:** Direct copy of `gasum-databricks-ai-insights` source files, followed by surgical find-replace for Gasum-specific strings. The medallion pipeline logic (Bronze → Silver → Gold), scraper utilities, and tooling are unchanged. Only configuration, entity config, AI prompts, CI/CD, and documentation change.

**Tech Stack:** Python 3.12, Databricks Asset Bundles, uv, pytest, ruff, pre-commit, GitHub Actions, Microsoft Teams Adaptive Cards.

## Global Constraints

- Python `>=3.12`
- Databricks workspace: `https://adb-7405609163114833.13.azuredatabricks.net`
- Catalog name: `databricks_skeleton_ai_sql_insights`
- Bundle name: `databricks-sql-ai-insights`
- Python package name: `databricks-sql-ai-insights`
- Source project: `/Users/pragati.gupta/Projects/gasum-databricks-ai-insights`
- Target project: `/Users/pragati.gupta/Projects/databricks-sql-ai-skeleton`
- Teams secret scope: `ai-insights` (was `gasum`)

---

## Task 1: Scaffold the skeleton repo

**Files:**
- Create: `/Users/pragati.gupta/Projects/databricks-sql-ai-skeleton/` (full directory)

**Interfaces:**
- Produces: a git-initialised repo with all source files copied, ready for modification in Tasks 2–7

- [ ] **Step 1: Copy source files**

```bash
cd /Users/pragati.gupta/Projects

rsync -av \
  --exclude='.azure/' \
  --exclude='.databricks/' \
  --exclude='.venv/' \
  --exclude='.env' \
  --exclude='.claude/' \
  --exclude='skills-lock.json' \
  --exclude='uv.lock' \
  --exclude='.playwright-mcp/' \
  --exclude='.pytest_cache/' \
  --exclude='.ruff_cache/' \
  --exclude='docs/architecture.html' \
  --exclude='source_links.txt' \
  --exclude='.git/' \
  --exclude='__pycache__/' \
  --exclude='*.pyc' \
  --exclude='.agents/' \
  gasum-databricks-ai-insights/ \
  databricks-sql-ai-skeleton/
```

- [ ] **Step 2: Verify copied structure**

```bash
find /Users/pragati.gupta/Projects/databricks-sql-ai-skeleton -type f | sort
```

Expected to see: `databricks.yml`, `pyproject.toml`, `Makefile`, `.pre-commit-config.yaml`, `.gitignore`, `.env.example`, `resources/`, `src/`, `tests/`, `docs/`, `typings/`

NOT expected: `.azure/`, `.databricks/`, `.venv/`, `.env`, `.claude/`, `uv.lock`

- [ ] **Step 3: Initialise git repo**

```bash
cd /Users/pragati.gupta/Projects/databricks-sql-ai-skeleton
git init
git add .
git commit -m "chore: initial scaffold from gasum-databricks-ai-insights"
```

---

## Task 2: Update configuration files

**Files:**
- Modify: `databricks.yml`
- Modify: `resources/jobs.yml`
- Modify: `pyproject.toml`
- Modify: `.env.example`

**Interfaces:**
- Consumes: scaffolded repo from Task 1
- Produces: valid bundle config pointing at the skeleton workspace; correct package metadata

- [ ] **Step 1: Update `databricks.yml`**

Replace the full file content:

```yaml
bundle:
  name: databricks-sql-ai-insights
  deployment:
    fail_on_active_runs: true

variables:
  catalog_name:
    description: Unity Catalog catalog name to use for this deployment

include:
  - resources/catalog_schemas.yml
  - resources/experiments.yml
  - resources/jobs.yml

sync:
  include:
    - src/**/*.py
    - src/config/*.json

targets:
  dev-local:
    mode: development
    default: true
    workspace:
      host: https://adb-7405609163114833.13.azuredatabricks.net
      profile: databricks-dev
    variables:
      catalog_name: databricks_skeleton_ai_sql_insights

  dev:
    mode: production
    default: false
    workspace:
      host: https://adb-7405609163114833.13.azuredatabricks.net
      profile: databricks-dev
      root_path: /Shared/.bundle/dev/${bundle.name}
    variables:
      catalog_name: databricks_skeleton_ai_sql_insights
    permissions:
      - group_name: <your_admin_group>
        level: CAN_MANAGE

  prod:
    mode: production
    workspace:
      host: https://adb-7405609163114833.13.azuredatabricks.net
      root_path: /Shared/.bundle/prod/${bundle.name}
    variables:
      catalog_name: databricks_skeleton_ai_sql_insights
    run_as:
      service_principal_name: <your_service_principal>
    permissions:
      - group_name: <your_team_group>
        level: CAN_MANAGE
```

- [ ] **Step 2: Update job display names in `resources/jobs.yml`**

Replace every occurrence of `Gasum` in job `name:` fields:

| Old | New |
|---|---|
| `[${bundle.target}] Gasum Setup (run once)` | `[${bundle.target}] AI Insights Setup (run once)` |
| `[${bundle.target}] Gasum Daily Pipeline` | `[${bundle.target}] AI Insights Daily Pipeline` |
| `[${bundle.target}] Gasum Weekly Insights` | `[${bundle.target}] AI Insights Weekly Insights` |
| `[${bundle.target}] Gasum Monthly Insights` | `[${bundle.target}] AI Insights Monthly Insights` |

- [ ] **Step 3: Update `pyproject.toml`**

Replace the `[project]` block header:

```toml
[project]
name = "databricks-sql-ai-insights"
version = "0.1.0"
description = "Databricks medallion pipeline with SQL AI functions for news ingestion and insights"
requires-python = ">=3.12"
```

Leave all dependency and tool sections unchanged.

- [ ] **Step 4: Update `.env.example`**

```
DATABRICKS_ENVIRONMENT=dev-local
DATABRICKS_HOST=https://adb-7405609163114833.13.azuredatabricks.net
DATABRICKS_TOKEN=
```

- [ ] **Step 5: Commit**

```bash
cd /Users/pragati.gupta/Projects/databricks-sql-ai-skeleton
git add databricks.yml resources/jobs.yml pyproject.toml .env.example
git commit -m "chore: update bundle config, job names, package metadata for skeleton"
```

---

## Task 3: Flatten entities config and update all consuming code (TDD)

**Files:**
- Modify: `tests/test_entities.py`
- Modify: `src/config/entities.json`
- Modify: `src/processing/02_process_silver.py`
- Modify: `src/gold/03_build_daily_gold.py`
- Modify: `src/gold/04_build_weekly_gold.py`
- Modify: `src/gold/05_build_monthly_gold.py`

**Interfaces:**
- Consumes: `entities.json` shape `{"entities": ["Vattenfall", "Fortum", "E.ON", "Equinor"]}`
- Produces: `_entity_list` string used in AI prompts; `_all_entities` list used in ILIKE SQL expression

- [ ] **Step 1: Update `tests/test_entities.py` to match the new flat structure**

Replace the full file:

```python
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
```

- [ ] **Step 2: Run tests — expect failure**

```bash
cd /Users/pragati.gupta/Projects/databricks-sql-ai-skeleton
uv run pytest tests/test_entities.py -v
```

Expected: FAIL on `test_entities_config_has_entities_key` (current file has `own_company`/`competitors` keys)

- [ ] **Step 3: Update `src/config/entities.json`**

```json
{
  "entities": ["Vattenfall", "Fortum", "E.ON", "Equinor"]
}
```

- [ ] **Step 4: Run tests — expect pass**

```bash
uv run pytest tests/test_entities.py -v
```

Expected: all 5 tests PASS

- [ ] **Step 5: Update entity loading in `src/processing/02_process_silver.py`**

Find lines 25–27 (the entity config loading block):

```python
# OLD — replace line 27 only:
with open(_CONFIG_DIR / "entities.json") as f:
    _entities_cfg = json.load(f)
_all_entities = [_entities_cfg["own_company"]] + _entities_cfg["competitors"]
```

Replace with:

```python
with open(_CONFIG_DIR / "entities.json") as f:
    _entities_cfg = json.load(f)
_all_entities = _entities_cfg["entities"]
```

- [ ] **Step 6: Update `src/gold/03_build_daily_gold.py` entity loading and AI prompt**

Find the entity loading block (lines ~24–27):

```python
# OLD — remove these lines:
with open(_CONFIG_DIR / "entities.json") as f:
    _entities_cfg = json.load(f)
_own_company = _entities_cfg["own_company"].replace("'", "''")
_competitor_list = ", ".join(c.replace("'", "''") for c in _entities_cfg["competitors"])
```

Replace with:

```python
with open(_CONFIG_DIR / "entities.json") as f:
    _entities_cfg = json.load(f)
_entity_list = ", ".join(e.replace("'", "''") for e in _entities_cfg["entities"])
```

Then find the `entity_highlights` AI prompt block in the SQL string and replace:

```python
# OLD prompt:
'You are an energy industry analyst working at {_own_company}. ',
'Review these article summaries and provide two things:\\n',
'1. How is {_own_company} covered — what actions, statements, or developments ',
'are attributed to us?\\n',
'2. What are our competitors doing — summarize any notable moves ',
'by {_competitor_list}.\\n',
'Be specific. Skip a section if it has no relevant mentions.\\n\\n',
```

Replace with:

```python
'You are an energy industry analyst. ',
'Review these article summaries and identify coverage of the following entities: {_entity_list}.\\n',
'For each entity mentioned, summarize their key actions, statements, or developments.\\n',
'Be specific. Skip entities with no relevant mentions.\\n\\n',
```

- [ ] **Step 7: Apply the same entity loading + prompt change to `04_build_weekly_gold.py`**

Identical pattern to Step 6 — the entity loading block and AI prompt are at the same relative positions in `04_build_weekly_gold.py`.

- [ ] **Step 8: Apply the same entity loading + prompt change to `05_build_monthly_gold.py`**

Identical pattern to Step 6 — apply to `05_build_monthly_gold.py`.

- [ ] **Step 9: Commit**

```bash
cd /Users/pragati.gupta/Projects/databricks-sql-ai-skeleton
git add tests/test_entities.py src/config/entities.json \
  src/processing/02_process_silver.py \
  src/gold/03_build_daily_gold.py \
  src/gold/04_build_weekly_gold.py \
  src/gold/05_build_monthly_gold.py
git commit -m "feat: flatten entities config to watched list, update all consumers"
```

---

## Task 4: Scrub remaining Gasum strings

**Files:**
- Modify: `src/utils/scraper.py`
- Modify: `src/setup/00_setup.py`
- Modify: `src/utils/teams_notify.py`

**Interfaces:**
- Consumes: nothing new
- Produces: no Gasum strings remaining anywhere in `src/`

- [ ] **Step 1: Update `src/utils/scraper.py` User-Agent**

Find line 15 (the `HEADERS` dict):

```python
# OLD:
HEADERS = {"User-Agent": ("GasumEnergyInsightsBot/1.0 "
                          "(research pipeline; contact: pragati.gupta@solita.fi)")}
```

Replace with:

```python
HEADERS = {"User-Agent": "DatabricksSqlAiInsightsBot/1.0 (research pipeline)"}
```

- [ ] **Step 2: Update `src/setup/00_setup.py` column/table comments**

Make these exact string replacements (all are in SQL comment strings):

| Old | New |
|---|---|
| `'Gasum or competitor names found via ILIKE string match'` | `'Watched entity names found via ILIKE string match'` |
| `'AI summary of Gasum coverage and competitor activity; NULL when no entities mentioned'` | `'AI summary of watched entity coverage; NULL when no entities mentioned'` |
| `'Articles mentioning Gasum or watched competitors — queryable alert table'` | `'Articles mentioning watched entities — queryable alert table'` |
| `"Gasum or competitor names found via ILIKE string match"` | `"Watched entity names found via ILIKE string match"` |
| `"AI summary of Gasum coverage and competitor activity; NULL when no entities mentioned"` | `"AI summary of watched entity coverage; NULL when no entities mentioned"` |

(There are multiple occurrences of the AI summary comment — replace all of them.)

- [ ] **Step 3: Update `src/utils/teams_notify.py`**

Make these exact replacements:

| Line | Old | New |
|---|---|---|
| 8 (docstring) | `secrets/gasum/teams_webhook_url` | `secrets/ai-insights/teams_webhook_url` |
| 68 | `DBUtils(spark).secrets.get("gasum", "teams_webhook_url")` | `DBUtils(spark).secrets.get("ai-insights", "teams_webhook_url")` |
| 77 | `"No mentions of Gasum or competitors in this period's articles."` | `"No mentions of watched entities in this period's articles."` |
| 154 | `"title": "🏢 Gasum & Competitors"` | `"title": "🏢 Watched Entities"` |
| 160 | `"title": "🏢 Gasum & Competitors"` | `"title": "🏢 Watched Entities"` |
| 166 | `"title": "🏢 Gasum & Competitors"` | `"title": "🏢 Watched Entities"` |
| 178 | `"text": "📊  Gasum Energy Intelligence"` | `"text": "📊  AI Insights Pipeline"` |

- [ ] **Step 4: Verify no Gasum strings remain**

```bash
cd /Users/pragati.gupta/Projects/databricks-sql-ai-skeleton
grep -rn "Gasum\|gasum" src/ --include="*.py"
```

Expected: no output (zero matches)

- [ ] **Step 5: Commit**

```bash
git add src/utils/scraper.py src/setup/00_setup.py src/utils/teams_notify.py
git commit -m "chore: remove Gasum-specific strings from src/"
```

---

## Task 5: Create GitHub Actions workflows

**Files:**
- Create: `.github/workflows/deploy-dev.yml`
- Create: `.github/workflows/deploy-prod.yml`

**Interfaces:**
- Produces: CI/CD pipelines using GitHub Environments `dev` and `prod` for secret scoping

- [ ] **Step 1: Create `.github/workflows/` directory**

```bash
mkdir -p /Users/pragati.gupta/Projects/databricks-sql-ai-skeleton/.github/workflows
```

- [ ] **Step 2: Write `.github/workflows/deploy-dev.yml`**

```yaml
name: "Deploy DEV"

on:
  push:
    branches:
      - dev
    paths-ignore:
      - README.md
      - docs/**

jobs:
  pre-commit:
    name: Pre-commit checks
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Install uv
        run: curl -LsSf https://astral.sh/uv/install.sh | sh && echo "$HOME/.cargo/bin" >> $GITHUB_PATH

      - uses: actions/cache@v4
        with:
          path: .venv
          key: uv-${{ runner.os }}-${{ hashFiles('**/uv.lock') }}
          restore-keys: uv-${{ runner.os }}-

      - name: Install dependencies
        run: uv sync
        env:
          UV_LOCKED: "1"

      - uses: actions/cache@v4
        with:
          path: ~/.cache/pre-commit
          key: pre-commit-${{ runner.os }}-${{ hashFiles('.pre-commit-config.yaml') }}

      - name: Run pre-commit
        run: uv run pre-commit run --all-files
        env:
          PRE_COMMIT_HOME: ~/.cache/pre-commit

  deploy-dev:
    name: Deploy Databricks DEV bundle
    runs-on: ubuntu-latest
    needs: pre-commit
    environment: dev
    steps:
      - uses: actions/checkout@v4

      - name: Install Databricks CLI
        run: curl -fsSL https://raw.githubusercontent.com/databricks/setup-cli/main/install.sh | sh

      - name: Validate bundle
        run: databricks bundle validate -t dev
        env:
          DATABRICKS_HOST: ${{ secrets.DATABRICKS_HOST }}
          DATABRICKS_CLIENT_ID: ${{ secrets.DATABRICKS_CLIENT_ID }}
          DATABRICKS_CLIENT_SECRET: ${{ secrets.DATABRICKS_CLIENT_SECRET }}

      - name: Deploy bundle
        run: databricks bundle deploy -t dev --force-lock
        env:
          DATABRICKS_HOST: ${{ secrets.DATABRICKS_HOST }}
          DATABRICKS_CLIENT_ID: ${{ secrets.DATABRICKS_CLIENT_ID }}
          DATABRICKS_CLIENT_SECRET: ${{ secrets.DATABRICKS_CLIENT_SECRET }}

  run-setup:
    name: Run setup job (idempotent DDL)
    runs-on: ubuntu-latest
    needs: deploy-dev
    environment: dev
    steps:
      - uses: actions/checkout@v4

      - name: Install Databricks CLI
        run: curl -fsSL https://raw.githubusercontent.com/databricks/setup-cli/main/install.sh | sh

      - name: Run setup
        run: databricks bundle run setup -t dev
        env:
          DATABRICKS_HOST: ${{ secrets.DATABRICKS_HOST }}
          DATABRICKS_CLIENT_ID: ${{ secrets.DATABRICKS_CLIENT_ID }}
          DATABRICKS_CLIENT_SECRET: ${{ secrets.DATABRICKS_CLIENT_SECRET }}
```

- [ ] **Step 3: Write `.github/workflows/deploy-prod.yml`**

```yaml
name: "Deploy PROD"

on:
  push:
    branches:
      - main
    paths-ignore:
      - README.md
      - docs/**

jobs:
  pre-commit:
    name: Pre-commit checks
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Install uv
        run: curl -LsSf https://astral.sh/uv/install.sh | sh && echo "$HOME/.cargo/bin" >> $GITHUB_PATH

      - uses: actions/cache@v4
        with:
          path: .venv
          key: uv-${{ runner.os }}-${{ hashFiles('**/uv.lock') }}
          restore-keys: uv-${{ runner.os }}-

      - name: Install dependencies
        run: uv sync
        env:
          UV_LOCKED: "1"

      - uses: actions/cache@v4
        with:
          path: ~/.cache/pre-commit
          key: pre-commit-${{ runner.os }}-${{ hashFiles('.pre-commit-config.yaml') }}

      - name: Run pre-commit
        run: uv run pre-commit run --all-files
        env:
          PRE_COMMIT_HOME: ~/.cache/pre-commit

  deploy-prod:
    name: Deploy Databricks PROD bundle
    runs-on: ubuntu-latest
    needs: pre-commit
    environment: prod
    steps:
      - uses: actions/checkout@v4

      - name: Install Databricks CLI
        run: curl -fsSL https://raw.githubusercontent.com/databricks/setup-cli/main/install.sh | sh

      - name: Validate bundle
        run: databricks bundle validate -t prod
        env:
          DATABRICKS_HOST: ${{ secrets.DATABRICKS_HOST }}
          DATABRICKS_CLIENT_ID: ${{ secrets.DATABRICKS_CLIENT_ID }}
          DATABRICKS_CLIENT_SECRET: ${{ secrets.DATABRICKS_CLIENT_SECRET }}

      - name: Deploy bundle
        run: databricks bundle deploy -t prod --force-lock
        env:
          DATABRICKS_HOST: ${{ secrets.DATABRICKS_HOST }}
          DATABRICKS_CLIENT_ID: ${{ secrets.DATABRICKS_CLIENT_ID }}
          DATABRICKS_CLIENT_SECRET: ${{ secrets.DATABRICKS_CLIENT_SECRET }}

  run-setup:
    name: Run setup job (idempotent DDL)
    runs-on: ubuntu-latest
    needs: deploy-prod
    environment: prod
    steps:
      - uses: actions/checkout@v4

      - name: Install Databricks CLI
        run: curl -fsSL https://raw.githubusercontent.com/databricks/setup-cli/main/install.sh | sh

      - name: Run setup
        run: databricks bundle run setup -t prod
        env:
          DATABRICKS_HOST: ${{ secrets.DATABRICKS_HOST }}
          DATABRICKS_CLIENT_ID: ${{ secrets.DATABRICKS_CLIENT_ID }}
          DATABRICKS_CLIENT_SECRET: ${{ secrets.DATABRICKS_CLIENT_SECRET }}
```

- [ ] **Step 4: Commit**

```bash
cd /Users/pragati.gupta/Projects/databricks-sql-ai-skeleton
git add .github/
git commit -m "ci: add GitHub Actions deploy-dev and deploy-prod workflows"
```

---

## Task 6: Write README and add Teams screenshot

**Files:**
- Create: `docs/teams-notification.png`
- Modify: `README.md`

**Interfaces:**
- Produces: README that explains the architecture, how to adapt for a new client, and shows the Teams card screenshot

- [ ] **Step 1: Copy the Teams notification screenshot**

```bash
cp /Users/pragati.gupta/.claude/image-cache/2e2f5bb3-5b98-4309-86c9-3f5952b79fe4/1.png \
   /Users/pragati.gupta/Projects/databricks-sql-ai-skeleton/docs/teams-notification.png
```

- [ ] **Step 2: Write `README.md`**

```markdown
# Databricks SQL AI Insights — Skeleton

A reusable Solita template for building **news ingestion and AI insights pipelines** on Databricks.
Implements the Bronze → Silver → Gold medallion pattern using native Databricks SQL AI functions
(`ai_translate`, `ai_summarize`, `ai_classify`, `ai_query`) — no custom ML infrastructure needed.

## What it does

1. **Ingest** — scrapes public web sources (RSS feeds + HTML pages) into a Bronze Delta table
2. **Process** — translates and enriches articles via Databricks AI SQL functions into Silver
3. **Insights** — generates daily, weekly, and monthly AI briefings (Gold) using `ai_query()` + Llama 3
4. **Notify** — sends a rich Microsoft Teams Adaptive Card on each pipeline run

### Teams notification

![Teams Adaptive Card notification](docs/teams-notification.png)

## Architecture

```
Sources → Bronze (append-only raw) → Silver (MERGE + AI enrichment) → Gold (ai_query insights)
```

Five numbered scripts run in order:

| Script | Purpose |
|---|---|
| `src/setup/00_setup.py` | One-time DDL — creates all Delta tables |
| `src/ingestion/01_ingest.py` | Scrape sources → Bronze |
| `src/processing/02_process_silver.py` | Bronze → Silver (translate, summarise, classify, entity match) |
| `src/gold/03_build_daily_gold.py` | Silver → daily Gold insights |
| `src/gold/04_build_weekly_gold.py` | Silver → weekly Gold synthesis |
| `src/gold/05_build_monthly_gold.py` | Silver → monthly Gold analysis |

## Adapting for a new client

### 1. Set your Databricks workspace

In `databricks.yml`, replace the `workspace.host` in all three targets and set your catalog name:

```yaml
targets:
  dev-local:
    workspace:
      host: https://<your-workspace>.azuredatabricks.net
      profile: <your-profile>
    variables:
      catalog_name: <your_catalog>
```

### 2. Configure data sources

Edit `src/config/sources.json`. Each source needs a `strategy`:

| Strategy | When to use | Required fields |
|---|---|---|
| `rss` | Source publishes an RSS/Atom feed | `rss_url`, `base_url` |
| `scrape` | Source has a listing page with article links | `listing_url`, `article_link_selector`, `max_pages` |
| `hash_scrape` | Single page that changes over time | `url` |

### 3. Configure watched entities

Edit `src/config/entities.json` — a flat list of company/entity names to track across articles:

```json
{
  "entities": ["CompanyA", "CompanyB", "CompanyC"]
}
```

Articles mentioning any of these entities are flagged in `gold.flagged_articles` and highlighted in Teams notifications.

### 4. Set up Teams notifications

Create a secret scope and store your Teams incoming webhook URL:

```bash
databricks secrets create-scope ai-insights
databricks secrets put-secret ai-insights teams_webhook_url \
  --string-value "https://prod-XX.westeurope.logic.azure.com/..."
```

The webhook URL comes from Teams → channel → **Workflows** app → "Post to a channel when a webhook request is received". If the secret is missing, notifications are skipped silently.

### 5. Replace placeholder permission groups

In `databricks.yml`, update the `dev` and `prod` targets with your actual group names:

```yaml
permissions:
  - group_name: your_admin_group
    level: CAN_MANAGE
```

## CI/CD (GitHub Actions)

Two workflows under `.github/workflows/`:

| Workflow | Trigger | Environment |
|---|---|---|
| `deploy-dev.yml` | Push to `dev` branch | GitHub Environment: `dev` |
| `deploy-prod.yml` | Push to `main` branch | GitHub Environment: `prod` |

Each workflow: runs pre-commit checks → deploys the bundle → runs the setup job.

### GitHub Environments setup

In your GitHub repo: **Settings → Environments**, create two environments (`dev` and `prod`).

Add these secrets to each environment:

| Secret | Value |
|---|---|
| `DATABRICKS_HOST` | `https://<your-workspace>.azuredatabricks.net` |
| `DATABRICKS_CLIENT_ID` | Service principal application (client) ID |
| `DATABRICKS_CLIENT_SECRET` | Service principal secret |

For `prod`, add a **Required reviewer** protection rule to gate production deploys.

## Local development

```bash
# Install dependencies (Python 3.12, uses uv)
pip install uv
uv sync

# Run tests (no Spark needed — tests cover scrapers and config)
make test

# Deploy to your personal dev sandbox
databricks bundle deploy --target dev-local

# One-time table setup (first deploy only)
databricks bundle run setup --target dev-local

# Run the daily pipeline
databricks bundle run daily_pipeline --target dev-local
```

> The Spark-dependent scripts (`01_ingest.py` and above) **cannot run locally** — they require a live Databricks cluster. Only `src/utils/` is importable locally.

## Medallion data model

### Bronze — `bronze.news_articles_raw`
Append-only raw ingest. `partial_content = true` when article body < 200 chars (paywall/stub).

### Silver — `silver.articles_clean`
Deduplicated and AI-enriched. Dedup key: `sha2(article_url, 256)`.  
AI functions applied: `ai_translate()`, `ai_summarize()`, `ai_classify()`, `ai_analyze_sentiment()`.

### Gold
| Table | Cadence | Content |
|---|---|---|
| `gold.daily_insights` | Daily | Cross-source briefing per day |
| `gold.weekly_insights` | Weekly (Mon) | ISO-week synthesis |
| `gold.monthly_insights` | Monthly (1st) | Topic distribution + sentiment trend |
| `gold.flagged_articles` | Continuous | Articles mentioning watched entities |
```

- [ ] **Step 3: Commit**

```bash
cd /Users/pragati.gupta/Projects/databricks-sql-ai-skeleton
git add README.md docs/teams-notification.png
git commit -m "docs: write README and add Teams notification screenshot"
```

---

## Task 7: Lock dependencies and verify

**Files:**
- Create: `uv.lock`

**Interfaces:**
- Produces: a passing test suite and clean pre-commit run confirming the skeleton is consistent

- [ ] **Step 1: Install uv and lock dependencies**

```bash
cd /Users/pragati.gupta/Projects/databricks-sql-ai-skeleton
pip install uv
uv sync
```

Expected: dependencies install, `uv.lock` created

- [ ] **Step 2: Run tests**

```bash
make test
```

Expected: all tests PASS (test_entities.py, test_scraper.py, test_sources_config.py)

- [ ] **Step 3: Run pre-commit**

```bash
make pre-commit
```

Expected: all hooks PASS (ruff lint + format, no trailing whitespace, etc.)

If ruff reports formatting issues, run:

```bash
uv run ruff format src/ tests/
uv run ruff check --fix src/ tests/
```

Then re-run `make pre-commit` to confirm clean.

- [ ] **Step 4: Verify no Gasum strings remain anywhere**

```bash
grep -rn "Gasum\|gasum\|swedish_ai_insights\|gasum-dev\|gasum_service" \
  --include="*.py" --include="*.yml" --include="*.yaml" --include="*.toml" --include="*.json" \
  /Users/pragati.gupta/Projects/databricks-sql-ai-skeleton/
```

Expected: no output (zero matches)

- [ ] **Step 5: Commit lockfile and any ruff fixes**

```bash
cd /Users/pragati.gupta/Projects/databricks-sql-ai-skeleton
git add uv.lock
git add -u  # stage any ruff-fixed files
git commit -m "chore: lock dependencies, fix ruff formatting"
```

- [ ] **Step 6: Tag the initial release**

```bash
git tag v0.1.0 -m "Initial skeleton release"
```

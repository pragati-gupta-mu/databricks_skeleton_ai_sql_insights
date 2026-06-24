#!make
-include .env
export

help: ## Display this help screen
	@grep -h -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-30s\033[0m %s\n", $$1, $$2}'

setup: ## Install dependencies
	@uv sync

test: ## Run local test suite
	@uv run pytest tests/ -v

pre-commit: ## Run all pre-commit hooks against every file
	@uv run pre-commit run --all-files

validate: ## Validate the Databricks Asset Bundle
	@databricks bundle validate -t ${DATABRICKS_ENVIRONMENT}

deploy: ## Validate then deploy the Databricks Asset Bundle
	@$(MAKE) validate && databricks bundle deploy -t ${DATABRICKS_ENVIRONMENT}

destroy: ## Destroy the Databricks Asset Bundle
	@databricks bundle destroy -t ${DATABRICKS_ENVIRONMENT}

run-setup: ## Run the one-time table setup job (creates Bronze/Silver/Gold tables)
	@databricks bundle run setup -t ${DATABRICKS_ENVIRONMENT}

# ── Step-by-step (each task runs independently) ──────────────────────────────
run-ingest: ## Step 1 — Ingest to Bronze only
	@databricks bundle run daily_pipeline --only ingest_bronze -t ${DATABRICKS_ENVIRONMENT}

run-silver: ## Step 2 — Process Silver only (requires Bronze data)
	@databricks bundle run daily_pipeline --only process_silver -t ${DATABRICKS_ENVIRONMENT}

run-gold-daily: ## Step 3 — Build daily Gold only (requires Silver data)
	@databricks bundle run daily_pipeline --only build_daily_gold -t ${DATABRICKS_ENVIRONMENT}

# ── Full pipeline runs ────────────────────────────────────────────────────────
run-daily: ## Trigger the full daily pipeline (ingest → silver → daily gold)
	@databricks bundle run daily_pipeline -t ${DATABRICKS_ENVIRONMENT}

run-weekly: ## Trigger the weekly insights job
	@databricks bundle run weekly_insights -t ${DATABRICKS_ENVIRONMENT}

run-monthly: ## Trigger the monthly insights job
	@databricks bundle run monthly_insights -t ${DATABRICKS_ENVIRONMENT}

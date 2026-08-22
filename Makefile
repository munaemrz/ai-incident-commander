.DEFAULT_GOAL := help
API_DIR := apps/api
WEB_DIR := apps/web

.PHONY: help setup install-dev dev run migrate docker-up docker-down \
        test test-unit test-integration test-e2e lint typecheck format check \
        eval demo clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

setup: install-dev ## First-time setup: env file, backend deps, DB up, migrations
	cp -n .env.example .env || true
	ln -sf ../../.env $(API_DIR)/.env
	$(MAKE) docker-up
	$(MAKE) migrate
	@echo "Setup complete. Run 'make dev' to start the API."

install-dev: ## Install backend (uv) and frontend (npm) dependencies
	cd $(API_DIR) && uv sync --dev
	@if [ -f $(WEB_DIR)/package.json ]; then cd $(WEB_DIR) && npm install; fi

dev: ## Run the API with auto-reload (outside Docker)
	cd $(API_DIR) && uv run uvicorn aic.api.app:app --reload --port 8000

run: dev ## Alias for `make dev`

migrate: ## Apply Alembic migrations against the local DB
	cd $(API_DIR) && uv run alembic upgrade head

docker-up: ## Start Postgres + Redis (add `ARGS=api web` etc. for more services)
	docker compose up -d postgres redis $(ARGS)

docker-down: ## Stop and remove all compose services
	docker compose down

test-unit: ## Backend unit tests (no infrastructure required)
	cd $(API_DIR) && uv run pytest tests/unit -q

test-integration: ## Backend integration tests (requires `make docker-up`)
	cd $(API_DIR) && uv run pytest tests/integration -q

test-e2e: ## End-to-end tests against the running stack
	cd $(API_DIR) && uv run pytest tests/e2e -q

test: test-unit ## Alias for the fast unit suite

lint: ## Ruff lint (backend) + ESLint (frontend)
	cd $(API_DIR) && uv run ruff check .
	@if [ -f $(WEB_DIR)/package.json ]; then cd $(WEB_DIR) && npm run lint; fi

typecheck: ## mypy (backend) + tsc --noEmit (frontend)
	cd $(API_DIR) && uv run mypy src
	@if [ -f $(WEB_DIR)/package.json ]; then cd $(WEB_DIR) && npm run typecheck; fi

format: ## Ruff format (backend) + Prettier (frontend)
	cd $(API_DIR) && uv run ruff format .
	@if [ -f $(WEB_DIR)/package.json ]; then cd $(WEB_DIR) && npm run format; fi

check: lint typecheck test-unit ## Everything CI runs against unit tests (no Docker needed)

eval: ## Run the agent evaluation suite (mock LLM, no API keys needed)
	cd $(API_DIR) && uv run python -m aic.evals.runner

demo: ## Scripted end-to-end demo: inject an incident, investigate, show results
	./scripts/demo.sh

clean: ## Remove caches, build artifacts, and virtualenvs
	rm -rf $(API_DIR)/.venv $(API_DIR)/.mypy_cache $(API_DIR)/.ruff_cache $(API_DIR)/.pytest_cache
	rm -rf $(WEB_DIR)/node_modules $(WEB_DIR)/dist
	find . -name "__pycache__" -type d -prune -exec rm -rf {} +

# RUDRA — Unix/macOS/WSL. Windows PowerShell equivalents are documented in
# docs/DEVELOPMENT_SETUP.md (scripts/setup.ps1 automates setup + checks).
.PHONY: install setup test test-cov lint format typecheck verify docker-up docker-down db-migrate run clean

install:
	uv sync --all-extras
	uv sync --group dev

setup:
	uv sync --all-extras --group dev
	uv run pre-commit install || true

test:
	uv run pytest

lint:
	uv run ruff check src tests scripts
	uv run ruff format --check src tests scripts

format:
	uv run ruff check --fix src tests scripts
	uv run ruff format src tests scripts

typecheck:
	uv run mypy src

verify: lint typecheck test

docker-up:
	docker compose -f docker/docker-compose.yml up -d --build

docker-down:
	docker compose -f docker/docker-compose.yml down

db-migrate:
	uv run alembic upgrade head

run:
	uv run uvicorn rudra.api.app:create_app --factory --host 0.0.0.0 --port 8000 --reload

clean:
	rm -rf .venv .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage

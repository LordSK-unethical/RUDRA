# Development Setup

## Prerequisites

- Python **3.12** (uv provisions it automatically from `.python-version`)
- `uv` (dependency manager) — `scripts/setup.ps1` / `scripts/setup.sh` install it if missing
- Git
- Docker + Docker Compose — **only** for PostgreSQL/MLflow services; the
  test suite runs on in-memory/file SQLite and needs no Docker.

## Windows (PowerShell)

```powershell
cd C:\RUDRA
.\scripts\setup.ps1            # installs uv if needed, uv sync, verifies env
uv run pytest                  # tests
uv run ruff check src tests scripts
uv run ruff format --check src tests scripts
uv run mypy src
uv run python scripts/verify_environment.py
uv run uvicorn rudra.api.app:create_app --factory --port 8000 --reload
# then: http://localhost:8000/health  /docs
```

## Unix / macOS / WSL

```bash
make setup && make verify      # install + lint + typecheck + test
make run                       # API on :8000
```

## Configuration

Copy `.env.example` to `.env` for local services (never commit `.env`).
Precedence: `RUDRA_*` env vars > `RUDRA_CONFIG_FILE` YAML > `config/base.yaml`
> built-in defaults. Default DB is a local SQLite file; set
`RUDRA_DATABASE_URL` to the PostgreSQL URL from `docker/docker-compose.yml`
for the containerised setup.

## Docker (PostgreSQL)

```bash
docker compose -f docker/docker-compose.yml up -d postgres
RUDRA_DATABASE_URL=postgresql+psycopg://rudra:<password>@localhost:5432/rudra uv run alembic upgrade head
docker compose -f docker/docker-compose.yml --profile mlflow up -d   # optional MLflow
docker compose -f docker/docker-compose.yml --profile app up -d      # optional API container
```

Docker was **not available on the foundation dev machine** (Windows host
without Docker), so compose files are validated by YAML parsing and the
migration is verified against SQLite; starting PostgreSQL was not tested
there. See the final report's "Known limitations".

## Sample data

`uv run python scripts/generate_sample_data.py` writes clearly-labelled
**synthetic** OHLCV (infrastructure testing only — not market data).

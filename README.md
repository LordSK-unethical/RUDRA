# RUDRA — Autonomous Trading Intelligence

> **The programmer defines the boundaries. RUDRA discovers the strategy.**

RUDRA is a long-term research project to develop an autonomous trading
intelligence that discovers its own behaviour through observation,
experimentation, consequences, learning, and evolutionary improvement.

This repository is the **engineering foundation** (v0.1.0): modular
subsystems, a simulation-only Gymnasium environment, independent position
management with an independent risk engine, validated Parquet/DuckDB data
plumbing, PostgreSQL/SQLAlchemy schema + Alembic migrations, a minimal
FastAPI surface, opt-in MLflow tracking, and a tested CI-ready workflow.

**No trading policy is implemented.** No RSI/MACD/indicators/rules, no
chosen RL/evolutionary algorithm, no reward function, no live trading.
Those are research decisions — see [`docs/EVOLUTION_RESEARCH.md`](docs/EVOLUTION_RESEARCH.md).

## Philosophy

- The framework provides mechanics and facts (raw OHLCV, timestamps,
  account/position state, execution outcomes, experience records).
- The agent layer is freely replaceable; it *requests* actions, the
  execution layer *validates* them (risk limits, no deliberate hedging).
- Raw market data is immutable; validation reports problems explicitly.
- Every experiment is reproducible (seed, config, dataset/env versions).

See [`docs/PROJECT_VISION.md`](docs/PROJECT_VISION.md).

## Status

Foundation (v0.1.0) **plus Genesis v1** (`src/rudra/genesis/`): the first
complete trading simulation environment — next-bar execution with
spread/slippage/fees, independent positions with SL/TP (adverse-first
ambiguity), Decimal accounting/margin, risk limits, Dict Gymnasium
observations, append-only recording + deterministic replay, expanded
evaluation, and SQLite/PostgreSQL persistence (Alembic 0002). See
`docs/genesis/` (start with `GENESIS_OVERVIEW.md`) and run the demo:
`uv run python scripts/genesis_demo.py` (synthetic data, scripted dummy —
mechanics only, no intelligence claim).

**Genesis 3a** adds real-data infrastructure: Dukascopy acquisition
(`dukascopy-python`, BID M1 for XAUUSD/BTCUSD Oct–Nov 2026, immutable raw
Parquet + manifests), validated M15 aggregation (availability-time
timestamps, no lookahead), a multi-instrument Genesis environment
(shared account, per-instrument execution/clocks), frozen October→
November test isolation, and HTML/JSON/CSV backtest reporting
(`docs/genesis/GENESIS_3A_EXPERIMENT.md`). Genuine agent training remains
**not implemented** — no learner exists in this repo; 3a runs are labelled
environment-validation experiments.

Database migrations verified on SQLite; Docker/PostgreSQL services are
defined but were not runnable on the dev machine (no Docker installed) —
documented honestly in `docs/DEVELOPMENT_SETUP.md`.

## Technology stack

Python 3.12 · uv · NumPy/SciPy · Polars/Pandas/PyArrow/DuckDB ·
PyTorch (CPU wheel — see ADR-0002) + Gymnasium · DEAP (experimental) ·
PostgreSQL/SQLAlchemy 2/Psycopg/Alembic · FastAPI/Uvicorn/Pydantic ·
MLflow (opt-in) · pytest/Hypothesis · Ruff/mypy/pre-commit ·
prometheus-client · Docker Compose · GitHub Actions CI.

## Repository structure

```
config/            YAML profiles (no secrets)
docs/              vision, architecture, setup, data/env/agent/evolution/risk/schema + ADRs
src/rudra/
  core/            config, logging, exceptions, types, constants
  data/            OHLCV schemas, validation, processing, storage, ingestion
  environment/     Gymnasium sim env, observations, actions, rewards
  agents/          agent contract, state, registry (no policy)
  execution/       orders, independent positions, risk engine
  evolution/       population/evaluation interfaces (no algorithm chosen)
  memory/          experience records + repositories
  evaluation/      metrics, performance, risk metrics, generalisation, MLflow
  database/        SQLAlchemy models, connection, repositories (+ alembic/)
  api/             FastAPI: GET /health, /health/ready, /api/v1/system/info
  monitoring/      health report, Prometheus registry
tests/             unit / integration / architecture / fixtures (DummyAgent)
scripts/           setup (.ps1/.sh), verify_environment, generate_sample_data (synthetic)
docker/            Dockerfile + docker-compose (postgres; mlflow/redis profiles)
data/ experiments/ notebooks/   documented placeholders (.gitignore'd artifacts)
```

## Quick start (Windows)

```powershell
cd C:\RUDRA
.\scripts\setup.ps1                 # uv + Python 3.12 venv + deps
uv run pytest                        # test suite
uv run ruff check src tests scripts; uv run ruff format --check src tests scripts
uv run mypy src
uv run alembic upgrade head          # SQLite by default (rudra_dev.db)
uv run uvicorn rudra.api.app:create_app --factory --port 8000 --reload
# http://localhost:8000/health   http://localhost:8000/docs
```

Unix/macOS/WSL: `make setup`, `make verify`, `make run`, `make docker-up`.

Full instructions: [`docs/DEVELOPMENT_SETUP.md`](docs/DEVELOPMENT_SETUP.md).

## API (foundation only)

| Endpoint | Meaning |
|---|---|
| `GET /health` | liveness (no dependency checks) |
| `GET /health/ready` | readiness (pings DB; 503 if unavailable) |
| `GET /api/v1/system/info` | version/mode/python, `simulation_only: true` |

No execution/broker endpoints exist.

## Current limitations

- No agent policy, learning, or evolution algorithm (by design).
- Gym `Discrete(4)` actions + P&L-delta reward are provisional placeholders.
- Docker/PostgreSQL not exercised on the dev machine (Docker absent).
- TimescaleDB, Grafana, Redis: deferred until a component needs them.
- Synthetic sample data is for plumbing tests only — not market research.

## Contributing / security

See `CONTRIBUTING.md` and `SECURITY.md`. Simulation-only: never add broker
credentials or live-order paths without a superseding ADR.

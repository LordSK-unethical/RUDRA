# Changelog

## [Unreleased] — Genesis 3a

- Dukascopy acquisition layer (`dukascopy-python` 7.0.0; legacy `dukascpy`
  is 404 on PyPI — documented), month-chunked downloads with retries,
  immutable raw Parquet + manifests/checksums; real XAUUSD/BTCUSD M1
  Oct–Nov 2026 acquired and validated.
- M15 aggregation with completeness rules + availability timestamps.
- Multi-instrument Genesis env (shared account, per-instrument execution).
- Experiment manifests/freeze + Oct/Nov isolation, scripted + seeded-random
  validation runs with replay verification, HTML/JSON/CSV report, CLI.
- Cross-instrument SL/TP scan bug found in first Oct run, fixed + regression
  test, Oct rerun (labelled); genuine training explicitly NOT implemented.

## [Unreleased] — Genesis v1

- `src/rudra/genesis/`: market-data engine (CSV/Parquet/Pandas/Polars,
  validation, clock), Decimal account ledger + margin, risk engine,
  next-bar execution (spread/slippage/fees), SL/TP engine (gap handling,
  adverse-first ambiguity, ADR-0006), independent positions incl. partial
  closes, Gymnasium `GenesisEnv` (Dict observations, structured actions +
  Gym translator), append-only recorder + deterministic replay
  (ADR-0007), expanded evaluation + chronological splits, zero-default
  reward interface (+ labelled experimental adapter), persistence +
  Alembic 0002, `scripts/genesis_demo.py`, full Genesis docs.
- Foundation modules unchanged except additive DB model registration.

## [0.1.0] — Foundation

Implemented and verified on the dev machine (Windows 11, Python 3.12 via uv):

- Repository scaffold: src layout, config profiles, docs + ADRs, Docker
  (PostgreSQL; MLflow/Redis profiles), GitHub Actions CI, Makefile + scripts.
- Core: pydantic-settings config (YAML + env, simulation-only), structured
  logging, shared ID/type models, domain exceptions.
- Data: OHLCV schema + explicit validation reports, Parquet/DuckDB storage,
  ingestion interface, clearly-labelled synthetic generator.
- Environment: Gymnasium `RudraEnv` (reset/step/structured actions),
  observations, action mechanics, injectable reward plumbing.
- Execution: orders, independent positions (lifecycle/P&L/excursions),
  position manager with no-hedging rule, independent risk engine.
- Agents: abstract interface + state envelope + registry; DummyAgent test
  fixture only (NO_OP). No policy implemented.
- Evolution/memory/evaluation: interfaces and plumbing only; descriptive
  metrics; opt-in MLflow tracking (disabled by default).
- Database: SQLAlchemy models for 9 tables, session/pool helpers,
  repositories, Alembic initial migration (verified on SQLite).
- API: `GET /health`, `GET /health/ready`, `GET /api/v1/system/info`.
- Tests: unit/integration/architecture/security (see final report for counts).

Not implemented (by design): any trading policy/learning/evolution algorithm,
reward-function selection, live trading, TimescaleDB, Grafana.
Docker/PostgreSQL containers defined but not exercised where Docker is absent.

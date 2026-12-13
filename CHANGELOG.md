# Changelog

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

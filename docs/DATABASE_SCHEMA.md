# Database Schema

PostgreSQL in Docker (SQLite for local dev/tests via the same models).
Bulk OHLCV lives in Parquet; this DB holds structured records.

| Table | Purpose | Key fields / indexes |
|---|---|---|
| `generations` | population generations | `generation_id` uniq, `index`, parent |
| `agents` | agent instances/lineage | `agent_id` uniq, generation FK, parent_agent_id |
| `experiments` | reproducible runs | `experiment_id` uniq, name, seed, config_json, dataset_ref, env version |
| `positions` | closed/open position records | `position_id` uniq, symbol/direction/prices/size/P&L/status |
| `orders` | order records | `order_id` uniq, side/quantity/status/filled_price |
| `execution_events` | audit trail | event_type, order/position refs, payload_json |
| `experience_records` | agent experience | agent_id index, timestamp, action_json, reward, done |
| `evaluation_results` | metric snapshots | experiment/agent, metric_name/value, details_json |
| `dataset_metadata` | Parquet dataset registry | `dataset_id` uniq, source, licence, path, counts, version |

All tables: surrogate PK + `created_at`/`updated_at` (experience records key
on their domain timestamp). Foreign-key integrity: `agents.generation_id →
generations.generation_id`. Connection pooling via SQLAlchemy engine
args; sessions use commit/rollback scopes (`database/connection.py`).

Migrations: Alembic (`alembic/`, initial revision `0001_initial_schema`).
URL from `RUDRA_DATABASE_URL`; no credentials in repo files.

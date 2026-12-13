# Architecture

## Subsystem boundaries

| Subsystem | Responsibility | May depend on |
|---|---|---|
| `core/` | config, logging, errors, shared IDs/types | stdlib/pydantic |
| `data/` | OHLCV schemas, validation, Parquet/DuckDB, ingestion interfaces | core |
| `environment/` | Gymnasium simulation, observations, action mechanics, reward plumbing | core, data, execution (models) |
| `agents/` | agent contract, state envelope, registry | core, environment (types) |
| `execution/` | orders, independent positions, **risk engine** | core |
| `evolution/` | population/evaluation *interfaces* only | agents, environment |
| `memory/` | experience records + persistence protocol | core, database repos |
| `evaluation/` | descriptive metrics, generalisation interface, MLflow opt-in logging | core, execution models |
| `database/` | SQLAlchemy models/sessions/repos, Alembic | core |
| `api/` | FastAPI health/system-info only | core, database (ping) |
| `monitoring/` | health report type, Prometheus registry | — |

Enforced by `tests/architecture/test_boundaries.py` (e.g. agents never
import database/execution internals; data never imports agents).

## Communication flow

```
DataSource -> validate_raw_rows/validate_records -> Parquet (raw, immutable)
Parquet -> DuckDB queries / RudraEnv(records)
Agent.act(MarketObservation) -> TradingAction (REQUEST)
TradingAction -> OrderManager -> RiskEngine.validate -> PositionManager
              -> ExecutionResult (accepted/rejected, reason)
Env step -> reward (injectable; default = P&L delta plumbing) + next obs
ExperienceRecord -> repository (PostgreSQL via SQLAlchemy; agents never touch DB)
Experiment metrics -> evaluation + optional MLflow (opt-in)
```

## Key invariants

- **Agent = requester, execution = authority.** Risk rejection is explicit.
- **One net direction per symbol** (no deliberate hedging; no auto-close).
- **Positions are independent** (own id, lifecycle, P&L history, excursions).
- **Raw data immutable**; processing operates on validated copies.
- **Simulation-only**: `Settings.mode` accepts only `simulation`.
- **Reproducibility**: seeds + `ExperimentIdentifier` + config snapshots.

## Deliberately unresolved (see EVOLUTION_RESEARCH.md)

Reward function, RL/evolutionary algorithm, network/memory architecture,
inheritance/mutation/selection, Gym action representation (current
`Discrete(4)` is a documented provisional placeholder, ADR-0004).

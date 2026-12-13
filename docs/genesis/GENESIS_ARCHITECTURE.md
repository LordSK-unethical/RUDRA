# Genesis Architecture

| Module | Responsibility |
|---|---|
| `market_data.py` | OHLCV loaders (CSV/Parquet/Pandas/Polars), validation, dataset metadata + checksum, sequential access, `MarketClock` |
| `config.py` | `GenesisConfig`: costs, leverage/margin, risk limits, episode range/policy (all `Decimal` money) |
| `models.py` | `GenesisAction`, `GenesisPosition`, `ExecutionRecord`, ledger events |
| `accounting.py` | `AccountLedger`: balance/equity/margin/exposure, append-only financial events, invariant recomputation |
| `risk.py` | `GenesisRiskEngine`: independent accept/reject decisions with reasons |
| `execution.py` | Next-bar market execution, spread/slippage/fees, SL/TP scan incl. gap + ambiguity policy |
| `env.py` | `GenesisEnv`: Gymnasium integration, event sequencing, Dict observations, Gym translator, episode lifecycle |
| `recording.py` | Append-only `EpisodeRecorder` (JSONL), replay action reconstruction |
| `replay.py` | Deterministic re-execution of recorded actions; equivalence check |
| `rewards.py` | Replaceable reward adapters (zero default; experimental equity-delta) |
| `evaluation.py` | Descriptive metrics engine + chronological train/val/test split |
| `persistence.py` | Episode → SQLAlchemy rows (SQLite/PostgreSQL-compatible) |

Flow per step: observation(bar t) → agent request → validation (structural
+ risk) → immediate SL/TP management *or* next-bar market execution →
SL/TP scan on new bar → mark-to-close → accounting snapshot → recorder →
reward (adapter) → next observation. Agents hold no mutable references:
observations are fresh NumPy arrays and `info` snapshots are new dicts of
strings. Position/account state changes only inside execution/accounting.

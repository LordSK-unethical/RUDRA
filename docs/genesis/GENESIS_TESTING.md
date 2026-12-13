# Genesis Testing

```powershell
uv run pytest tests/genesis -q     # Genesis suite (synthetic, labelled)
uv run pytest -q                   # full suite incl. foundation
uv run python scripts/genesis_demo.py
```

| File | Covers |
|---|---|
| `test_market_data_genesis.py` | CSV/Parquet/Pandas/Polars loaders, duplicate/unsorted rejection, invalid OHLC, clock progression, no-lookahead windows, missing-bar reporting, metadata |
| `test_genesis_env.py` | Gymnasium checker (spaces, determinism), next-bar price w/ spread+slippage+fee exact values, BUY/SELL/CLOSE/HOLD, accounting invariants & fee-once, no-hedging + opposite-after-close, multiple/partial positions, SL/TP management rules, risk rejections, termination/truncation/end policy, short sign, opt-in reward |
| `test_execution_sltp.py` | SL touch, gap-through-stop at open, TP never better than requested, ambiguous bar → adverse-first (flagged), short-side SL, MFE/MAE |
| `test_replay_evaluation_persistence.py` | Replay equivalence, two-run equivalence, JSONL round-trip, metrics + split, SQLite persistence (episode/actions), Hypothesis long/short P&L formula |

All data is synthetic and labelled (`SYNTHETIC-DATA-FOR-INFRASTRUCTURE-TESTS-ONLY`
in the demo; `source="synthetic-test"` in fixtures). Failure policy: fix
the engine or the expectation with a documented reason — never skip/hide.

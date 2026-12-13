# Replay & Reproducibility

Determinism inputs: dataset (checksum-recorded), `GenesisConfig`,
initial cash, seed (recorded; Genesis mechanics are deterministic given
actions — no RNG in pricing), and the agent action sequence.

**Canonical IDs:** per episode, actions `act_000000…`, positions
`pos_000001…`, executions `exe_000001…` are sequential, so identical
inputs produce identical economics *and* identical info payloads
(Gymnasium's determinism checker passes). Execution/slippage/fee math
is `Decimal`, avoiding float-order sensitivity in the ledger.

**Recording:** `EpisodeRecorder` is append-only with monotonic `seq`:
episode_start (dataset metadata + config snapshot), every action with
outcome/reason, every execution, position/account snapshots, reward,
episode_end + summary. `to_jsonl()`/`from_jsonl()` round-trip exactly.

**Replay:** `replay_recorder(dataset, config, recorder)` rebuilds actions
from the log and re-executes; `summaries_equivalent()` compares steps,
metrics and Decimal balances/equities. Verified by tests: scripted runs
replay to identical economics, and the demo (`scripts/genesis_demo.py`)
prints `Reproducible: True` for two fresh runs. Note: agent-side code
that itself uses randomness must seed itself — Genesis guarantees
environment-side determinism given the action sequence.

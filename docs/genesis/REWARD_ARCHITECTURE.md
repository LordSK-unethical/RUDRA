# Reward Architecture

**Genesis does not finalize RUDRA's reward function.** Four distinct
concepts are kept separate in code:

1. **Trading outcomes** — realised/unrealised P&L per position (`models.py`).
2. **Accounting results** — Decimal ledger (`accounting.py`).
3. **Evaluation metrics** — descriptive statistics (`evaluation.py`); never
   fed back into trading decisions by the env.
4. **Learning reward** — a replaceable `RewardAdapter` protocol
   (`rewards.py`), called once per step with equity/realised deltas.

Default adapter: `ZeroReward` (`"zero-default"`) — Genesis runs correctly
with reward = 0.0. `EquityDeltaReward` (`"experimental-equity-delta"`)
exists **only** as plumbing for tests/demos and is labelled experimental
everywhere it appears; it is not RUDRA's reward function, and P&L alone
is not intelligence. The active adapter name + per-step reward values are
recorded in the episode event log and persisted config, so any future
experiment's reward definition is explicit and reproducible. Choosing a
real reward remains an open research decision (see
`docs/EVOLUTION_RESEARCH.md`) requiring its own ADR + experiments.

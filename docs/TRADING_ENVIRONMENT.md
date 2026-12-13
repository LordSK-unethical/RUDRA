# Trading Environment

`RudraEnv` (`src/rudra/environment/base.py`) is a Gymnasium-compatible
(`gymnasium.Env`) simulation over an in-memory OHLCV series.

- `reset(seed=...)` → initial feature vector + info. Reproducible.
- `step(action)` / `step_structured(TradingAction)` → next observation,
  reward, terminated (data exhausted), truncated (`max_steps`), info with
  execution outcome.
- Observation: raw OHLCV window (shape-stable padding at episode start) +
  account facts + open-position count. No indicators/features are computed
  for the agent — representation is a research decision.
- Actions are *requests* (`OPEN`/`CLOSE`/`NO_OP` mechanics with size,
  optional stop-loss/take-profit, target position id). They pass through
  the risk engine at the current bar's close (simulation fill).
- Provisional Gym mapping `Discrete(4)`: 0=no-op, 1=open long (size 1),
  2=open short (size 1), 3=close oldest. **Placeholder plumbing only**
  (ADR-0004) — research will replace it.
- Reward: injectable; default is P&L-delta accounting plumbing, explicitly
  not a chosen reward function (ADR/EVOLUTION_RESEARCH).
- Positions are independent; opposite-direction opens on the same symbol
  are rejected (no deliberate hedging, no automatic opposite-order closing).
- Agents receive an `AccountState` snapshot; only the execution layer
  mutates authoritative account state.

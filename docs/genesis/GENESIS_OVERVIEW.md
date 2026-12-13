# Genesis Overview

Genesis (`src/rudra/genesis/`, v1.0) is RUDRA's first complete trading
simulation environment: a neutral, deterministic, historical bar-based
simulator in which an agent receives raw market observations, account and
position facts, submits strongly-typed action *requests*, and observes
validated consequences.

**Scope:** single instrument, multiple independently managed positions,
market orders at next-bar execution, configurable spread/slippage/fees,
position-specific SL/TP, Decimal accounting with margin, risk limits,
append-only event recording, deterministic replay, descriptive evaluation.
Simulation only — no broker, no live orders.

**Explicitly out of scope:** any trading intelligence, indicators,
strategies, learned behaviour, final reward function, limit/stop-entry
orders, multi-instrument portfolios, live data. The foundation
`RudraEnv` remains available; Genesis supersedes it for new work and
reuses core/data/database infrastructure rather than replacing it.

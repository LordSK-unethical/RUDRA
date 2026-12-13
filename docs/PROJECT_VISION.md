# Project Vision — RUDRA

**The programmer defines the boundaries. RUDRA discovers the strategy.**

RUDRA is an autonomous trading intelligence research project. Its aim is an
agent that discovers trading behaviour through observation, experimentation,
consequences, learning and evolutionary improvement — not an agent that
applies rules a programmer wrote about RSI, MACD, moving averages, support
and resistance, or candlestick patterns.

## Principles (binding)

1. **No hardcoded trading knowledge** in the framework: no indicators-as-
   signals, no entry/exit rules, no market-structure interpretations.
2. **Computational/mechanical capabilities are not knowledge**: raw OHLCV,
   timestamps, account/position facts, execution mechanics, rewards and
   experience recording are provided as primitives.
3. **Intelligence is replaceable**: the agent/evolution layer can change
   without touching data, execution, or storage.
4. **No premature algorithm selection**: neural architecture, RL algorithm,
   evolutionary algorithm, reward function, memory architecture, inheritance
   and mutation are open research decisions.
5. **Reproducibility**: every experiment is identifiable and rerunnable
   (seed, config, dataset version, env version, metrics, results).
6. **Data integrity**: raw observations are immutable; validation reports,
   never silently fills or discards.
7. **Independent positions; no deliberate hedging.**
8. **Risk boundaries are independent of intelligence**: agents request,
   the execution layer validates and may reject.
9. **Simulation first**: no live broker connection in this phase; live
   execution is a separately approved future phase.

What this foundation is *not*: a trading bot, a strategy, or evidence of
profitability. It is the laboratory in which discovery can happen safely.

# Evolution Research — Unresolved Decisions

This foundation intentionally leaves the following **open**. DEAP is
installed experimentally; choosing it (or anything else) requires a new ADR
backed by experiments, not an assumption baked into the scaffold.

## Unresolved research decisions

1. **Reward/fitness function** — P&L alone does not represent intelligence.
   Candidates to *study*: risk-adjusted return, drawdown penalties,
   excursion shape, consistency, turnover/cost sensitivity. Default in
   code is P&L-delta plumbing only.
2. **Learning algorithm** — RL (value/policy/actor-critic/off-policy),
   evolutionary strategies, neuroevolution, hybrids: undecided.
3. **Network/policy representation** — architecture, capacity, recurrence,
   memory (incl. experience replay design in `memory/`).
4. **Evolutionary algorithm** — selection, mutation/crossover operators,
   population sizing, speciation/niching (if any): undecided.
5. **Inheritance** — what children inherit (weights? behaviour? state?),
   Lamarckian vs Darwinian effects.
6. **Action & observation representation** — current `Discrete(4)` Gym
   mapping and raw-window vector are provisional placeholders.
7. **Generalisation protocol** — train/test splits, regimes, assets,
   timeframes; `evaluation/generalization.py` is an interface only.
8. **Evaluation metrics weighting** — how net P&L, drawdown, win rate,
   profit factor, MFE/MAE, risk-adjusted returns combine (if at all).

## What exists now

- `EvolutionEngine` ABC: `initialise_population`, `evaluate_population`,
  `evolve_one_generation` (contract only, no algorithm).
- `run_episode` plumbing + `make_evaluator` (fresh env per member).
- `GenerationRecord` bookkeeping; DB tables for generations/agents/results.

## Method

Decisions above must be made by controlled experiments recorded in MLflow/
experiments, with seeds/configs/dataset versions — then captured as ADRs.

# ADR-0004: Provisional Gym action mapping and reward plumbing

- **Status:** accepted as *placeholder* (research decision pending)
- **Context:** a Gymnasium env needs *some* action space and reward to be
  testable, but choosing them would prejudge agent research.
- **Decision:** `Discrete(4)` mapping (no-op/open-long/open-short/close-oldest,
  size 1) labelled PROVISIONAL in code/docs; structured `TradingAction` is
  the primary path. Reward defaults to P&L-delta plumbing, injectable.
- **Consequences:** plumbing is verified end-to-end (dummy agent, env tests)
  without claiming a strategy or fitness definition. Replace via research ADR.

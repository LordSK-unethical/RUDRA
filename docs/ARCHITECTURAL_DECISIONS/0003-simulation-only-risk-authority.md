# ADR-0003: Simulation-only mode; execution layer is risk authority

- **Status:** accepted (foundation, binding until a live-phase ADR supersedes)
- **Context:** project rules forbid live trading and agent bypass of risk.
- **Decision:** `mode` restricted to `simulation`; agents emit requests;
  `OrderManager`+`RiskEngine`+`PositionManager` validate/accept/reject;
  no-hedging rule enforced in `PositionManager`; API exposes no execution
  endpoints; DB access is repository-mediated, never from agents.
- **Consequences:** safety properties are testable now (unit/architecture/
  security tests); a future live phase must re-open this decision explicitly.

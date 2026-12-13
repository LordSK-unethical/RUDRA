# Risk Boundaries & Security

## Principle

Safety and account constraints live **outside** agent intelligence. An
agent decision is a request; the execution layer is the authority.

## Enforcement points (`src/rudra/execution/`)

- `RiskEngine.validate_new_position`: positive size/price, `max_position_size`,
  `max_open_positions`, `max_gross_exposure` (config `RiskConfig`, env-overridable).
- `PositionManager`: independent per-position state; invalid lifecycle
  operations raise `PositionError`; opposite-direction open on same symbol
  rejected (**no deliberate hedging**, no automatic opposite-order closing).
- `OrderManager`: the *only* path request→position; risk first, then
  position rules; every outcome is an explicit `ExecutionResult`.
- `Position` invariants: stop-loss side validation, positive prices/sizes.

## Simulation-only guarantees

- `Settings.mode` accepts only `simulation`; `live` fails validation.
- No broker client code, no live order endpoints in the API, no credentials
  in source (architecture/security tests enforce this in-repo).
- Agents cannot import database/execution internals; no direct DB access
  from policies; account state is mutated only by the execution layer.
- No unsafe(dynamic) code execution or untrusted deserialisation helpers;
  agent state is JSON-safe dicts.
- Secrets via env only; `.env.example` placeholders must be changed locally;
  `.env` is gitignored. Logs never include credentials (logging code has no
  secret-bearing fields; reviewers must keep it that way).

## Future live phase (not now)

Any live execution requires a separate, explicitly approved phase with its
own ADR, broker-integration design, and risk review. Nothing here enables it.

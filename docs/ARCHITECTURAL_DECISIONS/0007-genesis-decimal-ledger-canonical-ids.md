# ADR-0007: Genesis Decimal ledger + canonical sequential IDs

- **Status:** accepted (Genesis v1)
- **Context:** float ledgers accumulate representation error and random
  UUIDs break info-level determinism (Gymnasium checker) and replay
  equality of position references.
- **Decision:** all money/quantity math in `Decimal` (converted via `str`
  from int/float inputs); balance changes only through append-only ledger
  events; per-episode sequential IDs (`act_000000`, `pos_000001`,
  `exe_000001`) assigned by Genesis/engine. Gym observations cast to
  float32 at the boundary only.
- **Consequences:** exact fee/P&L accounting (tested), replay compares
  equal by construction; IDs are episode-scoped (persist with episode_id).

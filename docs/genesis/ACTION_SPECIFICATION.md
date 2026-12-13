# Action Specification

External contract: `GenesisAction` (typed dataclass). The env stamps
`sim_timestamp` and assigns a canonical per-episode `action_id`
(`act_000000`, …) at submission. Every submitted action is recorded with
accepted/rejected outcome; invalid actions never mutate state.

| Action | Required fields | Semantics / validation |
|---|---|---|
| `HOLD` | — | No trading action. Always available. |
| `BUY` | instrument, quantity>0 | New **long** position (never modifies/closes others). Risk-checked; optional SL/TP validated vs reference. |
| `SELL` | instrument, quantity>0 | New **short** position. Opposite open position in same instrument → rejected (no hedging). |
| `CLOSE` | position_id, quantity optional | Closes **that** position only; quantity < remaining ⇒ partial close. Unknown/closed id or excess quantity ⇒ rejected. |
| `SET_SL` / `SET_TP` | position_id, value>0 | Requires the level to be currently unset (else use MODIFY). Side validated vs entry price. Applies immediately. |
| `MODIFY_SL` / `MODIFY_TP` | position_id, value>0 | Requires an existing level. Applies immediately. |
| `REMOVE_SL` / `REMOVE_TP` | position_id | Requires existing level and `allow_remove_sl_tp` config. |

Malformed actions (missing instrument/quantity/position/value) raise
`AgentError` at construction (structured path) — the Gym translator maps
absent/invalid position slots to a recorded rejection instead of crashing.
Rejections are explicit `ExecutionRecord`s (status `rejected` + reason)
for market orders, and recorded `action` events for management requests.

**Gym encoding** (`env.action_space`, a translator — not the contract):
`Dict{type: Discrete(10), quantity: Box(1), position_slot: Discrete(slots+1)
(1-based over open positions in creation order, 0=none), stop_loss: Box(1),
take_profit: Box(1)}`. Quantity `0` on CLOSE means full close.

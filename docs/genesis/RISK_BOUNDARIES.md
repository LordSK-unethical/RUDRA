# Risk Boundaries (Genesis)

Independent of agent intelligence (`genesis/risk.py` + structural rules).
The agent requests; Genesis decides and records the reason. Limits are
safety boundaries only — Genesis never sizes, adjusts, or "improves" a
requested trade.

| Limit (config) | Effect |
|---|---|
| `max_order_quantity`, `max_position_size` | reject oversized opens |
| `max_open_positions` | reject beyond slot/count cap |
| `max_gross_exposure` | reject opens breaching exposure cap (reference = current close) |
| `leverage`, `min_available_margin` | margin-checked opens; no unlimited leverage |
| `max_drawdown_fraction` (optional) | emergency stop at configured peak-equity drawdown |
| structural | quantity>0, known instrument, open position exists, close qty ≤ remaining, SL/TP side + SET/MODIFY/REMOVE preconditions |
| no-hedging | opposite open in same instrument ⇒ reject (close explicitly first) |

Every rejection produces a recorded outcome + `ExecutionRecord` (market
orders) and never mutates account/position state. Emergency stops close
positions at the current close and terminate the episode with
`account_stopped=true`; they never erase records. Simulation-only: no
broker, no live path (unchanged from foundation ADR-0003).

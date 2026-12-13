# Observation Specification

`GenesisEnv.reset/step` return a Gymnasium `Dict` observation (all
`float32`, bounds ±∞ because raw prices are unbounded). Every field is a
fresh snapshot array — no simulator objects or mutable references leak.

| Key | Shape | Contents (units) |
|---|---|---|
| `market` | `(window_size, 5)` | Raw OHLCV of the last `window_size` bars up to and including the current bar, oldest→newest: `[open, high, low, close, volume]` in dataset price units. Historical only; padded at episode start by repeating the earliest bar. **No indicators.** |
| `account` | `(10,)` | `[initial_balance, balance, equity, available_margin, used_margin, realized_pnl_gross, unrealized_pnl, transaction_costs, gross_exposure, open_position_count]` — account currency units (Decimal-exact internally, cast to float32 for Gym). |
| `positions` | `(max_position_slots, 8)` | One row per open position in creation order, zero-padded: `[present(0/1), direction(+1 long / −1 short), entry_price, mark_price, remaining_quantity, stop_loss(0=none), take_profit(0=none), unrealized_pnl]`. |
| `env` | `(4,)` | `[step_count, episode_progress(0..1), remaining_bars, is_last_bar(0/1)]` |

Availability rules: the market window contains bars with timestamp ≤ the
current clock bar; account/position rows reflect state after the previous
step's executions and marks. Rich string snapshots (position ids, SL/TP,
age, excursions, full account dict, timestamps) are in `info`, which is
also a copy. Deterministic given seed + action sequence.

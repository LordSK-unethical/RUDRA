# Accounting Rules

Single-currency `Decimal` ledger (`genesis/accounting.py`). **Balance**
changes only via append-only `FinancialEvent`s (entry fee, realised gross
P&L, exit fee) — `invariants_hold()` recomputes balance from the ledger
and checks quantity bounds.

- `balance = initial_cash + Σ realised gross P&L − Σ booked fees`
  (entry fees booked at open, exit fees at close — each exactly once).
- `unrealized = Σ` gross mark-to-market P&L over remaining quantities
  (exit fee not deducted until booked at close).
- `equity = balance + unrealized` (entry fees already sit in balance, so
  no double subtraction).
- `gross_exposure = Σ |mark × remaining|`; `used_margin = exposure /
  leverage`; `available_margin = equity − used_margin`.
- New positions require `available − required_margin ≥ min_available_margin`.

**Safety responses (distinct states, records preserved):** equity ≤ 0 →
insolvent stop: all positions closed at current close, episode
terminated, `account_stopped=true`. Drawdown from peak equity ≥
`max_drawdown_fraction` (if configured) → same shape with `risk_stop`.
Action rejected ≠ position closed ≠ episode terminated ≠ account stopped.

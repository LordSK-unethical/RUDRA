# Execution Model

**Timing (conservative, tested):** an action submitted against bar *t*'s
observation executes at bar *t+1*'s **open**. No order ever fills at a
price the agent could only know afterwards. SL/TP *management* requests
(set/modify/remove) apply immediately (they execute nothing). A market
order submitted on the final bar has no next bar ⇒ rejected
(`no next bar available`), then the episode-end policy applies.

**Bid/ask pricing** (`spread_bps` = total spread; half applied per side):
long entry & short exit pay ask = base·(1 + spread/2 + slippage);
short entry & long exit receive bid = base·(1 − spread/2 − slippage),
with `slippage_bps` always adverse. Spread/slippage costs are recorded
per execution vs the base price × quantity.

**Fees** (`fee_kind`): `none | fixed_per_order | per_unit |
proportional_bps` (of notional). Recorded exactly per execution and
booked once in the ledger (entry fee at open, exit fee at close).

**SL/TP engine:** every newly available bar is scanned per open position.
Long: SL if low ≤ SL, TP if high ≥ TP (short mirrored). **Gaps:** a
gap-through-stop fills at the bar open (worse than requested); a gapped
take-profit fills at exactly TP (never better). **Ambiguity:** if one bar
touches both SL and TP, intrabar order is unknowable → the adverse (SL)
outcome is applied first, flagged `ambiguous=true`, reason
`ambiguous_adverse_first` (`AmbiguityPolicy.ADVERSE_FIRST` — only v1
policy, ADR-0006). SL/TP fills also pay spread/slippage/fees.

**Priority per bar:** pending market-order executions at the open → SL/TP
scan → marks → safety stops (insolvency/risk-stop close-all) → truncation/
termination policies. A position closes at most once (`PositionError` on
double-close, which the scan skips via `is_open` checks).

Costs are configuration, never silently zero-by-default in reports: the
demo/test config (2bp spread, 1bp slippage, 5bp fee) is labelled as such.

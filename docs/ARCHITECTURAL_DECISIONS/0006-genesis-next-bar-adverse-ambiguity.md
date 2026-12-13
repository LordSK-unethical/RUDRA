# ADR-0006: Genesis next-bar execution; adverse-first OHLC ambiguity

- **Status:** accepted (Genesis v1)
- **Context:** bar data hides intrabar order and tempts lookahead
  (filling at the just-observed bar's close/open). Optimistic fills would
  silently fabricate edge.
- **Decision:** market orders submitted on bar t execute at bar t+1 open
  (bid/ask-adjusted); gap stops fill at open; gap take-profits fill at
  exactly TP; bars touching both SL and TP resolve SL-first, flagged
  `ambiguous` (`adverse_first`, the only v1 policy).
- **Consequences:** conservative, deterministic, testable; execution
  records carry spread/slippage/fee decomposition. More realistic models
  (tick/limit) would need new data assumptions + a superseding ADR.

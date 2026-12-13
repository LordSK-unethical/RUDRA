# Evaluation Metrics

`evaluate_episode()` (`src/rudra/genesis/evaluation.py`) is descriptive
only — it never selects actions and emits **no single intelligence score**
(profitability ≠ intelligence).

- **Profitability:** net P&L (net of exit fees per closed trade),
  gross profit/loss, profit factor (∞ if no losses), win rate, average
  win/loss, trade count.
- **Risk:** max drawdown (currency, from the equity curve), drawdown
  duration (steps underwater, longest spell), equity volatility (std of
  equity steps), max exposure, max margin utilisation, worst trade,
  largest losing streak.
- **Per position:** realised P&L net of exit fees, MFE, MAE, holding
  steps, position return fraction, direction/status.

**Generalisation protocol:** `split_dataset()` performs a chronological
train/validation/test partition (default 60/20/20, configurable). The
test segment is final and reserved for evaluation; chronological order
prevents any lookahead across splits. Foundation-level metrics in
`rudra/evaluation/` remain available unchanged.

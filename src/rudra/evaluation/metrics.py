"""Generic performance metrics over equity curves and realised trades.

These describe outcomes; they do not define fitness/reward (research).
Profitability alone is not intelligence — see risk/generalization modules.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence


def net_pnl(realized_pnls: Sequence[float]) -> float:
    return float(sum(realized_pnls))


def win_rate(realized_pnls: Sequence[float]) -> float:
    if not realized_pnls:
        return 0.0
    wins = sum(1 for p in realized_pnls if p > 0)
    return wins / len(realized_pnls)


def profit_factor(realized_pnls: Sequence[float]) -> float:
    gross_win = sum(p for p in realized_pnls if p > 0)
    gross_loss = abs(sum(p for p in realized_pnls if p < 0))
    if gross_loss == 0:
        return math.inf if gross_win > 0 else 0.0
    return gross_win / gross_loss


def max_drawdown(equity_curve: Sequence[float]) -> float:
    """Largest peak-to-trough decline (positive magnitude)."""
    peak = -math.inf
    worst = 0.0
    for v in equity_curve:
        peak = max(peak, v)
        worst = max(worst, peak - v)
    return float(worst)


def risk_adjusted_return(equity_curve: Sequence[float]) -> float:
    """Mean step return / std of step returns (Sharpe-like, rf=0).
    Descriptive only; annualisation is caller-defined."""
    if len(equity_curve) < 3:
        return 0.0
    rets = [(b - a) for a, b in itertools.pairwise(equity_curve)]
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / max(len(rets) - 1, 1)
    std = math.sqrt(var)
    return mean / std if std > 0 else 0.0

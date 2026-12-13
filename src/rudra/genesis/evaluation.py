"""Genesis evaluation engine: descriptive metrics only.

It measures outcomes; it never selects actions and never collapses
performance into a single "intelligence score" (profitability ≠
intelligence). Train/validation/test splitting is explicit so test data
cannot be silently reused for development.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from rudra.data.schemas.ohlcv import OHLCVRecord
from rudra.genesis.market_data import MarketDataset
from rudra.genesis.models import GenesisPosition


@dataclass(frozen=True)
class DatasetSplit:
    train: MarketDataset
    validation: MarketDataset
    test: MarketDataset


def split_dataset(
    dataset: MarketDataset, *, train_frac: float = 0.6, val_frac: float = 0.2
) -> DatasetSplit:
    """Chronological 60/20/20 (configurable) split. Test = final segment,
    reserved for evaluation only."""
    if not (0 < train_frac < 1 and 0 < val_frac < 1 and train_frac + val_frac < 1):
        raise ValueError("fractions must leave a non-empty test segment")
    recs = list(dataset.records)
    n = len(recs)
    i_train = max(1, int(n * train_frac))
    i_val = max(i_train + 1, int(n * (train_frac + val_frac)))
    if i_val >= n:
        raise ValueError("dataset too small for requested split")

    def mk(part: list[OHLCVRecord]) -> MarketDataset:
        return MarketDataset.from_records(
            part, source=dataset.metadata.source, timeframe=dataset.metadata.timeframe
        )

    return DatasetSplit(
        train=mk(recs[:i_train]), validation=mk(recs[i_train:i_val]), test=mk(recs[i_val:])
    )


def _drawdown_duration(equity: list[Decimal]) -> int:
    peak = equity[0] if equity else Decimal("0")
    longest = current = 0
    underwater = False
    for v in equity:
        if v >= peak:
            peak = v
            if underwater:
                longest = max(longest, current)
            underwater, current = False, 0
        else:
            underwater = True
            current += 1
    return max(longest, current if underwater else 0)


def evaluate_episode(
    positions: list[GenesisPosition],
    equity_curve: list[Decimal],
    *,
    exposure_curve: list[Decimal] | None = None,
    margin_utilisation_curve: list[Decimal] | None = None,
    final_equity: Decimal | None = None,
    initial_cash: Decimal | None = None,
) -> dict[str, Any]:
    closed = [p for p in positions if not p.is_open]
    pnls = [
        float(p.realized_pnl - p.exit_fees) for p in closed
    ]  # net of exit fees; entry fees in account
    wins = [x for x in pnls if x > 0]
    losses = [x for x in pnls if x < 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    net = sum(pnls)
    eq = [float(x) for x in equity_curve]
    max_dd = 0.0
    peak = -math.inf
    for v in eq:
        peak = max(peak, v)
        max_dd = max(max_dd, peak - v)
    steps = [b - a for a, b in itertools.pairwise(eq)]
    vol = 0.0
    if len(steps) > 1:
        mean = sum(steps) / len(steps)
        vol = math.sqrt(sum((s - mean) ** 2 for s in steps) / (len(steps) - 1))
    # largest losing streak (closed trades in close order)
    streak = worst_streak = 0
    for x in pnls:
        streak = streak + 1 if x < 0 else 0
        worst_streak = max(worst_streak, streak)
    per_position = []
    for p in positions:
        per_position.append(
            {
                "position_id": p.position_id,
                "direction": p.direction.value,
                "status": p.status.value,
                "realized_pnl_net": str(p.realized_pnl - p.exit_fees),
                "mfe": str(p.max_favourable_excursion),
                "mae": str(p.max_adverse_excursion),
                "holding_steps": (p.history[-1].get("step", p.entry_step) - p.entry_step)
                if p.history
                else 0,
                "return_fraction": str(
                    ((p.exit_price or p.mark_price) - p.entry_price)
                    / p.entry_price
                    * (1 if p.direction.value == "long" else -1)
                ),
            }
        )
    return {
        "net_pnl": net,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "profit_factor": (gross_profit / gross_loss)
        if gross_loss > 0
        else (math.inf if gross_profit > 0 else 0.0),
        "win_rate": (len(wins) / len(pnls)) if pnls else 0.0,
        "average_win": (gross_profit / len(wins)) if wins else 0.0,
        "average_loss": (sum(losses) / len(losses)) if losses else 0.0,
        "trade_count": len(pnls),
        "max_drawdown": max_dd,
        "drawdown_duration_steps": _drawdown_duration(equity_curve),
        "equity_volatility": vol,
        "max_exposure": str(max(exposure_curve)) if exposure_curve else "0",
        "max_margin_utilisation": str(max(margin_utilisation_curve))
        if margin_utilisation_curve
        else "0",
        "worst_trade": min(pnls) if pnls else 0.0,
        "largest_losing_streak": worst_streak,
        "final_equity": str(final_equity)
        if final_equity is not None
        else (str(eq[-1]) if eq else "0"),
        "initial_cash": str(initial_cash) if initial_cash is not None else None,
        "positions": per_position,
    }

"""Aggregate performance summary for one agent/episode."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from rudra.evaluation.metrics import (
    max_drawdown,
    net_pnl,
    profit_factor,
    risk_adjusted_return,
    win_rate,
)


@dataclass(frozen=True)
class PerformanceSummary:
    net_pnl: float
    win_rate: float
    profit_factor: float
    max_drawdown: float
    risk_adjusted_return: float
    trade_count: int

    @classmethod
    def from_series(
        cls, realized_pnls: Sequence[float], equity_curve: Sequence[float]
    ) -> PerformanceSummary:
        return cls(
            net_pnl=net_pnl(realized_pnls),
            win_rate=win_rate(realized_pnls),
            profit_factor=profit_factor(realized_pnls),
            max_drawdown=max_drawdown(equity_curve),
            risk_adjusted_return=risk_adjusted_return(equity_curve),
            trade_count=len(realized_pnls),
        )

    def to_dict(self) -> dict[str, float | int]:
        return {
            "net_pnl": self.net_pnl,
            "win_rate": self.win_rate,
            "profit_factor": self.profit_factor,
            "max_drawdown": self.max_drawdown,
            "risk_adjusted_return": self.risk_adjusted_return,
            "trade_count": self.trade_count,
        }

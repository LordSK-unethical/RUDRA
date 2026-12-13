"""Reward plumbing ONLY.

No final reward function is chosen in this foundation (research decision,
see docs/EVOLUTION_RESEARCH.md). The default is realised+unrealised P&L
delta — a transparent accounting fact, explicitly NOT a claim that P&L
alone represents intelligence. Reward functions are injectable.
"""

from __future__ import annotations

from collections.abc import Callable

RewardFn = Callable[[float, float], float]  # (realized_delta, unrealized_delta) -> reward


def pnl_delta_reward(realized_delta: float, unrealized_delta: float) -> float:
    return realized_delta + unrealized_delta


class RewardCalculator:
    def __init__(self, fn: RewardFn = pnl_delta_reward) -> None:
        self._fn = fn

    def __call__(self, realized_delta: float, unrealized_delta: float) -> float:
        return float(self._fn(realized_delta, unrealized_delta))

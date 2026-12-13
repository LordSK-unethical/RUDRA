"""Replaceable reward interface (Genesis does NOT choose RUDRA's reward).

Default adapter returns 0.0 (no approved reward). An experimental
accounting-based adapter (equity-delta) is provided for plumbing tests
only and must never be described as RUDRA's final reward function.
Reward calculation never lives inside execution/accounting code.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Protocol


class RewardAdapter(Protocol):
    name: str

    def reward(self, *, equity_delta: Decimal, realized_delta: Decimal) -> float: ...


class ZeroReward:
    """Neutral default: Genesis functions with no reward configured."""

    name = "zero-default"

    def reward(self, *, equity_delta: Decimal, realized_delta: Decimal) -> float:
        return 0.0


class EquityDeltaReward:
    """EXPERIMENTAL plumbing adapter only (not RUDRA's reward function)."""

    name = "experimental-equity-delta"

    def reward(self, *, equity_delta: Decimal, realized_delta: Decimal) -> float:
        return float(equity_delta)

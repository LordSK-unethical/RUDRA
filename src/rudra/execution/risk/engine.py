"""Risk engine: validates every requested action regardless of its source.

An agent decision is a *request*. Only the execution layer (risk engine +
position manager) can accept it. Rejection is an explicit result, never a
silent modification of the request.
"""

from __future__ import annotations

from dataclasses import dataclass

from rudra.core.config import RiskConfig
from rudra.execution.models import Position


@dataclass(frozen=True)
class RiskDecision:
    accepted: bool
    reason: str


class RiskEngine:
    def __init__(self, limits: RiskConfig) -> None:
        self._limits = limits

    @property
    def limits(self) -> RiskConfig:
        return self._limits

    def validate_new_position(
        self,
        *,
        symbol: str,
        size: float,
        reference_price: float,
        open_positions: list[Position],
        marks: dict[str, float],
    ) -> RiskDecision:
        if size <= 0:
            return RiskDecision(False, "position size must be positive")
        if reference_price <= 0:
            return RiskDecision(False, "reference price must be positive")
        if size > self._limits.max_position_size:
            return RiskDecision(False, "size exceeds max_position_size")
        if len(open_positions) + 1 > self._limits.max_open_positions:
            return RiskDecision(False, "max_open_positions reached")
        existing_gross = sum(
            abs(marks[str(p.symbol)] * p.size) for p in open_positions if str(p.symbol) in marks
        )
        if existing_gross + abs(reference_price * size) > self._limits.max_gross_exposure:
            return RiskDecision(False, "gross exposure limit exceeded")
        return RiskDecision(True, "accepted")

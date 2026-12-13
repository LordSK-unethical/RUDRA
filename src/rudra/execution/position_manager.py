"""Independent position lifecycle management.

Rules enforced here (mechanics, not strategy):
- each position has its own id/state/history (no shared management state);
- at most one *net direction* per symbol: opening an opposite-direction
  position while one is open is rejected (no deliberate hedging, and no
  automatic opposite-order closing);
- invalid lifecycle operations raise ``PositionError``.
"""

from __future__ import annotations

from rudra.core.exceptions import PositionError
from rudra.core.types import PositionId, Symbol
from rudra.execution.models import Position


class PositionManager:
    def __init__(self) -> None:
        self._positions: dict[str, Position] = {}

    def open_position(self, position: Position) -> Position:
        for existing in self._positions.values():
            if (
                existing.is_open
                and existing.symbol == position.symbol
                and existing.direction is not position.direction
            ):
                raise PositionError(
                    "opposite-direction position on same symbol rejected "
                    "(deliberate hedging prohibited; close first)"
                )
        self._positions[str(position.position_id)] = position
        return position

    def get(self, position_id: PositionId | str) -> Position:
        try:
            return self._positions[str(position_id)]
        except KeyError:
            raise PositionError(f"unknown position {position_id}") from None

    def close_position(self, position_id: PositionId | str, exit_price: float) -> Position:
        pos = self.get(position_id)
        pos.close(exit_price)
        return pos

    def open_positions(self, symbol: Symbol | None = None) -> list[Position]:
        return [
            p
            for p in self._positions.values()
            if p.is_open and (symbol is None or p.symbol == symbol)
        ]

    def all_positions(self) -> list[Position]:
        return list(self._positions.values())

    def total_unrealized_pnl(self, marks: dict[str, float]) -> float:
        total = 0.0
        for p in self.open_positions():
            if str(p.symbol) not in marks:
                raise PositionError(f"missing mark price for {p.symbol}")
            total += p.unrealized_pnl(marks[str(p.symbol)])
        return total

    def gross_exposure(self, marks: dict[str, float]) -> float:
        total = 0.0
        for p in self.open_positions():
            if str(p.symbol) not in marks:
                raise PositionError(f"missing mark price for {p.symbol}")
            total += abs(marks[str(p.symbol)] * p.size)
        return total

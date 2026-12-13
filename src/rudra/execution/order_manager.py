"""Order manager: the only path from a requested action to a position.

Applies risk validation first, then position-manager rules (including the
no-hedging rule). Simulation fills at the supplied reference price.
"""

from __future__ import annotations

from rudra.core.exceptions import PositionError
from rudra.core.types import Direction, PositionId, Symbol
from rudra.execution.models import ExecutionResult, Order, OrderSide, Position
from rudra.execution.position_manager import PositionManager
from rudra.execution.risk.engine import RiskEngine


class OrderManager:
    def __init__(self, risk: RiskEngine, positions: PositionManager) -> None:
        self._risk = risk
        self._positions = positions
        self._orders: dict[str, Order] = {}

    @property
    def positions(self) -> PositionManager:
        return self._positions

    def submit_open(
        self,
        *,
        symbol: Symbol,
        direction: Direction,
        size: float,
        reference_price: float,
        stop_loss: float | None = None,
        take_profit: float | None = None,
    ) -> ExecutionResult:
        marks = {str(p.symbol): reference_price for p in self._positions.open_positions()}
        marks[str(symbol)] = reference_price
        decision = self._risk.validate_new_position(
            symbol=str(symbol),
            size=size,
            reference_price=reference_price,
            open_positions=self._positions.open_positions(),
            marks=marks,
        )
        order = Order(symbol=symbol, side=_side(direction), quantity=size)
        if not decision.accepted:
            from rudra.core.types import OrderStatus

            order.status = OrderStatus.REJECTED
            self._orders[str(order.order_id)] = order
            return ExecutionResult(False, decision.reason, order_id=order.order_id)
        position = Position(
            symbol=symbol,
            direction=direction,
            entry_price=reference_price,
            size=size,
            stop_loss=stop_loss,
            take_profit=take_profit,
        )
        try:
            self._positions.open_position(position)
        except PositionError as exc:
            from rudra.core.types import OrderStatus

            order.status = OrderStatus.REJECTED
            self._orders[str(order.order_id)] = order
            return ExecutionResult(False, str(exc), order_id=order.order_id)
        from rudra.core.types import OrderStatus

        order.status = OrderStatus.FILLED
        order.filled_price = reference_price
        self._orders[str(order.order_id)] = order
        return ExecutionResult(
            True,
            "filled (simulation)",
            order_id=order.order_id,
            position_id=position.position_id,
            filled_price=reference_price,
        )

    def submit_close(
        self, position_id: PositionId | str, reference_price: float
    ) -> ExecutionResult:
        try:
            pos = self._positions.close_position(position_id, reference_price)
        except PositionError as exc:
            return ExecutionResult(False, str(exc))
        return ExecutionResult(
            True,
            "closed (simulation)",
            position_id=pos.position_id,
            filled_price=reference_price,
            realized_pnl=pos.realized_pnl,
        )

    def orders(self) -> list[Order]:
        return list(self._orders.values())


def _side(direction: Direction) -> OrderSide:
    return OrderSide.BUY if direction is Direction.LONG else OrderSide.SELL

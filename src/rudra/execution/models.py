"""Order, position and account mechanics models.

These models describe *mechanics* (what an order/position is), never
trading decisions (when/why to trade).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from rudra.core.exceptions import PositionError
from rudra.core.types import (
    Direction,
    OrderId,
    OrderStatus,
    PositionId,
    PositionStatus,
    Symbol,
    new_id,
    utcnow,
)
from rudra.data.schemas.ohlcv import OHLCVRecord


class OrderSide(StrEnum):
    BUY = "buy"
    SELL = "sell"


@dataclass
class Order:
    symbol: Symbol
    side: OrderSide
    quantity: float
    order_id: OrderId = field(default_factory=lambda: new_id("ord"))  # type: ignore[assignment]
    status: OrderStatus = OrderStatus.PENDING
    created_at: datetime = field(default_factory=utcnow)
    filled_price: float | None = None

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise PositionError("order quantity must be positive")


@dataclass
class Position:
    """Independently managed position with its own lifecycle and P&L history."""

    symbol: Symbol
    direction: Direction
    entry_price: float
    size: float
    stop_loss: float | None = None
    take_profit: float | None = None
    position_id: PositionId = field(default_factory=lambda: new_id("pos"))  # type: ignore[assignment]
    status: PositionStatus = PositionStatus.OPEN
    opened_at: datetime = field(default_factory=utcnow)
    closed_at: datetime | None = None
    exit_price: float | None = None
    realized_pnl: float = 0.0
    # excursion tracking (price extremes seen while open)
    max_favourable_price: float | None = None
    max_adverse_price: float | None = None
    pnl_history: list[tuple[datetime, float]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.size <= 0:
            raise PositionError("position size must be positive")
        if self.entry_price <= 0:
            raise PositionError("entry_price must be positive")
        if (
            self.direction is Direction.LONG
            and self.stop_loss is not None
            and self.stop_loss >= self.entry_price
        ):
            raise PositionError("long stop_loss must be below entry_price")
        if (
            self.direction is Direction.SHORT
            and self.stop_loss is not None
            and self.stop_loss <= self.entry_price
        ):
            raise PositionError("short stop_loss must be above entry_price")
        self.max_favourable_price = self.entry_price
        self.max_adverse_price = self.entry_price

    @property
    def is_open(self) -> bool:
        return self.status is PositionStatus.OPEN

    def unrealized_pnl(self, mark_price: float) -> float:
        sign = 1.0 if self.direction is Direction.LONG else -1.0
        return sign * (mark_price - self.entry_price) * self.size

    def update_with_price(self, price: float, record: OHLCVRecord | None = None) -> float:
        """Record excursion + mark-to-market P&L. Returns unrealised P&L."""
        if not self.is_open:
            raise PositionError(f"cannot update closed position {self.position_id}")
        fav = self.max_favourable_price or self.entry_price
        adv = self.max_adverse_price or self.entry_price
        if self.direction is Direction.LONG:
            fav, adv = max(fav, price), min(adv, price)
        else:
            fav, adv = min(fav, price), max(adv, price)
        self.max_favourable_price, self.max_adverse_price = fav, adv
        upnl = self.unrealized_pnl(price)
        self.pnl_history.append((record.timestamp if record else utcnow(), upnl))
        return upnl

    @property
    def max_favourable_excursion(self) -> float:
        """Best mark-to-market excursion in currency terms (0 if never favourable)."""
        if self.max_favourable_price is None:
            return 0.0
        return max(0.0, self.unrealized_pnl(self.max_favourable_price))

    @property
    def max_adverse_excursion(self) -> float:
        """Worst mark-to-market excursion as a positive magnitude."""
        if self.max_adverse_price is None:
            return 0.0
        return max(0.0, -self.unrealized_pnl(self.max_adverse_price))

    def close(self, exit_price: float, at: datetime | None = None) -> float:
        """Close the position, realising P&L. Invalid on closed positions."""
        if not self.is_open:
            raise PositionError(f"position {self.position_id} already closed")
        if exit_price <= 0:
            raise PositionError("exit_price must be positive")
        close_at = at or utcnow()
        self.update_with_price(exit_price)
        # update_with_price appended with utcnow; normalise last timestamp
        if self.pnl_history:
            self.pnl_history[-1] = (close_at, self.pnl_history[-1][1])
        self.exit_price = exit_price
        self.closed_at = close_at
        self.status = PositionStatus.CLOSED
        self.realized_pnl = self.unrealized_pnl(exit_price)
        return self.realized_pnl


@dataclass
class AccountState:
    """Account snapshot. Agents receive copies/views; only the execution
    layer mutates authoritative state (agents cannot manipulate it directly)."""

    cash: float = 0.0
    equity: float = 0.0
    realized_pnl: float = 0.0
    currency: str = "USD"

    def apply_close(self, pnl: float) -> None:
        self.realized_pnl += pnl
        self.cash += pnl
        self.equity = self.cash


@dataclass(frozen=True)
class ExecutionResult:
    """Outcome of one submitted action through the execution layer."""

    accepted: bool
    reason: str
    order_id: OrderId | None = None
    position_id: PositionId | None = None
    filled_price: float | None = None
    realized_pnl: float = 0.0
    timestamp: datetime = field(default_factory=utcnow)

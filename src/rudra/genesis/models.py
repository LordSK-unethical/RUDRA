"""Genesis financial models: typed actions, positions, executions, ledger.

Financial quantities/prices are ``Decimal``. These are mechanics models —
they contain no trading decisions of any kind.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from rudra.core.exceptions import AgentError, PositionError
from rudra.core.types import Direction, new_id


class ActionType(StrEnum):
    HOLD = "hold"
    BUY = "buy"  # new long position
    SELL = "sell"  # new short position
    CLOSE = "close"  # close identified position (optionally partially)
    SET_SL = "set_sl"
    MODIFY_SL = "modify_sl"
    REMOVE_SL = "remove_sl"
    SET_TP = "set_tp"
    MODIFY_TP = "modify_tp"
    REMOVE_TP = "remove_tp"


@dataclass(frozen=True)
class GenesisAction:
    """A strongly-typed agent *request*. The env stamps ``sim_timestamp``
    and assigns ``action_id`` at submission if unset."""

    type: ActionType = ActionType.HOLD
    instrument: str | None = None
    position_id: str | None = None
    quantity: Decimal | None = None
    stop_loss: Decimal | None = None
    take_profit: Decimal | None = None
    action_id: str = field(default_factory=lambda: new_id("act"))
    sim_timestamp: datetime | None = None

    def __post_init__(self) -> None:
        t = self.type
        if t in (ActionType.BUY, ActionType.SELL):
            if self.instrument is None:
                raise AgentError(f"{t} requires instrument")
            if self.quantity is None or self.quantity <= 0:
                raise AgentError(f"{t} requires quantity > 0")
        elif t is ActionType.CLOSE:
            if self.position_id is None:
                raise AgentError("CLOSE requires position_id")
            if self.quantity is not None and self.quantity <= 0:
                raise AgentError("CLOSE quantity must be > 0 when given")
        elif t in (
            ActionType.SET_SL,
            ActionType.MODIFY_SL,
            ActionType.SET_TP,
            ActionType.MODIFY_TP,
        ):
            if self.position_id is None:
                raise AgentError(f"{t} requires position_id")
            val = (
                self.stop_loss
                if "SL" in t.value.upper() and t in (ActionType.SET_SL, ActionType.MODIFY_SL)
                else self.take_profit
            )
            if val is None or val <= 0:
                raise AgentError(f"{t} requires a positive SL/TP value")
        elif t in (ActionType.REMOVE_SL, ActionType.REMOVE_TP) and self.position_id is None:
            raise AgentError(f"{t} requires position_id")

    @classmethod
    def hold(cls) -> GenesisAction:
        return cls(type=ActionType.HOLD)

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "type": self.type.value,
            "instrument": self.instrument,
            "position_id": self.position_id,
            "quantity": str(self.quantity) if self.quantity is not None else None,
            "stop_loss": str(self.stop_loss) if self.stop_loss is not None else None,
            "take_profit": str(self.take_profit) if self.take_profit is not None else None,
            "sim_timestamp": self.sim_timestamp.isoformat() if self.sim_timestamp else None,
        }


class PositionStatus(StrEnum):
    CREATED = "created"
    OPEN = "open"
    PARTIALLY_CLOSED = "partially_closed"
    CLOSED = "closed"


class ClosingReason(StrEnum):
    MANUAL = "manual_close"
    STOP_LOSS = "stop_loss"
    TAKE_PROFIT = "take_profit"
    EPISODE_END = "episode_end"
    INSOLVENCY = "insolvency"
    RISK_STOP = "risk_stop"
    AMBIGUOUS_ADVERSE = "ambiguous_adverse_first"


@dataclass
class GenesisPosition:
    """Independently managed position with full lifecycle + cost accounting."""

    instrument: str
    direction: Direction
    entry_price: Decimal
    entry_timestamp: datetime
    initial_quantity: Decimal
    entry_step: int = 0
    stop_loss: Decimal | None = None
    take_profit: Decimal | None = None
    entry_fees: Decimal = Decimal("0")
    position_id: str = field(default_factory=lambda: new_id("pos"))
    status: PositionStatus = PositionStatus.CREATED
    remaining_quantity: Decimal = Decimal("0")
    mark_price: Decimal = Decimal("0")
    realized_pnl: Decimal = Decimal("0")
    exit_fees: Decimal = Decimal("0")
    exit_price: Decimal | None = None
    exit_timestamp: datetime | None = None
    closing_reason: ClosingReason | None = None
    max_favourable_price: Decimal | None = None
    max_adverse_price: Decimal | None = None
    # full lifecycle record (partial closes appended here)
    history: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.initial_quantity <= 0 or self.entry_price <= 0:
            raise PositionError("quantity and entry_price must be positive")
        if self.remaining_quantity == 0:
            self.remaining_quantity = self.initial_quantity
        self.mark_price = self.entry_price
        self.max_favourable_price = self.entry_price
        self.max_adverse_price = self.entry_price
        self._validate_sl_tp()
        if self.status is PositionStatus.CREATED:
            self.status = PositionStatus.OPEN
            self.history.append(
                {
                    "event": "created",
                    "timestamp": self.entry_timestamp.isoformat(),
                    "entry_price": str(self.entry_price),
                    "quantity": str(self.initial_quantity),
                }
            )

    def _validate_sl_tp(self) -> None:
        if self.stop_loss is not None:
            if self.direction is Direction.LONG and self.stop_loss >= self.current_entry_ref():
                raise PositionError("long stop_loss must be below entry price")
            if self.direction is Direction.SHORT and self.stop_loss <= self.current_entry_ref():
                raise PositionError("short stop_loss must be above entry price")
        if self.take_profit is not None:
            if self.direction is Direction.LONG and self.take_profit <= self.current_entry_ref():
                raise PositionError("long take_profit must be above entry price")
            if self.direction is Direction.SHORT and self.take_profit >= self.current_entry_ref():
                raise PositionError("short take_profit must be below entry price")

    def current_entry_ref(self) -> Decimal:
        return self.entry_price

    @property
    def is_open(self) -> bool:
        return self.status in (PositionStatus.OPEN, PositionStatus.PARTIALLY_CLOSED)

    @property
    def total_costs(self) -> Decimal:
        return self.entry_fees + self.exit_fees

    @property
    def unrealized_pnl(self) -> Decimal:
        """Gross (pre-exit-fee) mark-to-market P&L on remaining quantity."""
        sign = Decimal("1") if self.direction is Direction.LONG else Decimal("-1")
        return sign * (self.mark_price - self.entry_price) * self.remaining_quantity

    @property
    def max_favourable_excursion(self) -> Decimal:
        if self.max_favourable_price is None or (not self.is_open and self.exit_price is None):
            # still computable from tracked extreme
            pass
        if self.max_favourable_price is None:
            return Decimal("0")
        sign = Decimal("1") if self.direction is Direction.LONG else Decimal("-1")
        return max(
            Decimal("0"),
            sign * (self.max_favourable_price - self.entry_price) * self.initial_quantity,
        )

    @property
    def max_adverse_excursion(self) -> Decimal:
        if self.max_adverse_price is None:
            return Decimal("0")
        sign = Decimal("1") if self.direction is Direction.LONG else Decimal("-1")
        return max(
            Decimal("0"),
            -sign * (self.max_adverse_price - self.entry_price) * self.initial_quantity,
        )

    def update_mark(
        self, price: Decimal, bar_high: Decimal | None = None, bar_low: Decimal | None = None
    ) -> None:
        if not self.is_open:
            raise PositionError("cannot update mark of closed position")
        if price <= 0:
            raise PositionError("mark price must be positive")
        self.mark_price = price
        hi = bar_high if bar_high is not None else price
        lo = bar_low if bar_low is not None else price
        if self.direction is Direction.LONG:
            self.max_favourable_price = max(self.max_favourable_price or price, hi)
            self.max_adverse_price = min(self.max_adverse_price or price, lo)
        else:
            self.max_favourable_price = min(self.max_favourable_price or price, lo)
            self.max_adverse_price = max(self.max_adverse_price or price, hi)

    def set_sl(self, value: Decimal) -> None:
        if not self.is_open:
            raise PositionError("cannot set SL on closed position")
        old, self.stop_loss = self.stop_loss, value
        try:
            self._validate_sl_tp()
        except PositionError:
            self.stop_loss = old
            raise
        self.history.append({"event": "sl_set", "value": str(value)})

    def set_tp(self, value: Decimal) -> None:
        if not self.is_open:
            raise PositionError("cannot set TP on closed position")
        old, self.take_profit = self.take_profit, value
        try:
            self._validate_sl_tp()
        except PositionError:
            self.take_profit = old
            raise
        self.history.append({"event": "tp_set", "value": str(value)})

    def age_steps(self, current_step: int) -> int:
        return max(0, current_step - self.entry_step)

    def close(
        self,
        *,
        exit_price: Decimal,
        quantity: Decimal | None,
        exit_fee: Decimal,
        at: datetime,
        reason: ClosingReason,
        step: int,
    ) -> Decimal:
        """Close full or partial. Returns realised gross P&L for the closed part.
        Fees are returned separately via ``exit_fees`` accumulation (booked once)."""
        if not self.is_open:
            raise PositionError(f"position {self.position_id} already closed")
        qty = self.remaining_quantity if quantity is None else quantity
        if qty <= 0 or qty > self.remaining_quantity:
            raise PositionError("close quantity must be in (0, remaining]")
        if exit_price <= 0:
            raise PositionError("exit_price must be positive")
        sign = Decimal("1") if self.direction is Direction.LONG else Decimal("-1")
        gross = sign * (exit_price - self.entry_price) * qty
        self.realized_pnl += gross
        self.exit_fees += exit_fee
        self.remaining_quantity -= qty
        self.history.append(
            {
                "event": "partial_close" if self.remaining_quantity > 0 else "close",
                "timestamp": at.isoformat(),
                "step": step,
                "exit_price": str(exit_price),
                "quantity": str(qty),
                "gross_pnl": str(gross),
                "exit_fee": str(exit_fee),
                "reason": reason.value,
            }
        )
        if self.remaining_quantity == 0:
            self.status = PositionStatus.CLOSED
            self.exit_price = exit_price
            self.exit_timestamp = at
            self.closing_reason = reason
        else:
            self.status = PositionStatus.PARTIALLY_CLOSED
        return gross

    def snapshot(self, current_step: int) -> dict[str, Any]:
        return {
            "position_id": self.position_id,
            "instrument": self.instrument,
            "direction": self.direction.value,
            "entry_price": str(self.entry_price),
            "entry_timestamp": self.entry_timestamp.isoformat(),
            "initial_quantity": str(self.initial_quantity),
            "remaining_quantity": str(self.remaining_quantity),
            "current_mark_price": str(self.mark_price),
            "stop_loss": str(self.stop_loss) if self.stop_loss is not None else None,
            "take_profit": str(self.take_profit) if self.take_profit is not None else None,
            "unrealized_pnl": str(self.unrealized_pnl),
            "realized_pnl": str(self.realized_pnl),
            "entry_fees": str(self.entry_fees),
            "exit_fees": str(self.exit_fees),
            "total_costs": str(self.total_costs),
            "status": self.status.value,
            "exit_price": str(self.exit_price) if self.exit_price is not None else None,
            "exit_timestamp": self.exit_timestamp.isoformat() if self.exit_timestamp else None,
            "closing_reason": self.closing_reason.value if self.closing_reason else None,
            "age_steps": self.age_steps(current_step),
            "max_favourable_excursion": str(self.max_favourable_excursion),
            "max_adverse_excursion": str(self.max_adverse_excursion),
        }


class ExecutionStatus(StrEnum):
    FILLED = "filled"
    REJECTED = "rejected"
    PARTIALLY_FILLED = "partially_filled"


@dataclass(frozen=True)
class ExecutionRecord:
    """Immutable execution report (one per submitted action that reaches
    the execution engine, plus SL/TP/episode-end executions)."""

    execution_id: str
    action_id: str | None
    timestamp: datetime
    instrument: str
    action_type: str
    status: ExecutionStatus
    requested_quantity: Decimal | None = None
    executed_quantity: Decimal = Decimal("0")
    requested_price: Decimal | None = None
    execution_price: Decimal | None = None
    spread_cost: Decimal = Decimal("0")
    slippage_cost: Decimal = Decimal("0")
    commission: Decimal = Decimal("0")
    position_id: str | None = None
    rejection_reason: str | None = None
    ambiguous: bool = False
    step: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "execution_id": self.execution_id,
            "action_id": self.action_id,
            "timestamp": self.timestamp.isoformat(),
            "instrument": self.instrument,
            "action_type": self.action_type,
            "status": self.status.value,
            "requested_quantity": str(self.requested_quantity)
            if self.requested_quantity is not None
            else None,
            "executed_quantity": str(self.executed_quantity),
            "execution_price": str(self.execution_price)
            if self.execution_price is not None
            else None,
            "spread_cost": str(self.spread_cost),
            "slippage_cost": str(self.slippage_cost),
            "commission": str(self.commission),
            "position_id": self.position_id,
            "rejection_reason": self.rejection_reason,
            "ambiguous": self.ambiguous,
            "step": self.step,
        }


@dataclass(frozen=True)
class FinancialEvent:
    """Append-only ledger entry. ``amount`` is signed balance delta."""

    event_id: str
    timestamp: datetime
    kind: str  # entry_fee | exit_fee | realized_pnl
    amount: Decimal
    balance_after: Decimal
    reference_id: str | None = None
    step: int = 0


@dataclass
class ActionOutcome:
    """Validation/execution outcome returned to the env + recorder."""

    accepted: bool
    reason: str
    execution: ExecutionRecord | None = None
    position_id: str | None = None

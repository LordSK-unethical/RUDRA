"""Account & portfolio ledger (Decimal, append-only).

Accounting convention (single currency, fees booked exactly once):

- ``balance``  = initial_cash + sum(realized gross P&L) - sum(all booked fees)
  (entry fees at open, exit fees at close). It changes *only* on financial
  events recorded in the ledger.
- ``unrealized`` = Σ gross mark-to-market P&L of open positions
  (remaining quantity; exit fee not yet deducted — booked at close).
- ``equity`` = balance + unrealized.  (No double-counting: entry fees are
  already inside balance, so they are not subtracted again.)
- ``used_margin`` = gross_exposure / leverage.
- ``available_margin`` = equity - used_margin.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from rudra.core.types import new_id
from rudra.genesis.models import FinancialEvent, GenesisPosition


@dataclass
class AccountLedger:
    initial_cash: Decimal
    balance: Decimal = Decimal("0")
    leverage: Decimal = Decimal("1")
    _realized_gross: Decimal = Decimal("0")
    _fees_booked: Decimal = Decimal("0")
    ledger: list[FinancialEvent] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.balance == 0:
            self.balance = self.initial_cash

    # -- financial events (only paths that move balance) ---------------------
    def _book(
        self, kind: str, amount: Decimal, at: datetime, ref: str | None, step: int
    ) -> FinancialEvent:
        self.balance += amount
        ev = FinancialEvent(
            event_id=new_id("led"),
            timestamp=at,
            kind=kind,
            amount=amount,
            balance_after=self.balance,
            reference_id=ref,
            step=step,
        )
        self.ledger.append(ev)
        return ev

    def book_entry_fee(
        self, fee: Decimal, position: GenesisPosition, at: datetime, step: int
    ) -> None:
        if fee == 0:
            return
        self._fees_booked += fee
        self._book("entry_fee", -fee, at, position.position_id, step)

    def book_close(
        self,
        gross_pnl: Decimal,
        exit_fee: Decimal,
        position: GenesisPosition,
        at: datetime,
        step: int,
    ) -> None:
        self._realized_gross += gross_pnl
        self._book("realized_pnl", gross_pnl, at, position.position_id, step)
        if exit_fee != 0:
            self._fees_booked += exit_fee
            self._book("exit_fee", -exit_fee, at, position.position_id, step)

    # -- derived state ---------------------------------------------------------
    @property
    def realized_pnl(self) -> Decimal:
        """Net realised result already in balance from trading + fees on closes
        is split out in ``transaction_costs``; this is gross realised P&L."""
        return self._realized_gross

    @property
    def transaction_costs(self) -> Decimal:
        return self._fees_booked

    def unrealized_pnl(self, positions: list[GenesisPosition]) -> Decimal:
        return sum((p.unrealized_pnl for p in positions if p.is_open), Decimal("0"))

    def equity(self, positions: list[GenesisPosition]) -> Decimal:
        return self.balance + self.unrealized_pnl(positions)

    def gross_exposure(self, positions: list[GenesisPosition]) -> Decimal:
        return sum(
            (abs(p.mark_price * p.remaining_quantity) for p in positions if p.is_open),
            Decimal("0"),
        )

    def used_margin(self, positions: list[GenesisPosition]) -> Decimal:
        return self.gross_exposure(positions) / self.leverage

    def available_margin(self, positions: list[GenesisPosition]) -> Decimal:
        return self.equity(positions) - self.used_margin(positions)

    def snapshot(self, positions: list[GenesisPosition]) -> dict[str, Any]:
        eq = self.equity(positions)
        return {
            "initial_balance": str(self.initial_cash),
            "balance": str(self.balance),
            "equity": str(eq),
            "available_margin": str(self.available_margin(positions)),
            "used_margin": str(self.used_margin(positions)),
            "realized_pnl_gross": str(self._realized_gross),
            "realized_pnl_net_of_fees": str(self._realized_gross - self._fees_booked),
            "unrealized_pnl": str(self.unrealized_pnl(positions)),
            "transaction_costs": str(self._fees_booked),
            "gross_exposure": str(self.gross_exposure(positions)),
            "open_position_count": sum(1 for p in positions if p.is_open),
        }

    def invariants_hold(self, positions: list[GenesisPosition]) -> bool:
        """Recompute balance from ledger and compare (double-entry check)."""
        recomputed = self.initial_cash + sum((e.amount for e in self.ledger), Decimal("0"))
        if recomputed != self.balance:
            return False
        for p in positions:
            if p.remaining_quantity < 0 or p.remaining_quantity > p.initial_quantity:
                return False
            if p.is_open and p.remaining_quantity == 0:
                return False
        return True

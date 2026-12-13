"""Risk constraint engine — independent of agent intelligence.

The agent *requests*; this engine *decides* (with explicit reasons).
It never sizes trades on behalf of the agent and never alters a request
into a different trade.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from rudra.genesis.accounting import AccountLedger
from rudra.genesis.config import GenesisConfig
from rudra.genesis.models import GenesisAction, GenesisPosition


@dataclass(frozen=True)
class RiskVerdict:
    accepted: bool
    reason: str


class GenesisRiskEngine:
    def __init__(self, config: GenesisConfig, account: AccountLedger) -> None:
        self._config = config
        self._account = account

    def check_open(
        self,
        action: GenesisAction,
        *,
        positions: list[GenesisPosition],
        reference_price: Decimal,
    ) -> RiskVerdict:
        cfg = self._config
        assert action.quantity is not None
        qty = action.quantity
        if qty <= 0:
            return RiskVerdict(False, "quantity must be positive")
        if qty > cfg.max_order_quantity:
            return RiskVerdict(False, "quantity exceeds max_order_quantity")
        if qty > cfg.max_position_size:
            return RiskVerdict(False, "quantity exceeds max_position_size")
        open_pos = [p for p in positions if p.is_open]
        if len(open_pos) + 1 > cfg.max_open_positions:
            return RiskVerdict(False, "max_open_positions reached")
        # no simultaneous opposing positions (no hedging, no implicit close)
        from rudra.core.types import Direction

        wanted = Direction.LONG if action.type.value == "buy" else Direction.SHORT
        for p in open_pos:
            if p.instrument == action.instrument and p.direction is not wanted:
                return RiskVerdict(
                    False,
                    "opposing position already open in same instrument "
                    "(hedging prohibited; CLOSE it first)",
                )
        notional = abs(reference_price * qty)
        exposure = self._account.gross_exposure(positions)
        if exposure + notional > cfg.max_gross_exposure:
            return RiskVerdict(False, "gross exposure limit exceeded")
        required_margin = notional / cfg.leverage
        available = self._account.available_margin(positions)
        if available - required_margin < cfg.min_available_margin:
            return RiskVerdict(False, "insufficient available margin")
        return RiskVerdict(True, "accepted")

    def check_drawdown_stop(self, positions: list[GenesisPosition], peak_equity: Decimal) -> bool:
        """Emergency stop if equity drawdown from peak exceeds the limit."""
        limit = self._config.max_drawdown_fraction
        if limit is None or peak_equity <= 0:
            return False
        equity = self._account.equity(positions)
        if equity >= peak_equity:
            return False
        return (peak_equity - equity) / peak_equity >= limit

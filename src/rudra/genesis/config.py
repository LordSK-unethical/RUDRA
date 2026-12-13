"""Genesis configuration: execution costs, margin, risk limits, episode.

All monetary/quantity values are ``Decimal`` (exact ledger arithmetic).
Costs are explicit configuration — never silently zero when a caller claims
realism (see docs/genesis/EXECUTION_MODEL.md).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, model_validator


def D(value: object) -> Decimal:
    """Exact Decimal from int/float/str via str() (no binary-float noise)."""
    return Decimal(str(value))


class FeeKind(StrEnum):
    NONE = "none"
    FIXED_PER_ORDER = "fixed_per_order"
    PER_UNIT = "per_unit"
    PROPORTIONAL_BPS = "proportional_bps"


class AmbiguityPolicy(StrEnum):
    """OHLC bar touches both SL and TP: order unknowable → adverse first."""

    ADVERSE_FIRST = "adverse_first"


class EpisodeEndPolicy(StrEnum):
    CLOSE_AT_FINAL = "close_at_final"
    MARK_ONLY = "mark_only"


class GenesisConfig(BaseModel):
    instrument: str = "SYNTH"
    initial_cash: Decimal = Decimal("100000")
    window_size: int = 8
    max_position_slots: int = 8
    max_steps: int | None = None
    start: datetime | None = None
    end: datetime | None = None
    episode_end_policy: EpisodeEndPolicy = EpisodeEndPolicy.CLOSE_AT_FINAL

    # execution costs (explicit; defaults are a documented test fixture set)
    spread_bps: Decimal = Decimal("2")  # total bid/ask spread, basis points of price
    slippage_bps: Decimal = Decimal("1")  # adverse, basis points of price
    fee_kind: FeeKind = FeeKind.PROPORTIONAL_BPS
    fee_bps: Decimal = Decimal("5")  # of notional, if proportional
    fixed_fee: Decimal = Decimal("0")  # if fixed_per_order
    per_unit_fee: Decimal = Decimal("0")  # if per_unit
    ambiguity_policy: AmbiguityPolicy = AmbiguityPolicy.ADVERSE_FIRST

    # margin / leverage
    leverage: Decimal = Decimal("1")
    min_available_margin: Decimal = Decimal("0")

    # risk limits (safety boundaries, not strategy)
    max_position_size: Decimal = Decimal("1000000")
    max_order_quantity: Decimal = Decimal("1000000")
    max_open_positions: int = 16
    max_gross_exposure: Decimal = Decimal("100000000")
    max_drawdown_fraction: Decimal | None = None  # e.g. Decimal("0.20") → emergency stop
    allow_remove_sl_tp: bool = True

    @model_validator(mode="after")
    def _check(self) -> GenesisConfig:
        if self.window_size < 1:
            raise ValueError("window_size must be >= 1")
        if self.max_position_slots < 1:
            raise ValueError("max_position_slots must be >= 1")
        if self.initial_cash <= 0:
            raise ValueError("initial_cash must be positive")
        if self.leverage <= 0:
            raise ValueError("leverage must be positive")
        for name in ("spread_bps", "slippage_bps"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be >= 0")
        if self.max_drawdown_fraction is not None and not (
            Decimal("0") < self.max_drawdown_fraction <= Decimal("1")
        ):
            raise ValueError("max_drawdown_fraction must be in (0, 1]")
        return self

    def fee_for(self, quantity: Decimal, price: Decimal) -> Decimal:
        q = abs(quantity)
        if self.fee_kind is FeeKind.NONE:
            return Decimal("0")
        if self.fee_kind is FeeKind.FIXED_PER_ORDER:
            return self.fixed_fee
        if self.fee_kind is FeeKind.PER_UNIT:
            return self.per_unit_fee * q
        return abs(price * q) * self.fee_bps / Decimal("10000")

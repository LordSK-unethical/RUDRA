"""Instrument specifications / simulation assumptions for Genesis 3a.

Provider-verified facts (instrument ids, BID representation) are separated
from *simulation assumptions* (spread/slippage/fee/min-qty). Assumptions
are labelled as such everywhere they are used and must not be presented
as verified Dukascopy contract specifications. Quantity unit in Genesis
simulation = 1 unit of the instrument (1 oz XAUUSD / 1 BTCUSD) — a
documented simulation convention, not a lot-size claim.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class InstrumentSpec:
    symbol: str  # RUDRA symbol, e.g. XAUUSD
    provider_instrument: str  # dukascopy-python instrument id, e.g. XAU-USD
    price_representation: str = "bid_ohlc"  # dukascpy OfferSide.BID (verified by probe)
    volume_semantics: str = "provider_reported_volume_units_summed_for_m15"
    quantity_unit: str = "one_unit_of_instrument"
    min_quantity: Decimal = Decimal("0.001")
    quantity_step: Decimal = Decimal("0.001")
    # --- simulation assumptions (NOT verified broker specs) ---
    spread_bps_assumption: Decimal = Decimal("2")
    slippage_bps_assumption: Decimal = Decimal("1")
    fee_kind_assumption: str = "proportional_bps"
    fee_bps_assumption: Decimal = Decimal("5")
    assumptions_note: str = (
        "Spread/slippage/fees are explicit Genesis simulation assumptions "
        "for 3a sensitivity-labelled backtests, not measured Dukascopy execution costs."
    )


SPECS: dict[str, InstrumentSpec] = {
    "XAUUSD": InstrumentSpec(symbol="XAUUSD", provider_instrument="XAU-USD"),
    "BTCUSD": InstrumentSpec(symbol="BTCUSD", provider_instrument="BTC-USD"),
}


def get_spec(symbol: str) -> InstrumentSpec:
    try:
        return SPECS[symbol]
    except KeyError:
        raise ValueError(f"unknown instrument {symbol!r}; known: {sorted(SPECS)}") from None

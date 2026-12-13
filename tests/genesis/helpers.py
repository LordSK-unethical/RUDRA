"""Deterministic Genesis test datasets (synthetic, labelled)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from rudra.data.schemas.ohlcv import OHLCVRecord
from rudra.genesis.config import GenesisConfig
from rudra.genesis.market_data import MarketDataset

T0 = datetime(2024, 1, 1, tzinfo=UTC)


def make_records(bars: list[tuple[float, float, float, float]]) -> list[OHLCVRecord]:
    return [
        OHLCVRecord(
            symbol="SYNTH",
            timestamp=T0 + i * timedelta(hours=1),
            open=o,
            high=h,
            low=lo,
            close=c,
            volume=1000.0,
        )
        for i, (o, h, lo, c) in enumerate(bars)
    ]


def rising_dataset(n: int = 14) -> MarketDataset:
    bars = [(100.0 + i, 101.5 + i, 99.5 + i, 100.5 + i) for i in range(n)]
    return MarketDataset.from_records(make_records(bars), source="synthetic-test")


def flat_dataset(n: int = 14, price: float = 100.0) -> MarketDataset:
    bars = [(price, price + 1, price - 1, price) for _ in range(n)]
    return MarketDataset.from_records(make_records(bars), source="synthetic-test")


def config(**kw) -> GenesisConfig:
    base = dict(
        instrument="SYNTH",
        initial_cash=Decimal("100000"),
        spread_bps=Decimal("2"),
        slippage_bps=Decimal("1"),
        fee_bps=Decimal("5"),
        window_size=3,
    )
    base.update(kw)
    return GenesisConfig(**base)

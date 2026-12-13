"""Synthetic data generator for infrastructure tests ONLY.

Clearly labelled synthetic: deterministic given ``seed``. It encodes no
claim about real markets and must never be used as research evidence.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np

from rudra.data.schemas.ohlcv import OHLCVRecord

SYNTHETIC_LABEL = "SYNTHETIC-DATA-FOR-INFRASTRUCTURE-TESTS-ONLY"


def generate_synthetic_ohlcv(
    symbol: str = "SYNTH",
    bars: int = 240,
    seed: int = 42,
    start: datetime | None = None,
    interval: timedelta = timedelta(hours=1),
    start_price: float = 100.0,
) -> list[OHLCVRecord]:
    rng = np.random.default_rng(seed)
    t0 = start or datetime(2024, 1, 1, tzinfo=UTC)
    records: list[OHLCVRecord] = []
    price = start_price
    for i in range(bars):
        drift = float(rng.normal(0.0, 0.001))
        vol = float(rng.normal(0.0, 0.01))
        o = price
        c = price * float(np.exp(drift + vol))
        hi = max(o, c) * float(1 + abs(rng.normal(0, 0.002)))
        lo = min(o, c) * float(1 - abs(rng.normal(0, 0.002)))
        records.append(
            OHLCVRecord(
                symbol=symbol,  # type: ignore[arg-type]
                timestamp=t0 + i * interval,
                open=o,
                high=hi,
                low=lo,
                close=c,
                volume=float(rng.integers(100, 10_000)),
            )
        )
        price = c
    return records

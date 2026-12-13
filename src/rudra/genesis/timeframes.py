"""M1 -> M15 aggregation with explicit completeness and no lookahead.

A 15-minute bucket [T, T+15m) is *complete* only when all 15 expected
one-minute bars (T .. T+14m) are present. Complete candles are timestamped
at their **availability time** T+15m (bucket close) so an environment
clock presenting the bar at its timestamp can never leak intra-bucket
future data. Incomplete buckets are reported, never fabricated or filled.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from rudra.data.schemas.ohlcv import OHLCVRecord

BUCKET = timedelta(minutes=15)
ONE_MIN = timedelta(minutes=1)


@dataclass(frozen=True)
class AggregationResult:
    complete: tuple[OHLCVRecord, ...]
    incomplete_buckets: tuple[datetime, ...]  # bucket start times
    total_buckets: int


def _floor15(ts: datetime) -> datetime:
    ts = ts.astimezone(UTC)
    return ts.replace(minute=(ts.minute // 15) * 15, second=0, microsecond=0)


def aggregate_m15(records: list[OHLCVRecord] | tuple[OHLCVRecord, ...]) -> AggregationResult:
    buckets: dict[datetime, list[OHLCVRecord]] = {}
    for r in records:
        buckets.setdefault(_floor15(r.timestamp), []).append(r)
    complete: list[OHLCVRecord] = []
    incomplete: list[datetime] = []
    for start in sorted(buckets):
        bars = sorted(buckets[start], key=lambda r: r.timestamp)
        expected = [start + i * ONE_MIN for i in range(15)]
        stamps = [b.timestamp.astimezone(UTC) for b in bars]
        if stamps == expected:
            complete.append(
                OHLCVRecord(
                    symbol=bars[0].symbol,
                    timestamp=start + BUCKET,  # availability (close) time
                    open=bars[0].open,
                    high=max(b.high for b in bars),
                    low=min(b.low for b in bars),
                    close=bars[-1].close,
                    volume=sum(b.volume for b in bars),
                )
            )
        else:
            incomplete.append(start)
    return AggregationResult(tuple(complete), tuple(incomplete), len(buckets))

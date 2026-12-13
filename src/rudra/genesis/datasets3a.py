"""Genesis 3a dataset processing: validation reports, processed M1 copies,
M15 aggregation outputs, coverage analysis. Raw files are never modified;
processed outputs are separate validated copies with their own checksums.
"""

from __future__ import annotations

import itertools
import json
from datetime import timedelta
from pathlib import Path
from typing import Any

from rudra.data.schemas.ohlcv import OHLCVRecord
from rudra.data.storage.parquet_store import read_parquet, write_parquet
from rudra.data.validation.ohlcv import validate_records
from rudra.genesis.dukascopy_data import file_sha256, load_raw_records
from rudra.genesis.market_data import MarketDataset
from rudra.genesis.timeframes import aggregate_m15


def analyze_records(records: list[OHLCVRecord]) -> dict[str, Any]:
    """Coverage/gap analysis. Gaps are reported — never filled."""
    if not records:
        return {"record_count": 0}
    gaps: list[dict[str, Any]] = []
    total_gap_minutes = 0
    for a, b in itertools.pairwise(records):
        delta = b.timestamp - a.timestamp
        if delta > timedelta(minutes=1):
            missing = int(delta.total_seconds() // 60) - 1
            total_gap_minutes += missing
            gaps.append(
                {
                    "after": a.timestamp.isoformat(),
                    "before": b.timestamp.isoformat(),
                    "gap_minutes": int(delta.total_seconds() // 60),
                    "missing_minutes": missing,
                }
            )
    span_minutes = int((records[-1].timestamp - records[0].timestamp).total_seconds() // 60) + 1
    return {
        "record_count": len(records),
        "start_utc": records[0].timestamp.isoformat(),
        "end_utc": records[-1].timestamp.isoformat(),
        "span_minutes_inclusive": span_minutes,
        "missing_minutes_within_span": total_gap_minutes,
        "gap_count_over_1min": len(gaps),
        "largest_gaps": sorted(gaps, key=lambda g: -g["gap_minutes"])[:5],
        "gaps": gaps,
    }


def build_processed(
    symbol: str,
    month: str,
    *,
    raw_root: Path = Path("data/raw/dukascopy"),
    processed_root: Path = Path("data/processed"),
    manifests_root: Path = Path("data/manifests"),
) -> dict[str, Any]:
    records = load_raw_records(symbol, month, root=raw_root)
    report = validate_records(records, expected_interval=None)
    if report.duplicate_timestamps or report.issues:
        raise ValueError(
            f"{symbol} {month}: validation failed duplicates={len(report.duplicate_timestamps)} "
            f"issues={len(report.issues)} — refusing to publish processed copy"
        )
    m1_dir = processed_root / symbol / "M1" / month
    m15_dir = processed_root / symbol / "M15" / month
    m1_dir.mkdir(parents=True, exist_ok=True)
    m15_dir.mkdir(parents=True, exist_ok=True)
    m1_path = m1_dir / f"{symbol}_M1_{month}.parquet"
    agg = aggregate_m15(records)
    m15_path = m15_dir / f"{symbol}_M15_{month}.parquet"
    write_parquet(records, m1_path)
    write_parquet(list(agg.complete), m15_path)
    quality: dict[str, Any] = {
        "instrument": symbol,
        "month": month,
        "m1": {**analyze_records(records), "sha256": file_sha256(m1_path), "path": str(m1_path)},
        "m15": {
            "record_count": len(agg.complete),
            "incomplete_bucket_count": len(agg.incomplete_buckets),
            "total_buckets": agg.total_buckets,
            "incomplete_buckets_sample": [t.isoformat() for t in agg.incomplete_buckets[:10]],
            "timestamp_convention": "availability_close_utc (bucket_start+15m)",
            "sha256": file_sha256(m15_path),
            "path": str(m15_path),
        },
        "validation_status": "pass",
    }
    man_dir = manifests_root / symbol
    man_dir.mkdir(parents=True, exist_ok=True)
    (man_dir / f"{month}_processed.json").write_text(
        json.dumps(quality, indent=2, sort_keys=True), encoding="utf-8"
    )
    return quality


def load_processed(
    symbol: str, timeframe: str, month: str, root: Path = Path("data/processed")
) -> MarketDataset:
    path = root / symbol / timeframe / month / f"{symbol}_{timeframe}_{month}.parquet"
    records = read_parquet(path)
    return MarketDataset.from_records(
        records,
        source=f"processed:{path}",
        timeframe=timeframe,
        dataset_id=f"{symbol}-{timeframe}-{month}",
    )

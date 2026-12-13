from __future__ import annotations

import csv

import pytest
from tests.genesis.helpers import T0, flat_dataset, make_records

from rudra.core.exceptions import DataValidationError
from rudra.data.schemas.ohlcv import OHLCVRecord
from rudra.data.storage.parquet_store import write_parquet
from rudra.genesis.market_data import MarketClock, MarketDataset


def test_loaders_csv_parquet_pandas_polars(tmp_path):
    recs = make_records([(100.0, 101.0, 99.0, 100.5), (100.5, 102.0, 100.0, 101.0)])
    # CSV
    p = tmp_path / "d.csv"
    with p.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["symbol", "timestamp", "open", "high", "low", "close", "volume"])
        for r in recs:
            w.writerow(
                [r.symbol, r.timestamp.isoformat(), r.open, r.high, r.low, r.close, r.volume]
            )
    assert len(MarketDataset.from_csv(p)) == 2
    # Parquet
    pq = tmp_path / "d.parquet"
    write_parquet(recs, pq)
    ds = MarketDataset.from_parquet(pq)
    assert len(ds) == 2 and ds.metadata.checksum_sha256
    # Pandas + Polars
    import pandas as pd
    import polars as pl

    rows = [r.model_dump() for r in recs]
    assert len(MarketDataset.from_pandas(pd.DataFrame(rows))) == 2
    assert len(MarketDataset.from_polars(pl.DataFrame(rows))) == 2


def test_duplicate_and_unsorted_rejected():
    one = make_records([(100.0, 101.0, 99.0, 100.0)])
    with pytest.raises(DataValidationError):
        MarketDataset.from_records(one + one, source="t")  # same timestamp twice
    recs2 = make_records([(100.0, 101.0, 99.0, 100.0), (100.0, 101.0, 99.0, 100.0)])
    with pytest.raises(DataValidationError):
        MarketDataset.from_records(list(reversed(recs2)), source="t")


def test_invalid_ohlc_rejected_by_schema():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        OHLCVRecord(
            symbol="SYNTH", timestamp=T0, open=100.0, high=90.0, low=80.0, close=100.0, volume=1.0
        )


def test_clock_progression_and_no_lookahead():
    ds = flat_dataset(6)
    clock = MarketClock(ds)
    assert clock.current.timestamp == ds.at(0).timestamp
    win = ds.window_upto(clock.index, 3)
    assert win[-1].timestamp == clock.timestamp  # never future
    nxt = clock.advance()
    assert nxt is not None and clock.index == 1
    assert ds.window_upto(clock.index, 3)[-1].timestamp == clock.timestamp


def test_missing_timestamps_reported_not_filled():
    ds = flat_dataset(4)
    gapped = MarketDataset.from_records([ds.at(0), ds.at(2), ds.at(3)], source="t")
    missing = MarketClock(gapped).missing_timestamps()
    assert len(missing) == 1
    assert len(gapped) == 3  # nothing interpolated


def test_metadata_fields():
    ds = flat_dataset(3)
    m = ds.metadata
    assert m.instrument == "SYNTH" and m.record_count == 3 and m.checksum_sha256
    assert m.start < m.end  # type: ignore[operator]

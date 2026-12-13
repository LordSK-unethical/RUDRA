from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from rudra.data.schemas.ohlcv import OHLCVRecord
from rudra.data.storage.parquet_store import DuckDBStore, read_parquet, write_parquet
from rudra.data.validation.ohlcv import validate_raw_rows, validate_records

T0 = datetime(2024, 1, 1, tzinfo=UTC)


def _rec(i: int, **kw) -> OHLCVRecord:
    base = dict(
        symbol="SYNTH",
        timestamp=T0 + timedelta(hours=i),
        open=100.0,
        high=101.0,
        low=99.0,
        close=100.5,
        volume=10.0,
    )
    base.update(kw)
    return OHLCVRecord(**base)


def test_valid_records_pass():
    rep = validate_records([_rec(0), _rec(1)], expected_interval=timedelta(hours=1))
    assert rep.is_valid, rep.summary()


def test_duplicate_timestamps_detected():
    rep = validate_records([_rec(0), _rec(0)])
    assert rep.duplicate_timestamps


def test_missing_timestamps_detected():
    rep = validate_records([_rec(0), _rec(2)], expected_interval=timedelta(hours=1))
    assert rep.missing_timestamps == [T0 + timedelta(hours=1)]


@pytest.mark.parametrize(
    "kw",
    [
        dict(volume=-1.0),
        dict(open=-5.0),
        dict(high=90.0),  # high below open/close
        dict(low=200.0),  # low above open/close
        dict(timestamp=T0.replace(tzinfo=None)),
    ],
)
def test_invalid_record_rejected(kw):
    import pydantic

    with pytest.raises(pydantic.ValidationError):
        _rec(0, **kw)


def test_raw_rows_report_not_silent_drop():
    rows = [
        _rec(0).model_dump(),
        {
            "symbol": "SYNTH",
            "timestamp": T0,
            "open": -1,
            "high": 1,
            "low": 1,
            "close": 1,
            "volume": 1,
        },
    ]
    valid, rep = validate_raw_rows(rows)
    assert len(valid) == 1 and len(rep.issues) == 1


def test_parquet_roundtrip_and_duckdb(tmp_path, synthetic_records):
    path = tmp_path / "synth.parquet"
    write_parquet(synthetic_records, path)
    back = read_parquet(path)
    assert len(back) == len(synthetic_records)
    assert back[0].close == pytest.approx(synthetic_records[0].close)
    store = DuckDBStore(path)
    try:
        assert store.count() == len(synthetic_records)
        rows = store.fetch_all("SELECT symbol, COUNT(*) AS n FROM ohlcv GROUP BY symbol")
        assert rows[0]["n"] == len(synthetic_records)
    finally:
        store.close()

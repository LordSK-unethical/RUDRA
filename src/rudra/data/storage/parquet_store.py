"""Parquet read/write for OHLCV datasets (raw files are never modified
in place by this module — writes create new files)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from rudra.data.schemas.ohlcv import OHLCVRecord

_SCHEMA = pa.schema(
    [
        pa.field("symbol", pa.string()),
        pa.field("timestamp", pa.timestamp("us", tz="UTC")),
        pa.field("open", pa.float64()),
        pa.field("high", pa.float64()),
        pa.field("low", pa.float64()),
        pa.field("close", pa.float64()),
        pa.field("volume", pa.float64()),
    ]
)


def records_to_table(records: list[OHLCVRecord]) -> pa.Table:
    return pa.Table.from_pylist([r.model_dump() for r in records], schema=_SCHEMA)


def write_parquet(records: list[OHLCVRecord], path: str | Path) -> Path:
    """Write records to ``path`` (partitioned by symbol/year if nested dir
    convention is used by caller; flat file here). Returns the path."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(records_to_table(records), out)
    return out


def read_parquet(path: str | Path) -> list[OHLCVRecord]:
    table = pq.read_table(Path(path))
    return [OHLCVRecord(**row) for row in table.to_pylist()]


class DuckDBStore:
    """Read-only analytical queries over Parquet files via DuckDB."""

    def __init__(self, parquet_path: str | Path) -> None:
        import duckdb

        self._con = duckdb.connect(":memory:")
        escaped = str(parquet_path).replace("'", "''")
        self._con.execute(f"CREATE VIEW ohlcv AS SELECT * FROM read_parquet('{escaped}')")

    def count(self) -> int:
        row = self._con.execute("SELECT COUNT(*) FROM ohlcv").fetchone()
        return int(row[0]) if row else 0

    def fetch_all(self, sql: str) -> list[dict[str, Any]]:
        cols = [d[0] for d in self._con.execute(sql).description]
        return [dict(zip(cols, row, strict=True)) for row in self._con.fetchall()]

    def close(self) -> None:
        self._con.close()

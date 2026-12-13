"""Genesis market-data engine: loaders, validation, metadata, clock.

Raw inputs are never repaired: validation failures raise/report explicitly.
Internal timestamps are UTC; original timezone metadata is preserved as a
string on the dataset metadata when available.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from rudra.core.exceptions import DataValidationError
from rudra.data.schemas.ohlcv import OHLCVRecord


def _to_utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=UTC)
    return ts.astimezone(UTC)


@dataclass(frozen=True)
class DatasetMetadata:
    dataset_id: str
    instrument: str
    source: str
    timeframe: str = "unknown"
    start: datetime | None = None
    end: datetime | None = None
    record_count: int = 0
    checksum_sha256: str = ""
    schema_version: str = "ohlcv-v1"
    original_timezone: str | None = None


@dataclass
class MarketDataset:
    """Validated, chronologically ordered OHLCV series (immutable tuples)."""

    records: tuple[OHLCVRecord, ...]
    metadata: DatasetMetadata

    @classmethod
    def from_records(
        cls,
        records: list[OHLCVRecord],
        *,
        source: str,
        timeframe: str = "unknown",
        dataset_id: str = "dataset",
        checksum: str = "",
    ) -> MarketDataset:
        if not records:
            raise DataValidationError("dataset is empty")
        symbols = {str(r.symbol) for r in records}
        if len(symbols) != 1:
            raise DataValidationError(f"Genesis v1 is single-instrument; got {sorted(symbols)}")
        norm = [r.model_copy(update={"timestamp": _to_utc(r.timestamp)}) for r in records]
        stamps = [r.timestamp for r in norm]
        if stamps != sorted(stamps):
            raise DataValidationError("records are not in chronological order")
        if len(set(stamps)) != len(stamps):
            raise DataValidationError("duplicate timestamps in dataset")
        meta = DatasetMetadata(
            dataset_id=dataset_id,
            instrument=symbols.pop(),
            source=source,
            timeframe=timeframe,
            start=norm[0].timestamp,
            end=norm[-1].timestamp,
            record_count=len(norm),
            checksum_sha256=checksum or cls._checksum(norm),
            original_timezone=str(records[0].timestamp.tzinfo or "UTC"),
        )
        return cls(records=tuple(norm), metadata=meta)

    @staticmethod
    def _checksum(records: list[OHLCVRecord]) -> str:
        h = hashlib.sha256()
        for r in records:
            h.update(
                f"{r.symbol}|{r.timestamp.isoformat()}|{r.open}|{r.high}|{r.low}|{r.close}|{r.volume}\n".encode()
            )
        return h.hexdigest()

    # -- loaders ------------------------------------------------------------
    @classmethod
    def from_csv(cls, path: str | Path, source: str | None = None, **kw: Any) -> MarketDataset:
        import csv

        p = Path(path)
        rows: list[OHLCVRecord] = []
        errors: list[str] = []
        with p.open(newline="", encoding="utf-8") as fh:
            for i, row in enumerate(csv.DictReader(fh), start=1):
                try:
                    rows.append(
                        OHLCVRecord(
                            symbol=row["symbol"],  # type: ignore[arg-type]
                            timestamp=datetime.fromisoformat(str(row["timestamp"])),
                            open=float(row["open"]),
                            high=float(row["high"]),
                            low=float(row["low"]),
                            close=float(row["close"]),
                            volume=float(row["volume"]),
                        )
                    )
                except Exception as exc:
                    errors.append(f"row {i}: {exc}")
        if errors:
            raise DataValidationError("invalid CSV rows: " + "; ".join(errors[:5]))
        return cls.from_records(rows, source=source or str(p), checksum=_file_sha256(p), **kw)

    @classmethod
    def from_parquet(cls, path: str | Path, source: str | None = None, **kw: Any) -> MarketDataset:
        from rudra.data.storage.parquet_store import read_parquet

        p = Path(path)
        return cls.from_records(
            read_parquet(p), source=source or str(p), checksum=_file_sha256(p), **kw
        )

    @classmethod
    def from_pandas(cls, frame: Any, source: str = "pandas", **kw: Any) -> MarketDataset:
        rows = []
        for rec in frame.to_dict("records"):
            rows.append(
                OHLCVRecord(
                    symbol=rec["symbol"],
                    timestamp=_coerce_ts(rec["timestamp"]),
                    open=float(rec["open"]),
                    high=float(rec["high"]),
                    low=float(rec["low"]),
                    close=float(rec["close"]),
                    volume=float(rec["volume"]),
                )
            )
        return cls.from_records(rows, source=source, **kw)

    @classmethod
    def from_polars(cls, frame: Any, source: str = "polars", **kw: Any) -> MarketDataset:
        return cls.from_pandas(frame.to_pandas(), source=source, **kw)

    # -- sequential access ---------------------------------------------------
    def __len__(self) -> int:
        return len(self.records)

    @property
    def instrument(self) -> str:
        return self.metadata.instrument

    def at(self, index: int) -> OHLCVRecord:
        return self.records[index]

    def slice_range(self, start: datetime | None, end: datetime | None) -> MarketDataset:
        """Sub-dataset restricted to [start, end] (episode isolation)."""
        recs = [
            r
            for r in self.records
            if (start is None or r.timestamp >= _to_utc(start))
            and (end is None or r.timestamp <= _to_utc(end))
        ]
        if not recs:
            raise DataValidationError("episode range contains no records")
        return MarketDataset.from_records(
            recs,
            source=self.metadata.source,
            timeframe=self.metadata.timeframe,
            dataset_id=self.metadata.dataset_id + ":slice",
            checksum=self.metadata.checksum_sha256,
        )

    def window_upto(self, index: int, size: int) -> tuple[OHLCVRecord, ...]:
        """Last ``size`` records ending at ``index`` (never future bars)."""
        end = max(0, min(index, len(self.records) - 1))
        start = max(0, end - size + 1)
        win = self.records[start : end + 1]
        while len(win) < size:
            win = (win[0], *win)
        return win


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def _coerce_ts(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


@dataclass
class MarketClock:
    """Deterministic bar clock. ``index`` points at the latest bar made
    available to the agent; advancing exposes exactly one new bar."""

    dataset: MarketDataset
    _index: int = 0

    def reset(self) -> None:
        self._index = 0

    @property
    def index(self) -> int:
        return self._index

    @property
    def step_index(self) -> int:
        return self._index

    @property
    def current(self) -> OHLCVRecord:
        return self.dataset.at(self._index)

    @property
    def timestamp(self) -> datetime:
        return self.current.timestamp

    @property
    def is_last(self) -> bool:
        return self._index >= len(self.dataset) - 1

    @property
    def remaining(self) -> int:
        return len(self.dataset) - 1 - self._index

    @property
    def progress(self) -> float:
        n = len(self.dataset)
        return self._index / (n - 1) if n > 1 else 1.0

    def advance(self) -> OHLCVRecord | None:
        if self.is_last:
            return None
        self._index += 1
        return self.current

    def interval(self) -> timedelta | None:
        """Assumed bar cadence = minimum positive consecutive interval
        (robust when the first pair happens to straddle a gap)."""
        if len(self.dataset) < 2:
            return None
        diffs = [
            b.timestamp - a.timestamp
            for a, b in zip(self.dataset.records, self.dataset.records[1:], strict=False)
        ]
        return min(diffs) if diffs else None

    def missing_timestamps(self) -> list[datetime]:
        step = self.interval()
        if step is None:
            return []
        out: list[datetime] = []
        for a, b in zip(self.dataset.records, self.dataset.records[1:], strict=False):
            cur = a.timestamp + step
            while cur < b.timestamp:
                out.append(cur)
                cur += step
        return out

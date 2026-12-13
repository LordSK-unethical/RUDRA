"""Dukascopy acquisition layer for Genesis 3a.

Provider library: ``dukascopy-python`` (maintained PyPI successor; the
legacy ``dukascpy`` name returns 404 from PyPI — see
docs/genesis/DUKASCOPY_ACQUISITION.md). API verified by signature
inspection + live probe: ``fetch_candles(instrument, interval,
time_unit, offer_side, start, end)`` with ``[start, end)`` semantics.

Downloads chunk by calendar month, retry with bounded exponential
backoff, write once to immutable raw Parquet, and record manifests.
An existing complete manifest with matching checksum = safe resume /
duplicate protection. Partial results are never marked complete.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from rudra.core.exceptions import DataValidationError
from rudra.data.schemas.ohlcv import OHLCVRecord
from rudra.data.storage.parquet_store import read_parquet, write_parquet
from rudra.data.validation.ohlcv import validate_raw_rows, validate_records
from rudra.genesis.instrument_specs import get_spec

FetchFn = Callable[[str, datetime, datetime], list[dict[str, Any]]]


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def month_chunks(start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    """Split [start, end) into UTC calendar-month chunks."""
    chunks: list[tuple[datetime, datetime]] = []
    cur = start.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if cur < start:
        # start mid-month: first chunk begins at start
        nxt = _next_month(cur)
        chunks.append((start, min(nxt, end)))
        cur = nxt
    while cur < end:
        nxt = min(_next_month(cur), end)
        chunks.append((cur, nxt))
        cur = _next_month(cur)
    return [(a, b) for a, b in chunks if a < b]


def _next_month(dt: datetime) -> datetime:
    return (dt.replace(day=28) + timedelta(days=4)).replace(day=1)


def default_fetch(symbol: str, start: datetime, end: datetime) -> list[dict[str, Any]]:
    """Real dukascopy-python fetch (BID M1). Imported lazily."""
    import dukascopy_python as duka

    spec = get_spec(symbol)
    candles = duka.fetch_candles(
        instrument=spec.provider_instrument,
        interval=1,
        time_unit=duka.TimeUnit.MINUTE,
        offer_side=duka.OfferSide.BID,
        start=start,
        end=end,
    )
    return [
        {
            "symbol": symbol,
            "timestamp": c.timestamp,
            "open": float(c.open),
            "high": float(c.high),
            "low": float(c.low),
            "close": float(c.close),
            "volume": float(c.volume),
        }
        for c in candles
    ]


def provider_info() -> dict[str, Any]:
    """Inspect installed provider library + instrument availability."""
    from importlib.metadata import version

    import dukascopy_python as duka

    info: dict[str, Any] = {
        "library": "dukascopy-python",
        "library_version": version("dukascopy-python"),
        "requested_library_name": "dukascpy",
        "dual_note": "legacy 'dukascpy' name is not on PyPI (404); dukascopy-python is the maintained Dukascopy provider library",
        "fetch_candles_signature": str(__import__("inspect").signature(duka.fetch_candles)),
        "time_units": [t.value for t in duka.TimeUnit],
        "offer_sides": [o.value for o in duka.OfferSide],
        "instruments": {},
    }
    from dukascopy_python import instruments as ins

    for sym in ("XAUUSD", "BTCUSD"):
        spec = get_spec(sym)
        attr = "I_" + spec.provider_instrument.replace("-", "_")
        found = getattr(ins, attr, None)
        info["instruments"][sym] = {
            "provider_instrument": spec.provider_instrument,
            "constant": attr,
            "available_constant": found is not None,
            "constant_value": str(found) if found is not None else None,
        }
    return info


@dataclass
class DukascopyDownloader:
    raw_root: Path = Path("data/raw/dukascopy")
    manifests_root: Path = Path("data/manifests")
    fetch: FetchFn = default_fetch
    max_attempts: int = 4
    backoff_base_seconds: float = 1.0
    throttle_seconds: float = 0.25
    sleep_fn: Callable[[float], None] = time.sleep
    force: bool = False
    manifests: list[dict[str, Any]] = field(default_factory=list)

    def raw_path(self, symbol: str, chunk_start: datetime) -> Path:
        return (
            self.raw_root
            / symbol
            / "M1"
            / f"{chunk_start:%Y-%m}"
            / f"{symbol}_M1_{chunk_start:%Y%m%d}.parquet"
        )

    def manifest_path(self, symbol: str, chunk_start: datetime) -> Path:
        return self.manifests_root / symbol / f"{chunk_start:%Y-%m}.json"

    def download_range(self, symbol: str, start: datetime, end: datetime) -> list[dict[str, Any]]:
        results = []
        for chunk_start, chunk_end in month_chunks(start, end):
            results.append(self.download_chunk(symbol, chunk_start, chunk_end))
        return results

    def download_chunk(self, symbol: str, start: datetime, end: datetime) -> dict[str, Any]:
        spec = get_spec(symbol)
        raw_path = self.raw_path(symbol, start)
        man_path = self.manifest_path(symbol, start)
        if not self.force and man_path.exists() and raw_path.exists():
            existing = json.loads(man_path.read_text(encoding="utf-8"))
            if existing.get("status") == "complete" and existing.get("sha256") == file_sha256(
                raw_path
            ):
                self.manifests.append(existing)
                return {**existing, "resumed": True}
        rows: list[dict[str, Any]] | None = None
        last_err: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                rows = self.fetch(symbol, start, end)
                break
            except Exception as exc:  # provider/network errors: bounded retry
                last_err = exc
                if attempt < self.max_attempts:
                    self.sleep_fn(self.backoff_base_seconds * (2 ** (attempt - 1)))
        if rows is None:
            manifest = self._manifest(
                symbol=symbol,
                spec=spec,
                start=start,
                end=end,
                status="failed",
                records=[],
                error=f"{type(last_err).__name__}: {last_err}",
            )
            self._write_manifest(man_path, manifest)
            self.manifests.append(manifest)
            raise DataValidationError(
                f"download failed for {symbol} {start:%Y-%m} after {self.max_attempts} attempts: {last_err}"
            )
        if self.throttle_seconds:
            self.sleep_fn(self.throttle_seconds)
        records, report = validate_raw_rows(rows)
        # validate_raw_rows' records dicts may contain datetime objects fine;
        # chronological/duplicate checks on the *valid* records:
        unresolved = [r for r in records]
        if unresolved:
            vrep = validate_records(unresolved)
            duplicates = len(vrep.duplicate_timestamps)
            sorted_ok = not any("not sorted" in i.message for i in vrep.issues)
        else:
            duplicates, sorted_ok = 0, False
        complete = len(records) == len(rows) and duplicates == 0 and sorted_ok and bool(records)
        status = "complete" if complete else "incomplete_or_invalid"
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        checksum = ""
        if records:
            write_parquet(records, raw_path)
            checksum = file_sha256(raw_path)
        manifest = self._manifest(
            symbol=symbol,
            spec=spec,
            start=start,
            end=end,
            status=status,
            records=records,
            checksum=checksum,
            raw_path=str(raw_path),
            invalid_rows=len(report.issues),
            duplicates=duplicates,
            expected_rows=len(rows),
        )
        self._write_manifest(man_path, manifest)
        self.manifests.append(manifest)
        if not complete:
            raise DataValidationError(
                f"{symbol} {start:%Y-%m}: download not accepted as complete "
                f"(rows={len(rows)} valid={len(records)} invalid={len(report.issues)} duplicates={duplicates}) — see manifest {man_path}"
            )
        return manifest

    def _manifest(
        self,
        *,
        symbol: str,
        spec: Any,
        start: datetime,
        end: datetime,
        status: str,
        records: list[OHLCVRecord],
        checksum: str = "",
        raw_path: str = "",
        invalid_rows: int = 0,
        duplicates: int = 0,
        expected_rows: int = 0,
        error: str = "",
    ) -> dict[str, Any]:
        from importlib.metadata import version

        gaps = []
        if len(records) >= 2:
            max_gap = max(
                (b.timestamp - a.timestamp for a, b in itertools.pairwise(records)),
                default=None,
            )
            gaps.append(
                {
                    "max_gap_seconds": max_gap.total_seconds() if max_gap else None,
                    "gaps_over_1min": sum(
                        1
                        for a, b in itertools.pairwise(records)
                        if (b.timestamp - a.timestamp) > timedelta(minutes=1)
                    ),
                }
            )
        return {
            "provider": "Dukascopy",
            "library": "dukascopy-python",
            "library_version": version("dukascopy-python"),
            "instrument": symbol,
            "provider_instrument": spec.provider_instrument,
            "timeframe": "M1",
            "requested_start_utc": start.isoformat(),
            "requested_end_utc_exclusive": end.isoformat(),
            "timestamp_convention": "bar_start_utc_[start,end)_exclusive_end",
            "actual_start_utc": records[0].timestamp.isoformat() if records else None,
            "actual_end_utc": records[-1].timestamp.isoformat() if records else None,
            "downloaded_at_utc": datetime.now(UTC).isoformat(),
            "record_count": len(records),
            "provider_row_count": expected_rows,
            "file_path": raw_path,
            "file_format": "parquet",
            "file_size_bytes": Path(raw_path).stat().st_size
            if raw_path and Path(raw_path).exists()
            else 0,
            "sha256": checksum,
            "price_representation": spec.price_representation,
            "volume_semantics": spec.volume_semantics,
            "missing_interval_report": gaps,
            "duplicate_count": duplicates,
            "invalid_row_count": invalid_rows,
            "validation_status": status,
            "status": status,
            "provider_instrument_metadata": {
                "constant": "I_" + spec.provider_instrument.replace("-", "_"),
                "quantity_unit_assumption": spec.quantity_unit,
            },
            "acquisition_config": {
                "max_attempts": self.max_attempts,
                "backoff_base_seconds": self.backoff_base_seconds,
                "offer_side": "BID",
                "interval": 1,
                "time_unit": "minute",
            },
            "error": error,
        }

    @staticmethod
    def _write_manifest(path: Path, manifest: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")


def load_raw_records(
    symbol: str, month: str, root: Path = Path("data/raw/dukascopy")
) -> list[OHLCVRecord]:
    """Load a downloaded monthly raw file (single chunk file per month)."""
    d = root / symbol / "M1" / month
    files = sorted(d.glob("*.parquet"))
    if not files:
        raise DataValidationError(f"no raw data for {symbol} {month} under {d}")
    out: list[OHLCVRecord] = []
    for f in files:
        out.extend(read_parquet(f))
    return sorted(out, key=lambda r: r.timestamp)

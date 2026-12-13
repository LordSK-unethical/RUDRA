# Market Data Engine

**Loaders:** `MarketDataset.from_records / from_csv / from_parquet /
from_pandas / from_polars` → normalized to the existing `OHLCVRecord`
schema (see `docs/DATA_ARCHITECTURE.md`).

**Validation (never silent repair):** records must be non-empty,
single-instrument (Genesis v1), strictly chronological, duplicate-free;
the schema enforces tz-aware timestamps, finite/non-negative values,
positive prices, and high/low bracketing open/close. Violations raise
`DataValidationError` / pydantic errors listing the problem. Missing bars
are *reported* by `MarketClock.missing_timestamps()` (cadence = minimum
positive interval) but never interpolated; duplicates are never dropped.

**Time:** timestamps are converted to UTC internally; the original
timezone string is preserved in `DatasetMetadata.original_timezone`.

**Metadata:** dataset id, instrument, source, timeframe, start/end,
record count, SHA-256 checksum (file hash for CSV/Parquet; canonical
record hash otherwise), schema version `ohlcv-v1`.

**Access:** `at(i)`, `slice_range(start,end)` (episode isolation),
`window_upto(i,size)` returns only bars ≤ i (shape-padded by repeating
the earliest bar at episode start) — future bars are inaccessible.
Raw inputs are never modified; slices are new validated datasets.

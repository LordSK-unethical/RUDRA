# Data Architecture

- **Raw layer** (`data/raw/`): immutable originals. Code in this repo
  never rewrites them in place.
- **Validated layer**: `validate_raw_rows` / `validate_records`
  (`src/rudra/data/validation/`) produce an explicit `ValidationReport`:
  duplicate timestamps, missing expected-interval bars, unsorted input,
  invariant violations (finite values, positive prices, high/low bracketing
  open/close, timezone-aware timestamps, non-negative volume). Invalid rows
  are reported — never silently filled or dropped.
- **Storage**: Parquet via PyArrow (`data/storage/parquet_store.py`) for
  bulk history, with a partitioned-by-symbol convention available at the
  caller level; DuckDB read-only views for analytical queries.
  `polars`/`pandas` are available for processing validated copies.
- **PostgreSQL is not a time-series store here**: it holds structured
  operational/experiment records; `dataset_metadata` tracks each Parquet
  dataset (source, licence note, path, record count, version).
- **Provenance**: every concrete `DataSource` must document its source and
  licensing (`license_note`). No dataset is downloaded implicitly.
- **Synthetic data**: `generate_synthetic_ohlcv` (seeded, labelled
  `SYNTHETIC-DATA-FOR-INFRASTRUCTURE-TESTS-ONLY`) exists solely to test
  plumbing. It makes no claim about real markets.

# data/

- `raw/` — immutable original observations. Never modified in place.
- `processed/` — validated copies / derived, clearly-versioned datasets.
- `experiments/` — per-experiment artifacts (local).

Bulk history is stored as Parquet (see `src/rudra/data/storage/`), not in
PostgreSQL. Generated sample data is **synthetic** and labelled as such
(`scripts/generate_sample_data.py`); `.gitignore` excludes data files, so
nothing here is committed by default.

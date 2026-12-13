# ADR-0005: Parquet for bulk history; PostgreSQL for structured records

- **Status:** accepted (foundation)
- **Context:** OHLCV history is bulk/analytical; experiment lineage is
  relational. Rule: don't store large OHLCV datasets in PostgreSQL by default.
- **Decision:** Parquet (PyArrow) + DuckDB views for market data;
  SQLAlchemy/PostgreSQL (SQLite locally) for agents/generations/experiments/
  positions/orders/events/experiences/results/dataset-metadata; Alembic 0001.
- **Consequences:** analytical queries stay fast; lineage is queryable;
  `dataset_metadata` links the two worlds by path+version.

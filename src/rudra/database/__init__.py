"""Database infrastructure: SQLAlchemy models, sessions, repositories.

PostgreSQL (Docker) holds structured operational/experiment records.
Bulk OHLCV history lives in Parquet — never in PostgreSQL by default.
"""

"""Genesis persistent records (episodes, actions, executions, snapshots).

Market observations are NOT stored here — Parquet remains the bulk store.
These tables hold operational event records only (SQLite locally,
PostgreSQL-compatible via the same models/Alembic 0002).
"""

from __future__ import annotations

from sqlalchemy import Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from rudra.database.models.base import TimestampedModel


class GenesisEpisodeModel(TimestampedModel):
    __tablename__ = "genesis_episodes"

    episode_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    agent_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    dataset_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    instrument: Mapped[str] = mapped_column(String(64), nullable=False)
    seed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    config_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    summary_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)


class GenesisActionModel(TimestampedModel):
    __tablename__ = "genesis_actions"

    episode_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    action_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    action_type: Mapped[str] = mapped_column(String(32), nullable=False)
    accepted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)


class GenesisExecutionModel(TimestampedModel):
    __tablename__ = "genesis_executions"

    episode_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    execution_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    action_id: Mapped[str | None] = mapped_column(String(64), index=True)
    position_id: Mapped[str | None] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    execution_price: Mapped[float | None] = mapped_column(Float)
    commission: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)


class GenesisAccountSnapshotModel(TimestampedModel):
    __tablename__ = "genesis_account_snapshots"

    episode_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    step: Mapped[int] = mapped_column(Integer, nullable=False)
    balance: Mapped[float] = mapped_column(Float, nullable=False)
    equity: Mapped[float] = mapped_column(Float, nullable=False)
    snapshot_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)

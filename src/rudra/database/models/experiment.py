from __future__ import annotations

from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from rudra.database.models.base import TimestampedModel


class ExperimentModel(TimestampedModel):
    __tablename__ = "experiments"

    experiment_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(256), index=True, nullable=False)
    agent_id: Mapped[str | None] = mapped_column(String(64), index=True)
    generation_id: Mapped[str | None] = mapped_column(String(64), index=True)
    seed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    config_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    dataset_ref: Mapped[str | None] = mapped_column(String(512))
    environment_version: Mapped[str] = mapped_column(String(64), default="rudra-simulation-v0")
    status: Mapped[str] = mapped_column(String(32), default="created", nullable=False)

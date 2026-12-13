from __future__ import annotations

import datetime as _dt

from sqlalchemy import Boolean, DateTime, Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from rudra.database.models.base import Base


class ExperienceRecordModel(Base):
    __tablename__ = "experience_records"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    agent_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    timestamp: Mapped[_dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    observation_ref: Mapped[str | None] = mapped_column(String(256))
    action_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    reward: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    next_observation_ref: Mapped[str | None] = mapped_column(String(256))
    done: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)

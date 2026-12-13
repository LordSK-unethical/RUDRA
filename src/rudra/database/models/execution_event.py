from __future__ import annotations

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from rudra.database.models.base import TimestampedModel


class ExecutionEventModel(TimestampedModel):
    __tablename__ = "execution_events"

    event_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    order_id: Mapped[str | None] = mapped_column(String(64), index=True)
    position_id: Mapped[str | None] = mapped_column(String(64), index=True)
    payload_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)

from __future__ import annotations

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from rudra.database.models.base import TimestampedModel


class GenerationModel(TimestampedModel):
    __tablename__ = "generations"

    generation_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    parent_generation_id: Mapped[str | None] = mapped_column(String(64), index=True)
    index: Mapped[int] = mapped_column(Integer, nullable=False)

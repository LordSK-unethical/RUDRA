from __future__ import annotations

from sqlalchemy import Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from rudra.database.models.base import TimestampedModel


class EvaluationResultModel(TimestampedModel):
    __tablename__ = "evaluation_results"

    experiment_id: Mapped[str | None] = mapped_column(String(64), index=True)
    agent_id: Mapped[str | None] = mapped_column(String(64), index=True)
    metric_name: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    metric_value: Mapped[float] = mapped_column(Float, nullable=False)
    details_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)

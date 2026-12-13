from __future__ import annotations

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from rudra.database.models.base import TimestampedModel


class AgentModel(TimestampedModel):
    __tablename__ = "agents"

    agent_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    generation_id: Mapped[str | None] = mapped_column(
        ForeignKey("generations.generation_id"), index=True
    )
    parent_agent_id: Mapped[str | None] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), default="created", nullable=False)

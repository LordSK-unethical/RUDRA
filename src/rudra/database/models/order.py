from __future__ import annotations

from sqlalchemy import Float, String
from sqlalchemy.orm import Mapped, mapped_column

from rudra.database.models.base import TimestampedModel


class OrderModel(TimestampedModel):
    __tablename__ = "orders"

    order_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    position_id: Mapped[str | None] = mapped_column(String(64), index=True)
    symbol: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    side: Mapped[str] = mapped_column(String(16), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    filled_price: Mapped[float | None] = mapped_column(Float)

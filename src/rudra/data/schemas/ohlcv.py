"""OHLCV record + validation report.

Raw records are immutable value objects. Validation never mutates, fills,
or silently discards records — it reports problems explicitly.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from rudra.core.types import Symbol


class OHLCVRecord(BaseModel):
    """One raw OHLCV observation. ``timestamp`` must be timezone-aware."""

    symbol: Symbol
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = Field(ge=0)

    @model_validator(mode="after")
    def _check(self) -> OHLCVRecord:
        if self.timestamp.tzinfo is None:
            raise ValueError("timestamp must be timezone-aware")
        for name in ("open", "high", "low", "close", "volume"):
            v = getattr(self, name)
            if not math.isfinite(v):
                raise ValueError(f"{name} must be finite, got {v!r}")
        if min(self.open, self.high, self.low, self.close) <= 0:
            raise ValueError("prices must be positive")
        if self.high < max(self.open, self.close) or self.low > min(self.open, self.close):
            raise ValueError("inconsistent OHLC: high/low must bracket open/close")
        if self.high < self.low:
            raise ValueError("high must be >= low")
        return self


@dataclass(frozen=True)
class ValidationIssue:
    index: int | None
    timestamp: datetime | None
    message: str


@dataclass
class ValidationReport:
    """Explicit report over a dataset; issues are never auto-fixed."""

    total_records: int = 0
    issues: list[ValidationIssue] = field(default_factory=list)
    duplicate_timestamps: list[datetime] = field(default_factory=list)
    missing_timestamps: list[datetime] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not self.issues and not self.duplicate_timestamps and not self.missing_timestamps

    def summary(self) -> str:
        return (
            f"records={self.total_records} issues={len(self.issues)} "
            f"duplicates={len(self.duplicate_timestamps)} missing={len(self.missing_timestamps)} "
            f"valid={self.is_valid}"
        )

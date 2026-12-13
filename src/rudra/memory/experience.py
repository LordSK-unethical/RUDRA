"""Experience records: what happened, as experienced. Semantics are
assigned by agents/research, not prescribed here."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from rudra.core.types import utcnow


@dataclass(frozen=True)
class ExperienceRecord:
    agent_id: str
    timestamp: datetime = field(default_factory=utcnow)
    observation_ref: str | None = None
    action: dict[str, Any] = field(default_factory=dict)
    reward: float = 0.0
    next_observation_ref: str | None = None
    done: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


class ExperienceBuffer:
    """Bounded in-memory FIFO buffer (persistence is repository-backed)."""

    def __init__(self, capacity: int = 100_000) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self._capacity = capacity
        self._items: list[ExperienceRecord] = []

    def append(self, record: ExperienceRecord) -> None:
        self._items.append(record)
        overflow = len(self._items) - self._capacity
        if overflow > 0:
            del self._items[:overflow]

    def extend(self, records: list[ExperienceRecord]) -> None:
        for r in records:
            self.append(r)

    def __len__(self) -> int:
        return len(self._items)

    def all(self) -> list[ExperienceRecord]:
        return list(self._items)

    def clear(self) -> None:
        self._items.clear()

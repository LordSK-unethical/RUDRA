"""Strongly-typed identifiers shared across subsystems.

Identifiers carry no trading semantics. They exist so every experiment,
agent, generation and position can be traced reproducibly.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import NewType

AgentId = NewType("AgentId", str)
GenerationId = NewType("GenerationId", str)
ExperimentId = NewType("ExperimentId", str)
PositionId = NewType("PositionId", str)
OrderId = NewType("OrderId", str)
Symbol = NewType("Symbol", str)


def new_id(prefix: str) -> str:
    """Generate a prefixed UUID identifier."""
    return f"{prefix}_{uuid.uuid4()}"


def utcnow() -> datetime:
    """Timezone-aware current UTC time."""
    return datetime.now(UTC)


class Direction(StrEnum):
    """Position direction mechanic (not a strategy signal)."""

    LONG = "long"
    SHORT = "short"


class PositionStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class OrderStatus(StrEnum):
    PENDING = "pending"
    FILLED = "filled"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class AgentIdentifier:
    """Identity of an agent instance within a lineage."""

    agent_id: AgentId
    generation_id: GenerationId | None = None
    parent_agent_id: AgentId | None = None
    created_at: datetime = field(default_factory=utcnow)


@dataclass(frozen=True)
class GenerationIdentifier:
    """Identity of one population generation."""

    generation_id: GenerationId
    index: int
    parent_generation_id: GenerationId | None = None
    created_at: datetime = field(default_factory=utcnow)

    def __post_init__(self) -> None:
        if self.index < 0:
            raise ValueError("generation index must be >= 0")


@dataclass(frozen=True)
class ExperimentIdentifier:
    """Identity of one reproducible experiment run."""

    experiment_id: ExperimentId
    name: str
    seed: int = 0
    created_at: datetime = field(default_factory=utcnow)

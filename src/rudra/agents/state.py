"""Agent state envelope: JSON-safe dicts for (de)serialisation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentState:
    """Opaque-to-the-framework agent state plus provenance metadata."""

    agent_id: str
    generation_id: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    version: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "generation_id": self.generation_id,
            "payload": self.payload,
            "version": self.version,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AgentState:
        return cls(
            agent_id=str(data["agent_id"]),
            generation_id=data.get("generation_id"),
            payload=dict(data.get("payload", {})),
            version=int(data.get("version", 1)),
        )

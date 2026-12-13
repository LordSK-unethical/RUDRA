"""Persistence protocol for experience records (DB impl in repositories)."""

from __future__ import annotations

from typing import Protocol

from rudra.memory.experience import ExperienceRecord


class ExperienceRepositoryProtocol(Protocol):
    def save(self, record: ExperienceRecord) -> None: ...
    def load_for_agent(self, agent_id: str, limit: int = 1000) -> list[ExperienceRecord]: ...

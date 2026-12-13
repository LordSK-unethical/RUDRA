"""Agent contract (no learning method is dictated)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from rudra.agents.state import AgentState
from rudra.environment.actions import TradingAction
from rudra.environment.observations import MarketObservation


class Agent(ABC):
    """Abstract trading-intelligence agent.

    Implementations decide *how* to learn internally; the framework only
    requires: identity, reset, act-on-observation, and JSON-safe state
    round-trip. Agents never access the database, broker, or account
    mutators directly.
    """

    def __init__(self, agent_id: str, generation_id: str | None = None) -> None:
        self.agent_id = agent_id
        self.generation_id = generation_id

    @abstractmethod
    def reset(self, seed: int | None = None) -> None:
        """Reset episode-local state. ``seed`` makes behaviour reproducible."""
        raise NotImplementedError

    @abstractmethod
    def act(self, observation: MarketObservation) -> TradingAction:
        """Choose one action (a validated-by-execution request)."""
        raise NotImplementedError

    @abstractmethod
    def serialize_state(self) -> AgentState:
        raise NotImplementedError

    @abstractmethod
    def restore_state(self, state: AgentState) -> None:
        raise NotImplementedError

    def state_dict(self) -> dict[str, Any]:
        return self.serialize_state().to_dict()

    def load_state_dict(self, data: dict[str, Any]) -> None:
        self.restore_state(AgentState.from_dict(data))

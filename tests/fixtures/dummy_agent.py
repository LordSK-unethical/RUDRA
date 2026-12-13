"""INFRASTRUCTURE TEST FIXTURE — DummyAgent.

Always returns NO_OP. It exists only to verify the agent interface
(initialisation, observation handling, state round-trip). It implements
no trading behaviour whatsoever and must never be treated as a policy.
"""

from __future__ import annotations

from rudra.agents.interfaces import Agent
from rudra.agents.state import AgentState
from rudra.environment.actions import TradingAction
from rudra.environment.observations import MarketObservation


class DummyAgent(Agent):
    def __init__(self, agent_id: str = "dummy_1", generation_id: str | None = None) -> None:
        super().__init__(agent_id, generation_id)
        self.observations_seen = 0
        self._seed: int | None = None

    def reset(self, seed: int | None = None) -> None:
        self._seed = seed
        self.observations_seen = 0

    def act(self, observation: MarketObservation) -> TradingAction:
        self.observations_seen += 1
        return TradingAction.no_op()

    def serialize_state(self) -> AgentState:
        return AgentState(
            agent_id=self.agent_id,
            generation_id=self.generation_id,
            payload={"observations_seen": self.observations_seen, "seed": self._seed},
        )

    def restore_state(self, state: AgentState) -> None:
        self.observations_seen = int(state.payload.get("observations_seen", 0))
        self._seed = state.payload.get("seed")

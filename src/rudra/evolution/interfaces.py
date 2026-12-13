"""Extension points for future evolutionary research.

Selection, mutation/crossover, inheritance and fitness definition are
explicitly unresolved research decisions (docs/EVOLUTION_RESEARCH.md).
DEAP is installed experimentally but not committed to.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Protocol

from rudra.agents.interfaces import Agent
from rudra.core.types import GenerationId


@dataclass
class PopulationMember:
    agent: Agent
    fitness: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class GenerationRecord:
    generation_id: GenerationId
    index: int
    member_count: int
    best_fitness: float | None = None
    metrics: dict[str, float] = field(default_factory=dict)


class Evaluator(Protocol):
    """Scores a population member in an environment (fitness = research choice)."""

    def evaluate(self, member: PopulationMember) -> float: ...


class EvolutionEngine(ABC):
    """One-generation-at-a-time contract; concrete algorithms plug in later."""

    @abstractmethod
    def initialise_population(self, size: int, seed: int = 0) -> list[PopulationMember]:
        raise NotImplementedError

    @abstractmethod
    def evaluate_population(self, population: list[PopulationMember]) -> list[PopulationMember]:
        raise NotImplementedError

    @abstractmethod
    def evolve_one_generation(
        self, population: list[PopulationMember]
    ) -> tuple[list[PopulationMember], GenerationRecord]:
        """Apply selection/variation (algorithm-specific, not chosen yet)."""
        raise NotImplementedError

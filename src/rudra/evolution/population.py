"""Population container helpers (algorithm-neutral bookkeeping)."""

from __future__ import annotations

from rudra.evolution.interfaces import PopulationMember


def best_member(population: list[PopulationMember]) -> PopulationMember:
    scored = [m for m in population if m.fitness is not None]
    if not scored:
        raise ValueError("no scored members in population")
    return max(scored, key=lambda m: float(m.fitness or 0.0))


def mean_fitness(population: list[PopulationMember]) -> float:
    vals = [float(m.fitness) for m in population if m.fitness is not None]
    return sum(vals) / len(vals) if vals else 0.0

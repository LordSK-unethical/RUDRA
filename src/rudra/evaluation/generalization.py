"""Generalisation evaluation interface.

Intentionally abstract: *which* held-out split/protocol defines
generalisation is a research decision. Callers supply train/test episode
runners; this module only ensures both are measured with the same fn.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from rudra.agents.interfaces import Agent


@dataclass(frozen=True)
class GeneralizationResult:
    train_score: float
    test_score: float
    gap: float  # train - test (overfitting signal, caller-interpreted)


def evaluate_generalization(
    agent_factory: Callable[[], Agent],
    run_episode_fn: Callable[[Agent, str], float],
) -> GeneralizationResult:
    """``run_episode_fn(agent, split)`` with split in {'train','test'}."""
    train = float(run_episode_fn(agent_factory(), "train"))
    test = float(run_episode_fn(agent_factory(), "test"))
    return GeneralizationResult(train_score=train, test_score=test, gap=train - test)

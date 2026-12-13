"""Population evaluation plumbing: run an agent through an env episode
and summarise with generic metrics. Fitness definition stays caller-owned."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from rudra.agents.interfaces import Agent
from rudra.environment.base import RudraEnv
from rudra.evolution.interfaces import PopulationMember


def run_episode(agent: Agent, env: RudraEnv, seed: int = 0) -> dict[str, Any]:
    """Drive one episode using structured actions from the agent."""
    agent.reset(seed=seed)
    total_reward = 0.0
    steps = 0
    # rebuilt observation each step via env internals is avoided: use
    # feature-vector step API is not enough for structured agents, so we
    # reconstruct a MarketObservation from env's current bar each step.
    _, _ = env.reset(seed=seed)
    terminated = truncated = False
    while not (terminated or truncated):
        market_obs = env._observation()
        action = agent.act(market_obs)
        _obs_vec, reward, terminated, truncated, info = env.step_structured(action)
        total_reward += float(reward)
        steps += 1
        if steps > 10_000_000:  # safety guard, never expected
            break
    return {"total_reward": total_reward, "steps": steps, "info": info}


def make_evaluator(
    env_factory: Callable[[], RudraEnv], fitness_fn: Callable[[dict[str, Any]], float]
) -> Callable[[PopulationMember], float]:
    """Build an evaluator: fresh env per member (reproducibility)."""

    def _eval(member: PopulationMember) -> float:
        result = run_episode(member.agent, env_factory())
        member.fitness = float(fitness_fn(result))
        return member.fitness

    return _eval

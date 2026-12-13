"""Deterministic replay: re-run recorded actions on an identical
dataset+config and compare outcomes (ids may differ; economics must not).
"""

from __future__ import annotations

from typing import Any

from rudra.genesis.config import GenesisConfig
from rudra.genesis.env import GenesisEnv
from rudra.genesis.market_data import MarketDataset
from rudra.genesis.recording import EpisodeRecorder, action_from_dict


def replay_actions(
    dataset: MarketDataset,
    config: GenesisConfig,
    actions: list[dict[str, Any]],
    *,
    seed: int = 0,
    agent_id: str = "replay",
) -> GenesisEnv:
    env = GenesisEnv(dataset, config, agent_id=agent_id)
    env.reset(seed=seed)
    for payload in actions:
        if env._terminated or env._truncated:
            break
        env.step_structured(action_from_dict(payload))
    return env


def replay_recorder(
    dataset: MarketDataset, config: GenesisConfig, recorder: EpisodeRecorder
) -> GenesisEnv:
    return replay_actions(
        dataset,
        config,
        recorder.requested_actions(),
        seed=recorder.seed,
        agent_id=recorder.agent_id,
    )


def summaries_equivalent(a: dict[str, Any], b: dict[str, Any], tol: float = 1e-9) -> bool:
    """Compare episode summaries ignoring generated identifiers."""
    if a["steps"] != b["steps"]:
        return False
    ma, mb = a["metrics"], b["metrics"]
    for key in ("net_pnl", "gross_profit", "gross_loss", "max_drawdown", "trade_count"):
        if abs(float(ma[key]) - float(mb[key])) > tol:
            return False
    return bool(
        a["account"]["balance"] == b["account"]["balance"]
        and a["account"]["equity"] == b["account"]["equity"]
    )

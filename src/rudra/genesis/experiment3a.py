"""Genesis 3a experiment orchestration: manifests, freeze, isolated runs.

Genuine training status: **NOT IMPLEMENTED — ARCHITECTURAL DECISION
REQUIRED**. No learner exists in this repository (evolution module is
interfaces only; the only concrete agents are validation fixtures), so
October runs here are explicitly environment-validation experiments and
November is a frozen-configuration out-of-sample environment test.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from rudra.genesis.agents3a import ScriptedValidationAgent, SeededRandomAgent
from rudra.genesis.datasets3a import load_processed
from rudra.genesis.instrument_specs import SPECS
from rudra.genesis.market_data import MarketDataset
from rudra.genesis.multi_env import MultiGenesisConfig, MultiGenesisEnv, build_multi_config
from rudra.genesis.persistence import persist_episode
from rudra.genesis.recording import EpisodeRecorder, action_from_dict

TRAINING_STATUS = "GENUINE TRAINING: NOT IMPLEMENTED — ARCHITECTURAL DECISION REQUIRED"


def default_multi_config(*, max_steps: int | None = None) -> MultiGenesisConfig:
    return build_multi_config(
        {s: SPECS[s] for s in ("XAUUSD", "BTCUSD")},
        initial_cash=Decimal("10000"),
        leverage=Decimal("1"),
        window_size=16,
        max_position_slots=32,
        max_steps=max_steps,
    )


def load_month_datasets(month: str, timeframe: str = "M15") -> dict[str, MarketDataset]:
    return {s: load_processed(s, timeframe, month) for s in ("XAUUSD", "BTCUSD")}


def _git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10, check=False
        )
        return out.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def _lockfile_sha() -> str:
    p = Path("uv.lock")
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "missing"


def canonical_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def build_manifest(
    *,
    period: str,
    month: str,
    timeframe: str,
    agent_kind: str,
    agent_version: str,
    seed: int,
    datasets: dict[str, MarketDataset],
    config: MultiGenesisConfig,
    dataset_checksums: dict[str, str],
) -> dict[str, Any]:
    return {
        "experiment_id": f"rudra-3a-{period}-{agent_kind}-{seed}",
        "period": period,
        "month": month,
        "timeframe": timeframe,
        "git_commit": _git_commit(),
        "python_version": platform.python_version(),
        "lockfile_sha256": _lockfile_sha(),
        "dataset_checksums": dataset_checksums,
        "datasets": {
            s: {
                "records": len(ds.records),
                "checksum": ds.metadata.checksum_sha256,
                "start": ds.records[0].timestamp.isoformat(),
                "end": ds.records[-1].timestamp.isoformat(),
            }
            for s, ds in datasets.items()
        },
        "instrument_specs": {
            s: {
                "spread_bps_assumption": str(SPECS[s].spread_bps_assumption),
                "slippage_bps_assumption": str(SPECS[s].slippage_bps_assumption),
                "fee_bps_assumption": str(SPECS[s].fee_bps_assumption),
                "quantity_unit": SPECS[s].quantity_unit,
                "price_representation": SPECS[s].price_representation,
            }
            for s in SPECS
        },
        "config": {
            "initial_cash": str(config.initial_cash),
            "leverage": str(config.leverage),
            "window_size": config.window_size,
            "max_steps": config.max_steps,
            "episode_end_policy": config.episode_end_policy.value,
        },
        "seed": seed,
        "agent_kind": agent_kind,
        "agent_version": agent_version,
        "reward_adapter": "zero-default",
        "training_checkpoint": None,
        "training_status": TRAINING_STATUS,
        "started_at_utc": datetime.now(UTC).isoformat(),
        "environment": "genesis-multi-v1",
        "live_trading": False,
        "status": "running",
    }


def freeze_experiment(manifest: dict[str, Any], freeze_path: Path) -> dict[str, Any]:
    frozen = {
        **manifest,
        "status": "frozen",
        "frozen_at_utc": datetime.now(UTC).isoformat(),
        "config_hash": canonical_hash(manifest["config"]),
        "frozen_dataset_checksums": manifest["dataset_checksums"],
    }
    freeze_path.parent.mkdir(parents=True, exist_ok=True)
    freeze_path.write_text(json.dumps(frozen, indent=2, sort_keys=True), encoding="utf-8")
    return frozen


def assert_isolation(train_checksums: dict[str, str], test_checksums: dict[str, str]) -> None:
    """November checksums must never appear in the October training set."""
    overlap = set(train_checksums.values()) & set(test_checksums.values())
    if overlap:
        raise ValueError(f"test-period data leaked into training checksums: {sorted(overlap)}")


def run_episode(
    datasets: dict[str, MarketDataset],
    config: MultiGenesisConfig,
    agent: Any,
    *,
    agent_label: str,
    seed: int = 42,
    persist_session: Any = None,
    recorder_path: Path | None = None,
) -> dict[str, Any]:
    env = MultiGenesisEnv(datasets, config, agent_id=agent_label)
    _, info = env.reset(seed=seed)
    guard = 0
    limit = len(env._master) + 10
    terminated = truncated = False
    while not (terminated or truncated):
        _, _, terminated, truncated, info = env.step_structured(agent.act(info))
        guard += 1
        if guard > limit and not (terminated or truncated):
            raise RuntimeError("episode exceeded master-clock bound without terminating")
    summary = env.episode_summary()
    recorder = env.recorder
    if recorder_path is not None:
        recorder_path.parent.mkdir(parents=True, exist_ok=True)
        recorder_path.write_text(recorder.to_jsonl(), encoding="utf-8")
    replayed = replay_multi(datasets, config, recorder, seed=seed, agent_label=agent_label)
    from rudra.genesis.replay import summaries_equivalent

    replay_ok = summaries_equivalent(summary, replayed.episode_summary())
    if persist_session is not None:
        persist_episode(
            persist_session,
            recorder,
            dataset_id=";".join(
                sorted(env.datasets[s].metadata.checksum_sha256 for s in env.symbols)
            ),
            instrument=",".join(env.symbols),
            config={"agent": agent_label, "seed": seed},
            summary=summary,
        )
    return {
        "agent_label": agent_label,
        "seed": seed,
        "summary": summary,
        "metrics": summary["metrics"],
        "per_instrument_metrics": summary["per_instrument_metrics"],
        "account": summary["account"],
        "positions": [p.snapshot(env._master_idx) for p in env.positions],
        "equity_curve": [str(x) for x in env.equity_curve],
        "executions": recorder.executions(),
        "rejections": [
            e.payload
            for e in recorder.events
            if e.kind == "action" and not e.payload.get("accepted")
        ],
        "replay_verified": replay_ok,
        "recorder_event_count": len(recorder.events),
        "recorder_path": str(recorder_path) if recorder_path else None,
    }


def replay_multi(
    datasets: dict[str, MarketDataset],
    config: MultiGenesisConfig,
    recorder: EpisodeRecorder,
    *,
    seed: int = 0,
    agent_label: str = "replay",
) -> MultiGenesisEnv:
    env = MultiGenesisEnv(datasets, config, agent_id=agent_label)
    env.reset(seed=seed)
    for payload in recorder.requested_actions():
        if env._terminated or env._truncated:
            break
        env.step_structured(action_from_dict(payload))
    return env


def run_validation_suite(
    month: str,
    timeframe: str,
    *,
    seed: int = 42,
    max_steps: int | None = None,
    out_dir: Path | None = None,
    persist_session: Any = None,
) -> list[dict[str, Any]]:
    """Scripted + seeded-random environment-validation episodes for a month."""
    datasets = load_month_datasets(month, timeframe)
    config = default_multi_config(max_steps=max_steps)
    checksums = {s: datasets[s].metadata.checksum_sha256 for s in datasets}
    results: list[dict[str, Any]] = []
    for agent, label in (
        (ScriptedValidationAgent(), "scripted-validation"),
        (SeededRandomAgent(seed=seed), "seeded-random-validation"),
    ):
        rec_path = (out_dir / f"{month}_{timeframe}_{label}.jsonl") if out_dir else None
        result = run_episode(
            datasets,
            config,
            agent,
            agent_label=label,
            seed=seed,
            persist_session=persist_session,
            recorder_path=rec_path,
        )
        result["manifest"] = build_manifest(
            period="development" if month.endswith("-10") else "test",
            month=month,
            timeframe=timeframe,
            agent_kind=label,
            agent_version=getattr(agent, "version", "unknown"),
            seed=seed,
            datasets=datasets,
            config=config,
            dataset_checksums=checksums,
        )
        result["manifest"]["status"] = "complete"
        results.append(result)
    return results

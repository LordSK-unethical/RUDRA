"""Persist a finished Genesis episode (recorder events) to the database.

Works identically on SQLite (local/tests) and PostgreSQL (SQLAlchemy).
Callers own the session/transaction; this module only adds rows.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from rudra.database.models.genesis_records import (
    GenesisActionModel,
    GenesisEpisodeModel,
    GenesisExecutionModel,
)
from rudra.genesis.recording import EpisodeRecorder


def persist_episode(
    session: Session,
    recorder: EpisodeRecorder,
    *,
    dataset_id: str,
    instrument: str,
    config: dict[str, Any],
    summary: dict[str, Any],
) -> str:
    existing = session.query(GenesisEpisodeModel).filter_by(episode_id=recorder.episode_id).first()
    if existing is not None:
        return recorder.episode_id  # idempotent re-persist (safe resume)
    session.add(
        GenesisEpisodeModel(
            episode_id=recorder.episode_id,
            agent_id=recorder.agent_id,
            dataset_id=dataset_id,
            instrument=instrument,
            seed=recorder.seed,
            config_json=json.dumps(config, default=str, sort_keys=True),
            summary_json=json.dumps(summary, default=str, sort_keys=True),
        )
    )
    for ev in recorder.events:
        if ev.kind == "action":
            act = ev.payload.get("action", {})
            session.add(
                GenesisActionModel(
                    episode_id=recorder.episode_id,
                    action_id=str(act.get("action_id", "")),
                    action_type=str(act.get("type", "unknown")),
                    accepted=1 if ev.payload.get("accepted") else 0,
                    reason=str(ev.payload.get("reason", "")),
                    payload_json=json.dumps(ev.payload, default=str, sort_keys=True),
                )
            )
        elif ev.kind == "execution":
            p = ev.payload
            session.add(
                GenesisExecutionModel(
                    episode_id=recorder.episode_id,
                    # execution ids are canonical per-episode; namespace for global uniqueness
                    execution_id=f"{recorder.episode_id}:{p.get('execution_id', '')}",
                    action_id=p.get("action_id"),
                    position_id=p.get("position_id"),
                    status=str(p.get("status", "unknown")),
                    execution_price=float(p["execution_price"])
                    if p.get("execution_price")
                    else None,
                    commission=float(p.get("commission") or 0.0),
                    payload_json=json.dumps(p, default=str, sort_keys=True),
                )
            )
    session.commit()
    return recorder.episode_id

"""SQLAlchemy-backed experience repository."""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

from rudra.database.models.experience_record import ExperienceRecordModel
from rudra.memory.experience import ExperienceRecord


class SqlExperienceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def save(self, record: ExperienceRecord) -> None:
        self._session.add(
            ExperienceRecordModel(
                agent_id=record.agent_id,
                timestamp=record.timestamp,
                observation_ref=record.observation_ref,
                action_json=json.dumps(record.action, default=str),
                reward=record.reward,
                next_observation_ref=record.next_observation_ref,
                done=record.done,
                metadata_json=json.dumps(record.metadata, default=str),
            )
        )
        self._session.commit()

    def load_for_agent(self, agent_id: str, limit: int = 1000) -> list[ExperienceRecord]:
        rows = (
            self._session.query(ExperienceRecordModel)
            .filter_by(agent_id=agent_id)
            .order_by(ExperienceRecordModel.id)
            .limit(limit)
            .all()
        )
        return [
            ExperienceRecord(
                agent_id=r.agent_id,
                timestamp=r.timestamp,
                observation_ref=r.observation_ref,
                action=json.loads(r.action_json or "{}"),
                reward=r.reward,
                next_observation_ref=r.next_observation_ref,
                done=bool(r.done),
                metadata=json.loads(r.metadata_json or "{}"),
            )
            for r in rows
        ]

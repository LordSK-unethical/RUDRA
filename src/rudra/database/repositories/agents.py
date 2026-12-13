from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from rudra.database.models.agent import AgentModel
from rudra.database.models.experiment import ExperimentModel


class AgentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        agent_id: str,
        generation_id: str | None = None,
        parent_agent_id: str | None = None,
        status: str = "created",
    ) -> AgentModel:
        row = AgentModel(
            agent_id=agent_id,
            generation_id=generation_id,
            parent_agent_id=parent_agent_id,
            status=status,
        )
        self._session.add(row)
        self._session.commit()
        return row

    def get_by_agent_id(self, agent_id: str) -> AgentModel | None:
        return self._session.query(AgentModel).filter_by(agent_id=agent_id).first()


class ExperimentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        *,
        experiment_id: str,
        name: str,
        seed: int = 0,
        agent_id: str | None = None,
        generation_id: str | None = None,
        config: dict[str, Any] | None = None,
        dataset_ref: str | None = None,
    ) -> ExperimentModel:
        row = ExperimentModel(
            experiment_id=experiment_id,
            name=name,
            seed=seed,
            agent_id=agent_id,
            generation_id=generation_id,
            config_json=json.dumps(config or {}),
            dataset_ref=dataset_ref,
        )
        self._session.add(row)
        self._session.commit()
        return row

    def get_by_experiment_id(self, experiment_id: str) -> ExperimentModel | None:
        return self._session.query(ExperimentModel).filter_by(experiment_id=experiment_id).first()

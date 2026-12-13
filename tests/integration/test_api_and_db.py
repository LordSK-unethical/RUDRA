from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from rudra.api.app import create_app
from rudra.core.config import Settings
from rudra.database.repositories.agents import AgentRepository, ExperimentRepository
from rudra.memory.experience import ExperienceRecord
from rudra.memory.repositories import SqlExperienceRepository


@pytest.fixture()
def client(tmp_path):
    s = Settings(
        database_url=f"sqlite+pysqlite:///{tmp_path}/api.db",
        mlflow_enabled=False,
    )
    app = create_app(s)
    return TestClient(app)


def test_health_endpoints(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    r = client.get("/health/ready")
    assert r.status_code == 200 and r.json()["database"] == "ok"
    r = client.get("/api/v1/system/info")
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "simulation" and body["simulation_only"] is True


def test_no_execution_endpoints_exposed(client):
    for path in ("/api/v1/orders", "/api/v1/trades", "/api/v1/broker"):
        assert client.get(path).status_code == 404


def test_db_repositories_and_rollback(db_session):
    agents = AgentRepository(db_session)
    row = agents.add("agent_1", generation_id=None)
    assert row.id is not None
    assert agents.get_by_agent_id("agent_1").agent_id == "agent_1"

    exps = ExperimentRepository(db_session)
    exps.add(experiment_id="exp_1", name="test-exp", seed=42, agent_id="agent_1", config={"a": 1})
    assert exps.get_by_experiment_id("exp_1").seed == 42

    repo = SqlExperienceRepository(db_session)
    rec = ExperienceRecord(agent_id="agent_1", reward=1.5, action={"kind": "no_op"})
    repo.save(rec)
    loaded = repo.load_for_agent("agent_1")
    assert len(loaded) == 1 and loaded[0].reward == 1.5


def test_db_transaction_rollback(db_session):
    from rudra.database.models.agent import AgentModel

    agents = AgentRepository(db_session)
    agents.add("agent_dup")
    try:
        db_session.add(AgentModel(agent_id="agent_dup"))
        db_session.commit()
        pytest.fail("unique constraint should have raised")
    except Exception:
        db_session.rollback()
    assert agents.get_by_agent_id("agent_dup") is not None  # original intact

"""Shared fixtures: synthetic series, sqlite DB, dummy agent."""

from __future__ import annotations

import os

os.environ.setdefault("RUDRA_DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("RUDRA_MLFLOW_ENABLED", "false")
os.environ.setdefault("RUDRA_CONFIG_FILE", "")  # empty => config/base.yaml discovery

import pytest
from sqlalchemy.orm import Session
from tests.fixtures.dummy_agent import DummyAgent

from rudra.core.config import get_settings
from rudra.data.processing.synthetic import generate_synthetic_ohlcv
from rudra.database.connection import init_schema, make_engine, make_session_factory


@pytest.fixture(scope="session")
def synthetic_records():
    return generate_synthetic_ohlcv(bars=120, seed=7)


@pytest.fixture(scope="session")
def settings():
    get_settings.cache_clear()
    return get_settings()


@pytest.fixture()
def db_session() -> Session:
    engine = make_engine("sqlite+pysqlite:///:memory:")
    init_schema(engine)
    factory = make_session_factory(engine)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def dummy_agent() -> DummyAgent:
    return DummyAgent(agent_id="agent_test_1")

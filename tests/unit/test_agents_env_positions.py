from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st
from tests.fixtures.dummy_agent import DummyAgent

from rudra.agents.registry import AgentRegistry
from rudra.core.exceptions import AgentError, PositionError
from rudra.core.types import Direction, Symbol
from rudra.environment.actions import ActionKind, TradingAction
from rudra.environment.base import RudraEnv
from rudra.environment.observations import MarketObservation
from rudra.execution.models import Position


def test_dummy_agent_interface(dummy_agent, synthetic_records):
    obs = MarketObservation(timestamp=synthetic_records[0].timestamp, latest=synthetic_records[0])
    dummy_agent.reset(seed=1)
    action = dummy_agent.act(obs)
    assert action.kind is ActionKind.NO_OP
    assert dummy_agent.observations_seen == 1
    state = dummy_agent.state_dict()
    clone = DummyAgent(agent_id="x")
    clone.load_state_dict(state)
    assert clone.observations_seen == 1


def test_registry():
    reg = AgentRegistry()
    reg.register("dummy", DummyAgent)
    assert reg.names() == ["dummy"]
    with pytest.raises(AgentError):
        reg.register("dummy", DummyAgent)


def test_env_reset_step_and_spaces(synthetic_records):
    env = RudraEnv(synthetic_records, window_size=4)
    obs, _ = env.reset(seed=0)
    assert obs.shape == env.observation_space.shape
    assert env.action_space.n == 4
    for _ in range(5):
        obs, _rew, term, _trunc, _info = env.step(0)
        assert obs.shape == env.observation_space.shape
        assert not term


def test_env_termination(synthetic_records):
    env = RudraEnv(synthetic_records[:3], window_size=2)
    env.reset(seed=0)
    term = False
    for _ in range(10):
        _, _, term, _, _ = env.step(0)
        if term:
            break
    assert term


def test_env_open_position_via_structured_action(synthetic_records):
    env = RudraEnv(synthetic_records, window_size=4)
    env.reset(seed=0)
    act = TradingAction(
        kind=ActionKind.OPEN, symbol=Symbol("SYNTH"), direction=Direction.LONG, size=2.0
    )
    _, _, _, _, info = env.step_structured(act)
    assert info["execution_accepted"] is True
    assert info["open_positions"] == 1


def test_position_lifecycle_and_pnl():
    p = Position(
        symbol=Symbol("SYNTH"),
        direction=Direction.LONG,
        entry_price=100.0,
        size=2.0,
        stop_loss=90.0,
    )
    p.update_with_price(110.0)
    assert p.max_favourable_excursion == pytest.approx(20.0)
    pnl = p.close(105.0)
    assert pnl == pytest.approx(10.0)
    assert p.realized_pnl == pytest.approx(10.0)
    with pytest.raises(PositionError):
        p.close(100.0)
    with pytest.raises(PositionError):
        p.update_with_price(101.0)


@given(
    price=st.floats(min_value=0.01, max_value=1e6), size=st.floats(min_value=0.001, max_value=1e4)
)
def test_long_unrealized_pnl_sign(price, size):
    p = Position(symbol=Symbol("SYNTH"), direction=Direction.LONG, entry_price=100.0, size=size)
    u = p.unrealized_pnl(price)
    assert (u == 0.0) or ((price > 100.0) == (u > 0.0))


def test_invalid_open_action_rejected():
    with pytest.raises(AgentError):
        TradingAction(kind=ActionKind.OPEN, size=1.0)

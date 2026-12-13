from __future__ import annotations

from decimal import Decimal

import pytest
from gymnasium.utils.env_checker import check_env
from tests.genesis.helpers import config, flat_dataset, rising_dataset

from rudra.genesis import GenesisAction, GenesisEnv
from rudra.genesis.models import ActionType
from rudra.genesis.rewards import EquityDeltaReward


def _env(ds=None, **kw):
    env = GenesisEnv(ds or rising_dataset(), config(**kw))
    env.reset(seed=0)
    return env


def _buy(qty="10"):
    return GenesisAction(type=ActionType.BUY, instrument="SYNTH", quantity=Decimal(qty))


def _sell(qty="10"):
    return GenesisAction(type=ActionType.SELL, instrument="SYNTH", quantity=Decimal(qty))


def test_gym_checker_and_spaces():
    env = GenesisEnv(rising_dataset(12), config())
    check_env(env, skip_render_check=True)
    obs, _info = env.reset(seed=3)
    assert env.observation_space.contains(obs)
    assert obs["market"].shape == (3, 5)
    assert env.action_space.contains(env.action_space.sample())


def test_next_bar_execution_price_with_spread_slippage():
    env = _env(flat_dataset(8))
    _, reward, _, _, info = env.step_structured(_buy("10"))
    assert reward == 0.0  # zero-reward default adapter
    exe = info["executions"][0]
    # bar1 open=100; buy ask = 100*(1+0.0001+0.0001)=100.02
    assert exe["execution_price"] == "100.02"
    assert info["positions"][0]["entry_price"] == "100.02"
    assert float(exe["spread_cost"]) == pytest.approx(0.1)  # 0.01/unit*10
    assert float(exe["commission"]) == pytest.approx(0.5001, abs=1e-6)


def test_buy_sell_close_hold_and_accounting():
    env = _env(rising_dataset(14))
    _, _, _, _, info = env.step_structured(_buy("10"))
    pid = info["positions"][0]["position_id"]
    _, _, _, _, info = env.step_structured(GenesisAction.hold())
    # entry at bar1 open 101 -> ask 101 + 101*(2bps/2 + 1bp) = 101.0202
    # equity = balance(-entry fee) + unrealized at bar2 close (102.5)
    acc = info["account"]
    assert float(acc["balance"]) == pytest.approx(100000 - 0.505101, abs=1e-4)
    assert float(acc["unrealized_pnl"]) == pytest.approx((102.5 - 101.0202) * 10, abs=1e-4)
    assert float(acc["equity"]) == pytest.approx(
        float(acc["balance"]) + float(acc["unrealized_pnl"]), abs=1e-4
    )
    _, _, _, _, info = env.step_structured(GenesisAction(type=ActionType.CLOSE, position_id=pid))
    assert info["positions"] == []
    closed = info["closed_positions"][0]
    assert closed["status"] == "closed"
    # invariants: balance recomputes from ledger, fees booked once
    assert env._account.invariants_hold(env.positions)
    costs_first = float(info["account"]["transaction_costs"])
    _, _, _, _, info = env.step_structured(GenesisAction.hold())
    assert float(info["account"]["transaction_costs"]) == costs_first


def test_opposite_after_close_allowed_but_not_simultaneous():
    env = _env(rising_dataset())
    _, _, _, _, info = env.step_structured(_buy("1"))
    pid = info["positions"][0]["position_id"]
    # simultaneous SELL (opposite) must be rejected, position untouched
    _, _, _, _, info = env.step_structured(_sell("1"))
    assert info["executions"][0]["status"] == "rejected"
    assert "hedging" in info["executions"][0]["rejection_reason"]
    assert len(info["positions"]) == 1
    # close first, then SELL is a new independent opportunity
    env.step_structured(GenesisAction(type=ActionType.CLOSE, position_id=pid))
    _, _, _, _, info = env.step_structured(_sell("1"))
    assert info["executions"][0]["status"] == "filled"
    assert info["positions"][0]["direction"] == "short"


def test_multiple_positions_independent_and_partial_close():
    env = _env(rising_dataset())
    _, _, _, _, _i1 = env.step_structured(_buy("10"))
    _, _, _, _, i2 = env.step_structured(_buy("5"))
    ids = [p["position_id"] for p in i2["positions"]]
    assert len(ids) == 2 and ids[0] != ids[1]
    env.step_structured(
        GenesisAction(type=ActionType.SET_SL, position_id=ids[0], stop_loss=Decimal("95"))
    )
    _, _, _, _, info = env.step_structured(
        GenesisAction(type=ActionType.CLOSE, position_id=ids[0], quantity=Decimal("4"))
    )
    by_id = {p["position_id"]: p for p in info["positions"]}
    assert by_id[ids[0]]["remaining_quantity"] == "6"  # partially closed
    assert by_id[ids[0]]["status"] == "partially_closed"
    assert by_id[ids[1]]["remaining_quantity"] == "5"  # untouched
    assert by_id[ids[1]]["stop_loss"] is None


def test_sl_tp_management_rules():
    env = _env(rising_dataset())
    _, _, _, _, info = env.step_structured(_buy("1"))
    pid = info["positions"][0]["position_id"]
    _, _, _, _, info = env.step_structured(
        GenesisAction(type=ActionType.SET_SL, position_id=pid, stop_loss=Decimal("95"))
    )
    assert info["positions"][0]["stop_loss"] == "95"
    # SET again must reject (use MODIFY); rejection is recorded, state intact
    _, _, _, _, info = env.step_structured(
        GenesisAction(type=ActionType.SET_SL, position_id=pid, stop_loss=Decimal("96"))
    )
    assert info["executions"][0]["status"] == "rejected"
    assert info["positions"][0]["stop_loss"] == "95"
    _, _, _, _, info = env.step_structured(
        GenesisAction(type=ActionType.MODIFY_SL, position_id=pid, stop_loss=Decimal("97"))
    )
    assert info["positions"][0]["stop_loss"] == "97"
    _, _, _, _, info = env.step_structured(
        GenesisAction(type=ActionType.REMOVE_SL, position_id=pid)
    )
    assert info["positions"][0]["stop_loss"] is None
    # unknown / closed targets reject without mutation
    bal = info["account"]["balance"]
    _, _, _, _, info = env.step_structured(
        GenesisAction(type=ActionType.SET_SL, position_id="pos_nope", stop_loss=Decimal("1"))
    )
    assert info["account"]["balance"] == bal


def test_risk_rejections_recorded():
    env = _env(rising_dataset(), max_position_size=Decimal("5"))
    _, _, _, _, info = env.step_structured(_buy("10"))
    assert info["executions"][0]["status"] == "rejected"
    assert info["positions"] == []
    actions = [e.payload for e in env.recorder.events if e.kind == "action"]
    assert actions[-1]["accepted"] is False


def test_invalid_quantities_and_unknown_position():
    from rudra.core.exceptions import AgentError

    env = _env(rising_dataset())
    with pytest.raises(AgentError):
        _buy("0")
    _, _, _, _, info = env.step_structured(
        GenesisAction(type=ActionType.CLOSE, position_id="missing")
    )
    assert info["executions"][0]["status"] == "rejected"


def test_termination_truncation_and_end_policy():
    env = _env(flat_dataset(4))
    env.step_structured(_buy("1"))
    terminated = False
    for _ in range(10):
        _, _, terminated, _, info = env.step_structured(GenesisAction.hold())
        if terminated:
            break
    assert terminated
    assert info["positions"] == []  # close_at_final applied, nothing erased
    assert len(info["closed_positions"]) == 1

    env2 = _env(flat_dataset(20), max_steps=2)
    env2.step_structured(_buy("1"))
    _, _, _, truncated, _ = env2.step_structured(GenesisAction.hold())
    assert truncated


def test_short_accounting_sign():
    env = _env(rising_dataset())
    _, _, _, _, info = env.step_structured(_sell("10"))
    # price rises next bars -> short unrealized negative
    _, _, _, _, info = env.step_structured(GenesisAction.hold())
    assert float(info["positions"][0]["unrealized_pnl"]) < 0
    assert env._account.invariants_hold(env.positions)


def test_experimental_reward_adapter_is_opt_in():
    env = GenesisEnv(rising_dataset(), config(), reward_adapter=EquityDeltaReward())
    env.reset(seed=0)
    _, reward, _, _, _ = env.step_structured(_buy("10"))
    assert isinstance(reward, float)
    assert env.recorder.events[-1].payload["adapter"] == "experimental-equity-delta"

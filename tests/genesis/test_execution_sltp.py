from __future__ import annotations

from decimal import Decimal

from tests.genesis.helpers import config, make_records

from rudra.genesis import GenesisAction, GenesisEnv
from rudra.genesis.market_data import MarketDataset
from rudra.genesis.models import ActionType


def _ds(bars):
    return MarketDataset.from_records(make_records(bars), source="synthetic-test")


def _buy_at_open(env, qty="10", sl=None, tp=None):
    env.reset(seed=0)
    _, _, _, _, info = env.step_structured(
        GenesisAction(
            type=ActionType.BUY,
            instrument="SYNTH",
            quantity=Decimal(qty),
            stop_loss=sl,
            take_profit=tp,
        )
    )
    return info


def test_stop_loss_triggers_on_bar_touch():
    # bar2 drops through SL=98 (low 97)
    ds = _ds(
        [
            (100, 101, 99, 100),
            (100, 101, 99, 100),
            (100, 101, 97, 98),
            (98, 99, 97, 98),
            (98, 99, 97, 98),
        ]
    )
    env = GenesisEnv(ds, config())
    info = _buy_at_open(env, sl=Decimal("98"))
    assert info["positions"]
    _, _, _, _, info = env.step_structured(GenesisAction.hold())
    assert info["positions"] == []
    assert info["closed_positions"][0]["closing_reason"] == "stop_loss"


def test_gap_through_stop_fills_at_open_not_sl():
    # bar2 opens at 90 (gap below SL 98): fill base = open (worse than SL)
    ds = _ds(
        [
            (100, 101, 99, 100),
            (100, 101, 99, 100),
            (90, 91, 89, 90),
            (90, 91, 89, 90),
            (90, 91, 89, 90),
        ]
    )
    env = GenesisEnv(ds, config())
    _buy_at_open(env, sl=Decimal("98"))
    _, _, _, _, info = env.step_structured(GenesisAction.hold())
    exe = next(e for e in info["executions"] if e["action_type"] == "close")
    # bid = 90*(1-0.0001-0.0001)=89.982 < SL 98 (never assumes SL price)
    assert float(exe["execution_price"]) < 90.0


def test_take_profit_never_better_than_requested():
    # bar2 gaps up through TP=105 (open 110): fill at TP, not at open
    ds = _ds(
        [
            (100, 101, 99, 100),
            (100, 101, 99, 100),
            (110, 111, 109, 110),
            (110, 111, 109, 110),
            (110, 111, 109, 110),
        ]
    )
    env = GenesisEnv(ds, config())
    _buy_at_open(env, tp=Decimal("105"))
    _, _, _, _, info = env.step_structured(GenesisAction.hold())
    exe = next(e for e in info["executions"] if e["action_type"] == "close")
    assert float(exe["execution_price"]) < 105.0  # after bid costs, never > TP
    assert info["closed_positions"][0]["closing_reason"] == "take_profit"


def test_ambiguous_bar_applies_adverse_sl_first():
    # bar2 touches both SL 98 (low 97) and TP 105 (high 106): SL must win
    ds = _ds(
        [
            (100, 101, 99, 100),
            (100, 101, 99, 100),
            (100, 106, 97, 100),
            (100, 101, 99, 100),
            (100, 101, 99, 100),
        ]
    )
    env = GenesisEnv(ds, config())
    _buy_at_open(env, sl=Decimal("98"), tp=Decimal("105"))
    _, _, _, _, info = env.step_structured(GenesisAction.hold())
    closed = info["closed_positions"][0]
    assert closed["closing_reason"] == "ambiguous_adverse_first"
    exe = next(e for e in info["executions"] if e["action_type"] == "close")
    assert exe["ambiguous"] is True


def test_short_sl_tp_sides():
    ds = _ds(
        [
            (100, 101, 99, 100),
            (100, 101, 99, 100),
            (100, 115, 99, 114),
            (114, 115, 113, 114),
            (114, 115, 113, 114),
        ]
    )
    env = GenesisEnv(ds, config())
    env.reset(seed=0)
    _, _, _, _, info = env.step_structured(
        GenesisAction(
            type=ActionType.SELL,
            instrument="SYNTH",
            quantity=Decimal("1"),
            stop_loss=Decimal("110"),
        )
    )
    _, _, _, _, info = env.step_structured(GenesisAction.hold())
    assert info["positions"] == []
    assert info["closed_positions"][0]["closing_reason"] == "stop_loss"
    assert float(info["closed_positions"][0]["realized_pnl"]) < 0


def test_mfe_mae_tracked():
    ds = _ds(
        [
            (100, 101, 99, 100),
            (100, 110, 95, 108),
            (108, 109, 107, 108),
            (108, 109, 107, 108),
            (108, 109, 107, 108),
        ]
    )
    env = GenesisEnv(ds, config())
    _buy_at_open(env)
    pos = env.positions[0]
    assert float(pos.max_favourable_excursion) > 0
    assert float(pos.max_adverse_excursion) >= 0
    assert (
        pos.snapshot(2)["max_favourable_excursion"].startswith("9")
        or float(pos.max_favourable_excursion) > 90
    )

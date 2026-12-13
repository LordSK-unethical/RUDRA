from __future__ import annotations

import math

import pytest

from rudra.core.config import RiskConfig
from rudra.core.types import Direction, Symbol
from rudra.evaluation.metrics import (
    max_drawdown,
    net_pnl,
    profit_factor,
    risk_adjusted_return,
    win_rate,
)
from rudra.execution.order_manager import OrderManager
from rudra.execution.position_manager import PositionManager
from rudra.execution.risk.engine import RiskEngine


def _omanager(limits: RiskConfig) -> OrderManager:
    return OrderManager(RiskEngine(limits), PositionManager())


def test_risk_rejects_oversize():
    om = _omanager(RiskConfig(max_position_size=5.0))
    res = om.submit_open(
        symbol=Symbol("SYNTH"), direction=Direction.LONG, size=10.0, reference_price=100.0
    )
    assert res.accepted is False and "max_position_size" in res.reason


def test_risk_rejects_too_many_positions():
    om = _omanager(RiskConfig(max_open_positions=1))
    r1 = om.submit_open(
        symbol=Symbol("AAA"), direction=Direction.LONG, size=1, reference_price=10.0
    )
    r2 = om.submit_open(
        symbol=Symbol("BBB"), direction=Direction.LONG, size=1, reference_price=10.0
    )
    assert r1.accepted and not r2.accepted


def test_no_hedging_opposite_direction_rejected():
    om = _omanager(RiskConfig())
    r1 = om.submit_open(
        symbol=Symbol("SYNTH"), direction=Direction.LONG, size=1, reference_price=100.0
    )
    r2 = om.submit_open(
        symbol=Symbol("SYNTH"), direction=Direction.SHORT, size=1, reference_price=100.0
    )
    assert r1.accepted and not r2.accepted
    assert "hedg" in r2.reason


def test_position_ids_independent():
    om = _omanager(RiskConfig())
    a = om.submit_open(symbol=Symbol("AAA"), direction=Direction.LONG, size=1, reference_price=10.0)
    b = om.submit_open(symbol=Symbol("BBB"), direction=Direction.LONG, size=1, reference_price=10.0)
    assert a.position_id != b.position_id


def test_metrics():
    pnls = [10.0, -5.0, 20.0, -5.0]
    assert net_pnl(pnls) == pytest.approx(20.0)
    assert win_rate(pnls) == pytest.approx(0.5)
    assert profit_factor(pnls) == pytest.approx(3.0)
    assert max_drawdown([100.0, 120.0, 90.0, 110.0]) == pytest.approx(30.0)
    assert risk_adjusted_return([100.0, 100.0, 100.0]) == 0.0
    assert profit_factor([5.0]) == math.inf

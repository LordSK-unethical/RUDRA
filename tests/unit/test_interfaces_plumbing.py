"""Runtime checks for interface/plumbing modules (evaluation summaries,
evolution bookkeeping, memory buffer, monitoring, tracking no-op, CLI)."""

from __future__ import annotations

import pytest
from tests.fixtures.dummy_agent import DummyAgent

from rudra.core.types import Direction, Symbol
from rudra.evaluation.generalization import evaluate_generalization
from rudra.evaluation.performance import PerformanceSummary
from rudra.evaluation.risk_metrics import worst_adverse_excursion
from rudra.evaluation.tracking import log_metrics, log_params, track_run
from rudra.evolution.evaluation import run_episode
from rudra.evolution.generations import new_generation_record
from rudra.evolution.interfaces import PopulationMember
from rudra.evolution.population import best_member, mean_fitness
from rudra.execution.models import Position
from rudra.main import main as cli_main
from rudra.memory.experience import ExperienceBuffer, ExperienceRecord
from rudra.monitoring.health import HealthReport
from rudra.monitoring.metrics import render_metrics


def test_performance_summary():
    s = PerformanceSummary.from_series([10.0, -5.0], [100.0, 110.0, 105.0])
    assert s.net_pnl == pytest.approx(5.0)
    assert s.to_dict()["trade_count"] == 2


def test_risk_metrics_from_positions():
    p = Position(symbol=Symbol("SYNTH"), direction=Direction.LONG, entry_price=100.0, size=1.0)
    p.update_with_price(90.0)
    assert worst_adverse_excursion([p]) == pytest.approx(10.0)


def test_generalization_interface():
    res = evaluate_generalization(
        lambda: DummyAgent("a"),
        lambda agent, split: 10.0 if split == "train" else 4.0,
    )
    assert res.gap == pytest.approx(6.0)


def test_evolution_bookkeeping():
    rec = new_generation_record(0, member_count=3, best_fitness=1.5)
    assert rec.index == 0 and rec.member_count == 3
    pop = [
        PopulationMember(agent=DummyAgent("a"), fitness=1.0),
        PopulationMember(agent=DummyAgent("b"), fitness=3.0),
    ]
    assert best_member(pop).agent.agent_id == "b"
    assert mean_fitness(pop) == pytest.approx(2.0)


def test_run_episode_with_dummy_agent(synthetic_records):
    from rudra.environment.base import RudraEnv

    env = RudraEnv(synthetic_records[:10], window_size=2)
    result = run_episode(DummyAgent("ep"), env, seed=0)
    assert result["steps"] == 10


def test_memory_buffer_bounds():
    buf = ExperienceBuffer(capacity=2)
    for i in range(5):
        buf.append(ExperienceRecord(agent_id="a", reward=float(i)))
    assert len(buf) == 2
    assert buf.all()[-1].reward == 4.0
    buf.clear()
    assert len(buf) == 0


def test_monitoring_and_tracking_noop(settings):
    assert HealthReport(True, True, True).to_dict()["ready"] is True
    out = render_metrics()
    assert b"rudra_" in out
    with track_run(settings, "test-run"):
        log_params(settings, {"seed": 1})
        log_metrics(settings, {"acc": 0.5})


def test_cli_main(capsys):
    assert cli_main() == 0
    assert "simulation-only" in capsys.readouterr().out

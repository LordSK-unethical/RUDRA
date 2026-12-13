from __future__ import annotations

from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st
from tests.genesis.helpers import config, rising_dataset

from rudra.genesis import GenesisAction, GenesisEnv
from rudra.genesis.evaluation import split_dataset
from rudra.genesis.models import ActionType
from rudra.genesis.persistence import persist_episode
from rudra.genesis.replay import replay_recorder, summaries_equivalent


def _run_scripted():
    env = GenesisEnv(rising_dataset(14), config())
    _, _info = env.reset(seed=7)
    env.step_structured(
        GenesisAction(type=ActionType.BUY, instrument="SYNTH", quantity=Decimal("3"))
    )
    env.step_structured(GenesisAction.hold())
    # find position and close it
    pid = env.positions[0].position_id
    env.step_structured(GenesisAction(type=ActionType.CLOSE, position_id=pid))
    for _ in range(20):
        _, _, term, trunc, _ = env.step_structured(GenesisAction.hold())
        if term or trunc:
            break
    return env


def test_replay_reproduces_economics():
    env = _run_scripted()
    replayed = replay_recorder(rising_dataset(14), config(), env.recorder)
    assert summaries_equivalent(env.episode_summary(), replayed.episode_summary())


def test_two_identical_runs_equivalent():
    a, b = _run_scripted(), _run_scripted()
    assert summaries_equivalent(a.episode_summary(), b.episode_summary())
    assert a.recorder.to_jsonl().count('"kind": "execution"') == b.recorder.to_jsonl().count(
        '"kind": "execution"'
    )


def test_recorder_jsonl_roundtrip():
    from rudra.genesis.recording import EpisodeRecorder

    env = _run_scripted()
    clone = EpisodeRecorder.from_jsonl(env.recorder.to_jsonl())
    assert len(clone.events) == len(env.recorder.events)
    assert clone.requested_actions() == env.recorder.requested_actions()


def test_evaluation_metrics_and_split():
    env = _run_scripted()
    m = env.episode_summary()["metrics"]
    for key in (
        "net_pnl",
        "gross_profit",
        "gross_loss",
        "profit_factor",
        "win_rate",
        "average_win",
        "average_loss",
        "max_drawdown",
        "drawdown_duration_steps",
        "equity_volatility",
        "worst_trade",
        "largest_losing_streak",
        "positions",
    ):
        assert key in m
    split = split_dataset(rising_dataset(100))
    n = len(split.train.records) + len(split.validation.records) + len(split.test.records)
    assert n == 100
    assert split.train.records[-1].timestamp < split.test.records[0].timestamp


def test_persistence_sqlite(db_session):
    from sqlalchemy import func, select

    from rudra.database.models.genesis_records import GenesisActionModel, GenesisEpisodeModel

    env = _run_scripted()
    persist_episode(
        db_session,
        env.recorder,
        dataset_id=env.dataset.metadata.dataset_id,
        instrument="SYNTH",
        config={k: str(v) for k, v in env.config.model_dump().items()},
        summary=env.episode_summary(),
    )
    ep = db_session.execute(select(GenesisEpisodeModel)).first()
    assert ep is not None
    n_actions = db_session.execute(select(func.count(GenesisActionModel.id))).scalar()
    assert n_actions and int(n_actions) > 0


@given(
    qty=st.decimals(min_value="0.001", max_value="1000", places=3),
    entry=st.decimals(min_value="1", max_value="1000", places=2),
)
def test_position_unrealized_formula(qty, entry):
    from tests.genesis.helpers import T0

    from rudra.core.types import Direction
    from rudra.genesis.models import GenesisPosition

    long = GenesisPosition(
        instrument="SYNTH",
        direction=Direction.LONG,
        entry_price=entry,
        entry_timestamp=T0,
        initial_quantity=qty,
    )
    long.update_mark(entry + 1)
    assert long.unrealized_pnl == qty
    short = GenesisPosition(
        instrument="SYNTH",
        direction=Direction.SHORT,
        entry_price=entry,
        entry_timestamp=T0,
        initial_quantity=qty,
    )
    short.update_mark(entry + 1)
    assert short.unrealized_pnl == -qty

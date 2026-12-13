from __future__ import annotations

import csv
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from tests.genesis.helpers import T0

from rudra.core.exceptions import DataValidationError
from rudra.data.schemas.ohlcv import OHLCVRecord
from rudra.genesis import GenesisAction
from rudra.genesis.agents3a import SeededRandomAgent
from rudra.genesis.datasets3a import analyze_records
from rudra.genesis.dukascopy_data import DukascopyDownloader, month_chunks
from rudra.genesis.experiment3a import assert_isolation, freeze_experiment
from rudra.genesis.instrument_specs import SPECS
from rudra.genesis.market_data import MarketDataset
from rudra.genesis.models import ActionType
from rudra.genesis.multi_env import MultiGenesisEnv, build_multi_config
from rudra.genesis.report3a import build_report
from rudra.genesis.timeframes import aggregate_m15


def _rows(start_offset_min=0, n=20, base=100.0):
    return [
        {
            "symbol": "XAUUSD",
            "timestamp": T0 + timedelta(minutes=start_offset_min + i),
            "open": base + i,
            "high": base + i + 1,
            "low": base + i - 1,
            "close": base + i + 0.5,
            "volume": 1.0,
        }
        for i in range(n)
    ]


def test_month_chunks_boundaries():
    chunks = month_chunks(datetime(2026, 10, 1, tzinfo=UTC), datetime(2026, 12, 1, tzinfo=UTC))
    assert chunks == [
        (datetime(2026, 10, 1, tzinfo=UTC), datetime(2026, 11, 1, tzinfo=UTC)),
        (datetime(2026, 11, 1, tzinfo=UTC), datetime(2026, 12, 1, tzinfo=UTC)),
    ]


def test_downloader_mock_success_resume_and_checksum(tmp_path):
    calls = {"n": 0}

    def fetch(sym, start, end):
        calls["n"] += 1
        return _rows()

    dl = DukascopyDownloader(
        raw_root=tmp_path / "raw",
        manifests_root=tmp_path / "man",
        fetch=fetch,
        throttle_seconds=0,
        sleep_fn=lambda s: None,
    )
    man = dl.download_chunk("XAUUSD", T0, T0 + timedelta(minutes=20))
    assert man["status"] == "complete" and man["record_count"] == 20
    assert man["sha256"] and (tmp_path / "man" / "XAUUSD" / f"{T0:%Y-%m}.json").exists()
    again = dl.download_chunk("XAUUSD", T0, T0 + timedelta(minutes=20))
    assert again.get("resumed") is True and calls["n"] == 1  # duplicate protection


def test_downloader_retry_then_success_and_partial_rejected(tmp_path):
    attempts = {"n": 0}

    def flaky(sym, start, end):
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise RuntimeError("boom")
        return _rows()

    dl = DukascopyDownloader(
        raw_root=tmp_path / "raw",
        manifests_root=tmp_path / "man",
        fetch=flaky,
        throttle_seconds=0,
        sleep_fn=lambda s: None,
    )
    assert dl.download_chunk("XAUUSD", T0, T0 + timedelta(minutes=20))["status"] == "complete"
    assert attempts["n"] == 3

    def dup_fetch(sym, start, end):
        rows = _rows()
        return [*rows, rows[0]]  # duplicate timestamp

    dl2 = DukascopyDownloader(
        raw_root=tmp_path / "raw2",
        manifests_root=tmp_path / "man2",
        fetch=dup_fetch,
        throttle_seconds=0,
        sleep_fn=lambda s: None,
    )
    with pytest.raises(DataValidationError):
        dl2.download_chunk("XAUUSD", T0, T0 + timedelta(minutes=20))


def _minute_records(n: int = 15):
    return [
        OHLCVRecord(
            symbol="SYNTH",
            timestamp=T0 + timedelta(minutes=i),
            open=100.0 + i,
            high=101.0 + i,
            low=99.0 + i,
            close=100.5 + i,
            volume=1.0,
        )
        for i in range(n)
    ]


def test_m15_aggregation_complete_and_incomplete_no_lookahead():
    recs = _minute_records(15)
    agg = aggregate_m15(recs)
    assert len(agg.complete) == 1 and agg.incomplete_buckets == ()
    candle = agg.complete[0]
    assert candle.open == 100.0 and candle.close == 114.5
    assert candle.high == 115.0 and candle.low == 99.0
    # availability timestamp = bucket close: never presented during its own bucket
    assert candle.timestamp == T0 + timedelta(minutes=15)
    agg2 = aggregate_m15(recs[:-1])
    assert agg2.complete == () and len(agg2.incomplete_buckets) == 1


def test_coverage_analysis_reports_gaps_without_filling():
    recs = _minute_records(3)
    gapped = [recs[0], recs[2]]
    a = analyze_records(gapped)
    assert a["missing_minutes_within_span"] == 1 and a["record_count"] == 2


def _multi_datasets():
    def ds(symbol_price, step_hours, n, base, offset_min=0):
        recs = [
            OHLCVRecord(
                symbol=symbol_price,
                timestamp=T0 + timedelta(minutes=offset_min) + i * timedelta(hours=step_hours),
                open=base + i,
                high=base + i + 1,
                low=base + i - 1,
                close=base + i + 0.5,
                volume=1.0,
            )
            for i in range(n)
        ]
        return MarketDataset.from_records(recs, source="synthetic-test")

    # XAU hourly from T0; BTC every 2h offset by 30min: asynchronous calendars.
    return {"XAUUSD": ds("XAUUSD", 1, 30, 100.0), "BTCUSD": ds("BTCUSD", 2, 16, 80000.0, 30)}


def _multi_env():
    cfg = build_multi_config(
        {s: SPECS[s] for s in ("XAUUSD", "BTCUSD")},
        initial_cash=Decimal("100000"),
        window_size=3,
    )
    env = MultiGenesisEnv(_multi_datasets(), cfg)
    env.reset(seed=0)
    return env


def test_multi_positions_coexist_and_cross_instrument_scan_regression():
    env = _multi_env()
    _, _, _, _, info = env.step_structured(
        GenesisAction(type=ActionType.BUY, instrument="XAUUSD", quantity=Decimal("1"))
    )
    # pending executes at XAUUSD's next bar (master clock may tick BTC first)
    for _ in range(4):
        if info["positions"]:
            break
        _, _, _, _, info = env.step_structured(GenesisAction.hold())
    pid = info["positions"][0]["position_id"]
    assert pid.startswith("pos_XAUUSD_")
    env.step_structured(
        GenesisAction(type=ActionType.SET_TP, position_id=pid, take_profit=Decimal("120"))
    )
    # many steps pass; BTC bars are ~80000 and must NEVER trigger XAU TP=120
    for _ in range(6):
        _, _, _, _, info = env.step_structured(GenesisAction.hold())
    assert any(p["position_id"] == pid for p in info["positions"])
    # BTC position coexists with XAU position
    _, _, _, _, info = env.step_structured(
        GenesisAction(type=ActionType.BUY, instrument="BTCUSD", quantity=Decimal("0.01"))
    )
    assert {p["instrument"] for p in info["positions"]} == {"XAUUSD", "BTCUSD"}
    # opposite XAU rejected while XAU long open
    _, _, _, _, info = env.step_structured(
        GenesisAction(type=ActionType.SELL, instrument="XAUUSD", quantity=Decimal("1"))
    )
    assert info["executions"][0]["status"] == "rejected"
    # shared accounting: exposure covers both instruments
    assert float(info["account"]["gross_exposure"]) > 800.0
    assert env._account.invariants_hold(env.positions)


def test_isolation_and_freeze(tmp_path):
    with pytest.raises(ValueError):
        assert_isolation({"XAUUSD": "aaa"}, {"XAUUSD": "aaa"})
    assert_isolation({"XAUUSD": "aaa"}, {"XAUUSD": "bbb"})  # disjoint passes
    manifest = {
        "config": {"initial_cash": "10000"},
        "dataset_checksums": {"XAUUSD": "aaa"},
        "training_status": "x",
    }
    frozen = freeze_experiment(manifest, tmp_path / "frozen.json")
    assert frozen["status"] == "frozen" and frozen["config_hash"]
    assert (
        json.loads((tmp_path / "frozen.json").read_text())["config_hash"] == frozen["config_hash"]
    )


def test_seeded_random_agent_deterministic():
    info = {"positions": []}
    a = [SeededRandomAgent(seed=5).act(info) for _ in range(3)]
    b = [SeededRandomAgent(seed=5).act(info) for _ in range(3)]
    # fresh instances with same seed produce same first action
    assert a[0].type == b[0].type


def test_report_generation_and_undefined_profit_factor(tmp_path):
    run = {
        "label": "synthetic-run",
        "period": "development",
        "agent_label": "scripted-validation",
        "seed": 1,
        "replay_verified": True,
        "metrics": {
            "net_pnl": 10.0,
            "gross_profit": 10.0,
            "gross_loss": 0.0,
            "profit_factor": float("inf"),
            "win_rate": 1.0,
            "average_win": 10.0,
            "average_loss": 0.0,
            "trade_count": 1,
            "max_drawdown": 0.0,
            "drawdown_duration_steps": 0,
            "worst_trade": 10.0,
            "largest_losing_streak": 0,
        },
        "per_instrument_metrics": {},
        "account": {"balance": "10010"},
        "positions": [],
        "equity_curve": ["10000", "10010"],
        "executions": [],
        "rejections": [],
        "manifest": {},
    }
    out = build_report(
        {
            "raw_manifests": [],
            "quality": {},
            "runs": [run],
            "prices": {},
            "diagnostics": {"replay": "PASS"},
        },
        tmp_path,
    )
    assert (tmp_path / "report.html").exists() and (tmp_path / "report.json").exists()
    rows = list(csv.DictReader((tmp_path / "metrics.csv").open()))
    assert rows[0]["profit_factor"].startswith("N/A")
    assert "GENUINE TRAINING" in (tmp_path / "report.html").read_text()
    assert out["run_count"] == 1


def test_cli_parser_commands():
    from rudra.genesis.cli import build_parser

    parser = build_parser()
    args = parser.parse_args(
        ["download-data", "--symbols", "XAUUSD", "--start", "2026-10-01", "--end", "2026-12-01"]
    )
    assert args.provider == "dukascopy"
    args2 = parser.parse_args(["run-test", "--month", "2026-11"])
    assert args2.month == "2026-11"

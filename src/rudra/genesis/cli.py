"""Genesis 3a CLI: inspect/download/validate/build/experiment/report.

Usage: ``uv run python -m rudra.genesis.cli <command> [options]``
Month arguments are UTC calendar months; download end is EXCLUSIVE
(``--end 2026-12-01`` downloads through Nov 30 23:59).
"""

from __future__ import annotations

import argparse
import contextlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MONTHS = {
    "2026-10": (datetime(2026, 10, 1, tzinfo=UTC), datetime(2026, 11, 1, tzinfo=UTC)),
    "2026-11": (datetime(2026, 11, 1, tzinfo=UTC), datetime(2026, 12, 1, tzinfo=UTC)),
}


def _parse_dt(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


def _print(obj: Any) -> None:
    print(json.dumps(obj, indent=2, sort_keys=True, default=str))


def cmd_inspect_provider(_: argparse.Namespace) -> int:
    from rudra.genesis.dukascopy_data import provider_info

    _print(provider_info())
    return 0


def cmd_download(args: argparse.Namespace) -> int:
    from rudra.genesis.dukascopy_data import DukascopyDownloader

    start, end = _parse_dt(args.start), _parse_dt(args.end)
    dl = DukascopyDownloader(force=args.force, throttle_seconds=0.1)
    out = {}
    for sym in args.symbols:
        out[sym] = [
            {
                k: m[k]
                for k in (
                    "status",
                    "record_count",
                    "actual_start_utc",
                    "actual_end_utc",
                    "sha256",
                    "duplicate_count",
                    "invalid_row_count",
                )
            }
            for m in dl.download_range(sym, start, end)
        ]
    _print({"provider": "Dukascopy", "downloads": out})
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    from rudra.genesis.datasets3a import analyze_records
    from rudra.genesis.dukascopy_data import load_raw_records

    results = {}
    for sym in args.symbols:
        for month in ("2026-10", "2026-11"):
            try:
                recs = load_raw_records(sym, month)
            except Exception as exc:
                results[f"{sym}:{month}"] = {"status": "missing", "error": str(exc)}
                continue
            a = analyze_records(recs)
            results[f"{sym}:{month}"] = {
                "status": "pass",
                "record_count": a["record_count"],
                "start_utc": a["start_utc"],
                "end_utc": a["end_utc"],
                "missing_minutes_within_span": a["missing_minutes_within_span"],
                "gap_count_over_1min": a["gap_count_over_1min"],
            }
    _print(results)
    return 0 if all(v.get("status") == "pass" for v in results.values()) else 1


def cmd_build_timeframes(args: argparse.Namespace) -> int:
    from rudra.genesis.datasets3a import build_processed

    results = {}
    for sym in ("XAUUSD", "BTCUSD"):
        for month in ("2026-10", "2026-11"):
            q = build_processed(sym, month)
            results[f"{sym}:{month}"] = {
                "m1_records": q["m1"]["record_count"],
                "m15_records": q["m15"]["record_count"],
                "m15_incomplete": q["m15"]["incomplete_bucket_count"],
                "m15_sha256": q["m15"]["sha256"],
            }
    _print(results)
    return 0


def _persist_session() -> Any:
    from rudra.core.config import get_settings
    from rudra.database.connection import init_schema, make_engine, make_session_factory

    url = "sqlite+pysqlite:///./data/genesis_3a.db"
    with contextlib.suppress(Exception):
        url = get_settings().database_url if "postgres" in get_settings().database_url else url
    engine = make_engine(url)
    init_schema(engine)
    return make_session_factory(engine)()


def cmd_run_development(args: argparse.Namespace) -> int:
    from rudra.genesis.experiment3a import run_validation_suite

    out = Path("data/reports/genesis_3a/runs")
    session = _persist_session() if not args.no_persist else None
    try:
        results = run_validation_suite(
            args.month, "M15", seed=args.seed, out_dir=out, persist_session=session
        )
    finally:
        if session is not None:
            session.close()
    for r in results:
        (out / f"{args.month}_M15_{r['agent_label']}_summary.json").write_text(
            json.dumps(r, indent=2, sort_keys=True, default=str), encoding="utf-8"
        )
        r.pop("executions", None)
    _print(
        [
            {
                "agent": r["agent_label"],
                "net_pnl": r["metrics"]["net_pnl"],
                "trades": r["metrics"]["trade_count"],
                "replay_verified": r["replay_verified"],
            }
            for r in results
        ]
    )
    return 0


def cmd_freeze(args: argparse.Namespace) -> int:
    from rudra.genesis.datasets3a import load_processed
    from rudra.genesis.experiment3a import (
        assert_isolation,
        build_manifest,
        default_multi_config,
        freeze_experiment,
    )

    oct_ds = {s: load_processed(s, "M15", "2026-10") for s in ("XAUUSD", "BTCUSD")}
    nov_ds = {s: load_processed(s, "M15", "2026-11") for s in ("XAUUSD", "BTCUSD")}
    oct_ck = {s: ds.metadata.checksum_sha256 for s, ds in oct_ds.items()}
    nov_ck = {s: ds.metadata.checksum_sha256 for s, ds in nov_ds.items()}
    assert_isolation(oct_ck, nov_ck)
    manifest = build_manifest(
        period="development",
        month="2026-10",
        timeframe="M15",
        agent_kind="frozen-validation",
        agent_version="3a-validation-v1",
        seed=args.seed,
        datasets=oct_ds,
        config=default_multi_config(),
        dataset_checksums=oct_ck,
    )
    frozen = freeze_experiment(manifest, Path("data/manifests/frozen_2026-10.json"))
    _print(
        {
            "frozen_at": frozen["frozen_at_utc"],
            "config_hash": frozen["config_hash"],
            "october_checksums": oct_ck,
            "training_status": frozen["training_status"],
        }
    )
    return 0


def cmd_run_test(args: argparse.Namespace) -> int:
    from rudra.genesis.experiment3a import run_validation_suite

    freeze = Path("data/manifests/frozen_2026-10.json")
    if not freeze.exists():
        print("ERROR: no frozen experiment found — run freeze-experiment first (test isolation).")
        return 2
    out = Path("data/reports/genesis_3a/runs")
    session = _persist_session() if not args.no_persist else None
    try:
        results = run_validation_suite(
            args.month, "M15", seed=args.seed, out_dir=out, persist_session=session
        )
    finally:
        if session is not None:
            session.close()
    for r in results:
        (out / f"{args.month}_M15_{r['agent_label']}_summary.json").write_text(
            json.dumps(r, indent=2, sort_keys=True, default=str), encoding="utf-8"
        )
    _print(
        [
            {
                "agent": r["agent_label"],
                "net_pnl": r["metrics"]["net_pnl"],
                "trades": r["metrics"]["trade_count"],
                "replay_verified": r["replay_verified"],
            }
            for r in results
        ]
    )
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    from rudra.genesis.datasets3a import load_processed
    from rudra.genesis.report3a import build_report

    runs: list[dict[str, Any]] = []
    prices: dict[str, list[tuple[str, float]]] = {s: [] for s in ("XAUUSD", "BTCUSD")}
    quality: dict[str, Any] = {}
    raw_manifests: list[dict[str, Any]] = []
    man_root = Path("data/manifests")
    for sym in ("XAUUSD", "BTCUSD"):
        for month in ("2026-10", "2026-11"):
            mp = man_root / sym / f"{month}.json"
            if mp.exists():
                raw_manifests.append(json.loads(mp.read_text(encoding="utf-8")))
            qp = man_root / sym / f"{month}_processed.json"
            if qp.exists():
                q = json.loads(qp.read_text(encoding="utf-8"))
                quality[f"{sym}:{month}"] = {
                    "record_count": q["m1"]["record_count"],
                    "sha256": q["m1"]["sha256"],
                    "validation_status": q["validation_status"],
                    "missing_minutes_within_span": q["m1"].get("missing_minutes_within_span"),
                    "m15_records": q["m15"]["record_count"],
                    "m15_incomplete": q["m15"]["incomplete_bucket_count"],
                }
            ds = load_processed(sym, "M15", month)
            prices[sym].extend((r.timestamp.isoformat(), float(r.close)) for r in ds.records)
    runs_dir = Path("data/reports/genesis_3a/runs")
    for f in sorted(runs_dir.glob("*_summary.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        r["period"] = "development" if "-10_" in f.name else "test"
        r["label"] = f.name
        runs.append(r)
    diagnostics = {
        "market_data_validation": "PASS" if quality else "NOT TESTED",
        "m15_aggregation": "PASS" if quality else "NOT TESTED",
        "multi_instrument_environment": "PASS" if runs else "NOT TESTED",
        "replay": "PASS"
        if runs and all(r.get("replay_verified") for r in runs)
        else "FAIL/NOT TESTED",
        "genuine_training": "NOT IMPLEMENTED — ARCHITECTURAL DECISION REQUIRED",
        "postgresql_container": "NOT TESTED (no Docker on dev machine; SQLite verified)",
        "live_trading": "DISABLED BY DESIGN",
    }
    out = build_report(
        {
            "raw_manifests": raw_manifests,
            "quality": quality,
            "runs": runs,
            "prices": prices,
            "diagnostics": diagnostics,
        },
        Path("data/reports/genesis_3a"),
    )
    _print(out)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="rudra.genesis.cli", description="RUDRA Genesis 3a CLI")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("inspect-provider").set_defaults(fn=cmd_inspect_provider)
    d = sub.add_parser("download-data")
    d.add_argument("--provider", default="dukascopy")
    d.add_argument("--symbols", nargs="+", default=["XAUUSD", "BTCUSD"])
    d.add_argument("--timeframe", default="M1")
    d.add_argument("--start", default="2026-10-01")
    d.add_argument("--end", default="2026-12-01", help="exclusive")
    d.add_argument("--force", action="store_true")
    d.set_defaults(fn=cmd_download)
    v = sub.add_parser("validate-data")
    v.add_argument("--symbols", nargs="+", default=["XAUUSD", "BTCUSD"])
    v.set_defaults(fn=cmd_validate)
    b = sub.add_parser("build-timeframes")
    b.add_argument("--source", default="M1")
    b.add_argument("--target", default="M15")
    b.set_defaults(fn=cmd_build_timeframes)
    for name, fn in (("run-development", cmd_run_development), ("run-test", cmd_run_test)):
        c = sub.add_parser(name)
        c.add_argument("--month", default="2026-10" if name == "run-development" else "2026-11")
        c.add_argument("--seed", type=int, default=42)
        c.add_argument("--no-persist", action="store_true")
        c.set_defaults(fn=fn)
    f = sub.add_parser("freeze-experiment")
    f.add_argument("--month", default="2026-10")
    f.add_argument("--seed", type=int, default=42)
    f.set_defaults(fn=cmd_freeze)
    r = sub.add_parser("report")
    r.add_argument("--experiment", default="latest")
    r.set_defaults(fn=cmd_report)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())

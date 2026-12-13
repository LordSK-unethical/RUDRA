"""Genesis 3a comprehensive backtest report (HTML + JSON + CSV).

Numbers come only from recorded episode summaries/events. Undefined
metrics (e.g. profit factor with no losing trades) are reported as
``N/A`` with an explanation — never silently as zero. Charts are inline
SVG with axes/units, and every chart is backed by the CSV/JSON tables.
"""

from __future__ import annotations

import csv
import html
import json
from collections import Counter
from pathlib import Path
from typing import Any

from rudra.genesis.experiment3a import TRAINING_STATUS


def _fmt_pf(metrics: dict[str, Any]) -> str:
    import math

    gross_loss = float(metrics.get("gross_loss") or 0)
    gross_profit = float(metrics.get("gross_profit") or 0)
    if gross_loss == 0:
        return "N/A (no losing trades)" if gross_profit > 0 else "N/A (no trades)"
    pf = metrics.get("profit_factor")
    try:
        pf_f = float(pf)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "N/A"
    return "N/A (no losing trades)" if math.isinf(pf_f) else f"{pf_f:.4f}"


def metric_row(label: str, metrics: dict[str, Any]) -> dict[str, Any]:
    return {
        "run": label,
        "metric": label,
        "net_pnl": metrics.get("net_pnl"),
        "gross_profit": metrics.get("gross_profit"),
        "gross_loss": metrics.get("gross_loss"),
        "profit_factor": _fmt_pf(metrics),
        "win_rate": metrics.get("win_rate"),
        "average_win": metrics.get("average_win"),
        "average_loss": metrics.get("average_loss"),
        "trade_count": metrics.get("trade_count"),
        "max_drawdown": metrics.get("max_drawdown"),
        "drawdown_duration_steps": metrics.get("drawdown_duration_steps"),
        "worst_trade": metrics.get("worst_trade"),
        "largest_losing_streak": metrics.get("largest_losing_streak"),
    }


def _downsample(values: list[float], limit: int = 600) -> list[tuple[int, float]]:
    if len(values) <= limit:
        return list(enumerate(values))
    step = len(values) / limit
    return [(int(i * step), values[int(i * step)]) for i in range(limit)]


def line_chart(
    title: str,
    series: list[tuple[str, list[float], str]],
    y_label: str = "value",
    width: int = 900,
    height: int = 300,
) -> str:
    pts_all = [v for _, vals, _ in series for v in vals]
    if not pts_all:
        return f"<h3>{html.escape(title)}</h3><p>No data.</p>"
    lo, hi = min(pts_all), max(pts_all)
    if hi == lo:
        hi = lo + 1.0
    pad = (hi - lo) * 0.08 or 1.0
    lo -= pad
    hi += pad
    ml, mr, mt, mb = 70, 20, 30, 40
    iw, ih = width - ml - mr, height - mt - mb

    def x(i: int, n: int) -> float:
        return ml + (i / max(n - 1, 1)) * iw

    def y(v: float) -> float:
        return mt + (1 - (v - lo) / (hi - lo)) * ih

    parts = [
        f'<svg width="{width}" height="{height}" role="img" aria-label="{html.escape(title)}">',
        f'<text x="{ml}" y="18" font-size="14">{html.escape(title)}</text>',
        f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt + ih}" stroke="#888"/>',
        f'<line x1="{ml}" y1="{mt + ih}" x2="{ml + iw}" y2="{mt + ih}" stroke="#888"/>',
        f'<text x="5" y="{mt + 12}" font-size="11">{hi:.2f}</text>',
        f'<text x="5" y="{mt + ih}" font-size="11">{lo:.2f}</text>',
        f'<text x="{ml}" y="{height - 5}" font-size="11">index (chronological)</text>',
        f'<text x="5" y="{mt + ih // 2}" font-size="11" transform="rotate(-90 12 {mt + ih // 2})">{html.escape(y_label)}</text>',
    ]
    for label, vals, color in series:
        n = len(vals)
        pts = " ".join(f"{x(i, n):.1f},{y(v):.1f}" for i, v in _downsample(vals))
        parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="1.5" points="{pts}"/>')
        parts.append(
            f'<text x="{ml + 10}" y="{mt + 16 + 14 * len(parts)}" font-size="11" fill="{color}">{html.escape(label)}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def bar_chart(title: str, labels: list[str], values: list[float], unit: str = "") -> str:
    if not values:
        return f"<h3>{html.escape(title)}</h3><p>No data.</p>"
    mx = max(abs(v) for v in values) or 1.0
    w, bw = 900, max(40, 800 // max(len(values), 1))
    h = 260
    parts = [
        f'<svg width="{w}" height="{h}" role="img"><text x="10" y="18" font-size="14">{html.escape(title)}</text>'
    ]
    for i, (lab, v) in enumerate(zip(labels, values, strict=False)):
        bh = abs(v) / mx * 180
        x0 = 30 + i * (bw + 15)
        color = "#2a7" if v >= 0 else "#c33"
        parts.append(f'<rect x="{x0}" y="{200 - bh}" width="{bw}" height="{bh}" fill="{color}"/>')
        parts.append(f'<text x="{x0}" y="220" font-size="10">{html.escape(lab)}</text>')
        parts.append(
            f'<text x="{x0}" y="{195 - bh}" font-size="10">{v:.2f}{html.escape(unit)}</text>'
        )
    parts.append('<line x1="20" y1="200" x2="880" y2="200" stroke="#888"/></svg>')
    return "\n".join(parts)


def _write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def build_report(data: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    """data keys: raw_manifests, quality, runs (list with period labels),
    prices {symbol: [(ts, close)]}, diagnostics dict."""
    out_dir.mkdir(parents=True, exist_ok=True)
    runs = data.get("runs", [])
    # ---- CSVs ---------------------------------------------------------------
    metric_rows: list[dict[str, Any]] = []
    trade_rows: list[dict[str, Any]] = []
    equity_rows: list[dict[str, Any]] = []
    drawdown_rows: list[dict[str, Any]] = []
    execution_rows: list[dict[str, Any]] = []
    rejection_rows: list[dict[str, Any]] = []
    for run in runs:
        label = run.get("label", "run")
        period = run.get("period", "")
        metric_rows.append({**metric_row(label, run["metrics"]), "period": period})
        for sym, m in (run.get("per_instrument_metrics") or {}).items():
            metric_rows.append({**metric_row(f"{label}:{sym}", m), "period": period})
        for p in run.get("positions", []):
            trade_rows.append(
                {
                    "run": label,
                    "period": period,
                    "position_id": p.get("position_id"),
                    "instrument": p.get("instrument"),
                    "direction": p.get("direction"),
                    "status": p.get("status"),
                    "entry_price": p.get("entry_price"),
                    "exit_price": p.get("exit_price"),
                    "entry_timestamp": p.get("entry_timestamp"),
                    "exit_timestamp": p.get("exit_timestamp"),
                    "realized_pnl": p.get("realized_pnl"),
                    "entry_fees": p.get("entry_fees"),
                    "exit_fees": p.get("exit_fees"),
                    "total_costs": p.get("total_costs"),
                    "mfe": p.get("max_favourable_excursion"),
                    "mae": p.get("max_adverse_excursion"),
                    "closing_reason": p.get("closing_reason"),
                }
            )
        curve = [float(x) for x in run.get("equity_curve", [])]
        peak = curve[0] if curve else 0.0
        for i, v in enumerate(curve):
            peak = max(peak, v)
            equity_rows.append({"run": label, "period": period, "step": i, "equity": v})
            drawdown_rows.append(
                {
                    "run": label,
                    "period": period,
                    "step": i,
                    "drawdown": peak - v,
                    "peak_equity": peak,
                }
            )
        for e in run.get("executions", []):
            execution_rows.append({"run": label, "period": period, **e})
        for r in run.get("rejections", []):
            rejection_rows.append(
                {
                    "run": label,
                    "period": period,
                    "reason": r.get("reason"),
                    "action": r.get("action", {}),
                }
            )
    _write_csv(
        out_dir / "metrics.csv",
        metric_rows,
        [
            "run",
            "period",
            "metric",
            "net_pnl",
            "gross_profit",
            "gross_loss",
            "profit_factor",
            "win_rate",
            "average_win",
            "average_loss",
            "trade_count",
            "max_drawdown",
            "drawdown_duration_steps",
            "worst_trade",
            "largest_losing_streak",
        ],
    )
    _write_csv(
        out_dir / "trades.csv",
        trade_rows,
        [
            "run",
            "period",
            "position_id",
            "instrument",
            "direction",
            "status",
            "entry_price",
            "exit_price",
            "entry_timestamp",
            "exit_timestamp",
            "realized_pnl",
            "entry_fees",
            "exit_fees",
            "total_costs",
            "mfe",
            "mae",
            "closing_reason",
        ],
    )
    _write_csv(out_dir / "equity_curve.csv", equity_rows, ["run", "period", "step", "equity"])
    _write_csv(
        out_dir / "drawdown.csv",
        drawdown_rows,
        ["run", "period", "step", "drawdown", "peak_equity"],
    )
    _write_csv(
        out_dir / "executions.csv",
        execution_rows,
        [
            "run",
            "period",
            "execution_id",
            "action_id",
            "timestamp",
            "instrument",
            "action_type",
            "status",
            "executed_quantity",
            "execution_price",
            "spread_cost",
            "slippage_cost",
            "commission",
            "position_id",
            "rejection_reason",
            "ambiguous",
        ],
    )
    _write_csv(
        out_dir / "rejected_actions.csv", rejection_rows, ["run", "period", "reason", "action"]
    )

    report_json = {
        "training_status": TRAINING_STATUS,
        "raw_manifests": data.get("raw_manifests", []),
        "quality": data.get("quality", {}),
        "runs": [
            {
                "label": r.get("label"),
                "period": r.get("period"),
                "agent_label": r.get("agent_label"),
                "seed": r.get("seed"),
                "metrics": r.get("metrics"),
                "per_instrument_metrics": r.get("per_instrument_metrics"),
                "account": r.get("account"),
                "replay_verified": r.get("replay_verified"),
                "manifest": r.get("manifest"),
            }
            for r in runs
        ],
        "diagnostics": data.get("diagnostics", {}),
        "undefined_metric_notes": {
            "profit_factor": "N/A when gross_loss is 0 (no losing trades) or both gross profit/loss are 0; never reported as 0.",
            "win_rate": "0 trades => 0.0 by convention in engine metrics; trade_count disambiguates.",
        },
    }
    (out_dir / "report.json").write_text(
        json.dumps(report_json, indent=2, sort_keys=True, default=str), encoding="utf-8"
    )

    # ---- HTML ------------------------------------------------------------------
    [r for r in runs if r.get("period") == "development"]
    [r for r in runs if r.get("period") == "test"]
    charts: list[str] = []
    for sym, series in (data.get("prices") or {}).items():
        vals = [float(c) for _, c in series]
        charts.append(
            line_chart(f"{sym} price history (close, {sym})", [(sym, vals, "#36c")], f"{sym} USD")
        )
    for run in runs:
        curve = [float(x) for x in run.get("equity_curve", [])]
        if curve:
            charts.append(
                line_chart(f"Equity curve — {run.get('label')}", [("equity", curve, "#2a7")], "USD")
            )
            dd, peak = [], curve[0]
            for v in curve:
                peak = max(peak, v)
                dd.append(peak - v)
            charts.append(
                line_chart(f"Drawdown — {run.get('label')}", [("drawdown", dd, "#c33")], "USD")
            )
    cost_labels: list[str] = []
    cost_values: list[float] = []
    rej_counter: Counter[str] = Counter()
    for run in runs:
        for e in run.get("executions", []):
            for key, _lab in (
                ("spread_cost", "spread"),
                ("slippage_cost", "slippage"),
                ("commission", "commission"),
            ):
                if key not in cost_labels:
                    cost_labels.append(key)
                    cost_values.append(0.0)
                cost_values[cost_labels.index(key)] += float(e.get(key) or 0)
        for r in run.get("rejections", []):
            rej_counter[str(r.get("reason", "unknown"))] += 1
    if runs:
        charts.append(
            bar_chart("Execution cost breakdown (USD, all runs)", cost_labels, cost_values, "")
        )
    if rej_counter:
        charts.append(
            bar_chart(
                "Rejected actions by category (count)",
                list(rej_counter)[:8],
                [float(v) for v in list(rej_counter.values())[:8]],
            )
        )
    # instrument P&L bars (first scripted run per period)
    pnl_labels, pnl_values = [], []
    for run in runs:
        for sym, m in (run.get("per_instrument_metrics") or {}).items():
            pnl_labels.append(f"{run.get('period')}:{sym}")
            pnl_values.append(float(m.get("net_pnl") or 0))
    if pnl_values:
        charts.append(bar_chart("Instrument-level net P&L (USD)", pnl_labels, pnl_values))

    def table(rows: list[dict[str, Any]], fields: list[str]) -> str:
        head = "".join(f"<th>{html.escape(f)}</th>" for f in fields)
        body = "".join(
            "<tr>" + "".join(f"<td>{html.escape(str(r.get(f, '')))}</td>" for f in fields) + "</tr>"
            for r in rows
        )
        return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"

    diag = data.get("diagnostics", {})
    diag_rows = [{"subsystem": k, "status": v} for k, v in sorted(diag.items())]
    html_doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>RUDRA Genesis 3a Backtest Report</title>
<style>body{{font-family:sans-serif;margin:2em;max-width:1100px}}table{{border-collapse:collapse;margin:1em 0}}
th,td{{border:1px solid #999;padding:4px 8px;font-size:13px}}th{{background:#eee}}code{{background:#f4f4f4;padding:1px 4px}}
.warn{{background:#ffe9e9;padding:8px}}</style></head><body>
<h1>RUDRA Genesis 3a — Backtest Report</h1>
<h2>14.1 Executive summary</h2>
<p><b>Purpose:</b> establish whether RUDRA Genesis reliably experiences, records, reproduces and
evaluates two real historical markets (XAUUSD, BTCUSD M1→M15) with honest execution/accounting,
before any learning architecture is chosen.</p>
<p><b>Genuine training:</b> <span class="warn">{html.escape(TRAINING_STATUS)}</span>.
October runs are labelled environment-validation experiments (scripted / seeded-random agents);
no learner exists in this repository, so no learning, evolution, or profitable behaviour is claimed.
Random-action profitability, if any, is <b>not</b> evidence of learning.</p>
<p>Holds: see report.json for full manifests, checksums, seeds and configuration.</p>
<h2>14.2 Dataset quality</h2>
{
        table(
            [
                {
                    "instrument": k.split(":")[0],
                    "month": k.split(":")[1] if ":" in k else "",
                    **{kk: vv for kk, vv in v.items() if kk != "gaps"},
                }
                for k, v in (data.get("quality") or {}).items()
            ],
            ["instrument", "month", "record_count", "sha256", "validation_status"],
        )
    }
<h2>14.3-14.5 Metrics (October development vs November test - never combined)</h2>
{
        table(
            metric_rows,
            [
                "run",
                "period",
                "metric",
                "net_pnl",
                "gross_profit",
                "gross_loss",
                "profit_factor",
                "win_rate",
                "trade_count",
                "max_drawdown",
            ],
        )
    }
<p>Profit factor is <b>N/A</b> when there are no losing trades (undefined, not zero).</p>
<h2>14.6 Visualizations (numbers in CSV/JSON)</h2>
{"".join(charts)}
<h2>14.7 October vs November</h2>
<p>October = development/training period (labelled validation experiments only). November =
independent out-of-sample test under frozen configuration. See metrics table by period.
Two months cannot establish generalisation.</p>
<h2>14.8 Implementation diagnostics</h2>
{table(diag_rows, ["subsystem", "status"])}
<h2>Limitations</h2>
<ul>
<li>OHLCV (bid) simulation: spread/slippage/fees are explicit assumptions, not measured execution.</li>
<li>No genuine learner: training blocked pending architecture decision.</li>
<li>PostgreSQL container: not exercised (no Docker on dev machine); SQLite verified.</li>
<li>Dukascopy volume = provider-reported units, summed for M15 (documented assumption).</li>
</ul>
<h2>Reproduction</h2>
<code>uv run python -m rudra.genesis.cli download-data --symbols XAUUSD BTCUSD --start 2026-10-01 --end 2026-12-01</code><br>
<code>uv run python -m rudra.genesis.cli validate-data --symbols XAUUSD BTCUSD</code><br>
<code>uv run python -m rudra.genesis.cli build-timeframes --source M1 --target M15</code><br>
<code>uv run python -m rudra.genesis.cli run-development --month 2026-10; freeze-experiment; run-test --month 2026-11; report</code>
</body></html>"""
    (out_dir / "report.html").write_text(html_doc, encoding="utf-8")
    return {
        "html": str(out_dir / "report.html"),
        "json": str(out_dir / "report.json"),
        "csv_files": [
            "metrics.csv",
            "trades.csv",
            "equity_curve.csv",
            "drawdown.csv",
            "executions.csv",
            "rejected_actions.csv",
        ],
        "run_count": len(runs),
    }

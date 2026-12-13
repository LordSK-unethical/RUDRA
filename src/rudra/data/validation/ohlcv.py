"""Validate sequences of OHLCV records without modifying them."""

from __future__ import annotations

import itertools
from datetime import datetime, timedelta
from typing import Any

from rudra.data.schemas.ohlcv import OHLCVRecord, ValidationIssue, ValidationReport


def validate_records(
    records: list[OHLCVRecord],
    *,
    expected_interval: timedelta | None = None,
    symbols: set[str] | None = None,
) -> ValidationReport:
    """Check duplicates, ordering, per-symbol gaps and invariants.

    Records failing ``OHLCVRecord`` construction never reach here; callers
    validating untrusted rows should use :func:`validate_raw_rows`.
    """
    report = ValidationReport(total_records=len(records))
    by_symbol: dict[str, list[datetime]] = {}
    for i, r in enumerate(records):
        by_symbol.setdefault(str(r.symbol), []).append(r.timestamp)
        if symbols is not None and str(r.symbol) not in symbols:
            report.issues.append(ValidationIssue(i, r.timestamp, f"unexpected symbol {r.symbol}"))
    for sym, stamps in by_symbol.items():
        seen: set[datetime] = set()
        for ts in stamps:
            if ts in seen:
                report.duplicate_timestamps.append(ts)
            seen.add(ts)
        ordered = sorted(seen)
        if ordered != stamps:
            report.issues.append(
                ValidationIssue(None, None, f"timestamps not sorted for symbol {sym}")
            )
        if expected_interval is not None:
            for a, b in itertools.pairwise(ordered):
                if b - a != expected_interval:
                    cur = a + expected_interval
                    while cur < b:
                        report.missing_timestamps.append(cur)
                        cur += expected_interval
    return report


def validate_raw_rows(rows: list[dict[str, Any]]) -> tuple[list[OHLCVRecord], ValidationReport]:
    """Validate untrusted dict rows; invalid rows are reported, not dropped silently."""
    report = ValidationReport(total_records=len(rows))
    valid: list[OHLCVRecord] = []
    for i, row in enumerate(rows):
        try:
            valid.append(OHLCVRecord(**row))
        except Exception as exc:  # pydantic ValidationError
            report.issues.append(ValidationIssue(i, None, str(exc)))
    return valid, report

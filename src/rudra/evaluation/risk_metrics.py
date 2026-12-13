"""Excursion metrics from closed positions (MFE/MAE in currency terms)."""

from __future__ import annotations

from collections.abc import Sequence

from rudra.execution.models import Position


def max_favourable_excursions(positions: Sequence[Position]) -> list[float]:
    return [p.max_favourable_excursion for p in positions]


def max_adverse_excursions(positions: Sequence[Position]) -> list[float]:
    return [p.max_adverse_excursion for p in positions]


def worst_adverse_excursion(positions: Sequence[Position]) -> float:
    vals = max_adverse_excursions(positions)
    return max(vals) if vals else 0.0

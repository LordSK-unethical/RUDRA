"""Prometheus metrics (registry only; no scrape endpoint is exposed in
this foundation — wire one deliberately when a deployment phase needs it)."""

from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Gauge, generate_latest

REGISTRY = CollectorRegistry()
ENV_STEPS = Counter("rudra_env_steps_total", "Environment steps taken", registry=REGISTRY)
POSITIONS_OPEN = Gauge("rudra_positions_open", "Open positions", registry=REGISTRY)


def render_metrics() -> bytes:
    return generate_latest(REGISTRY)

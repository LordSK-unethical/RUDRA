"""MLflow integration (lazy, opt-in).

Disabled by default: when ``mlflow_enabled`` is false every call is a
no-op, so tests/CI never need a tracking server. Experiments recorded
here are never auto-registered as production models.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from rudra.core.config import Settings


@contextmanager
def track_run(settings: Settings, run_name: str) -> Iterator[None]:
    if not settings.mlflow_enabled:
        yield
        return
    import mlflow

    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    mlflow.set_experiment(settings.mlflow_experiment_name)
    with mlflow.start_run(run_name=run_name):
        yield


def log_params(settings: Settings, params: dict[str, Any]) -> None:
    if not settings.mlflow_enabled:
        return
    import mlflow

    mlflow.log_params({k: str(v) for k, v in params.items()})


def log_metrics(settings: Settings, metrics: dict[str, float]) -> None:
    if not settings.mlflow_enabled:
        return
    import mlflow

    mlflow.log_metrics({k: float(v) for k, v in metrics.items()})

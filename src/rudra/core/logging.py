"""Structured stdlib logging: console (+ optional file), timestamps,
module names, and an optional experiment-id context var. Never log secrets."""

from __future__ import annotations

import logging
import sys
from contextvars import ContextVar
from pathlib import Path

_experiment_id: ContextVar[str | None] = ContextVar("rudra_experiment_id", default=None)


def set_experiment_id(experiment_id: str | None) -> None:
    _experiment_id.set(experiment_id)


class _ExperimentFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.experiment_id = _experiment_id.get() or "-"
        return True


def configure_logging(level: str = "INFO", log_file: str | None = None) -> logging.Logger:
    """Configure the ``rudra`` logger tree. Idempotent."""
    root = logging.getLogger("rudra")
    root.setLevel(level.upper())
    root.handlers.clear()
    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | exp=%(experiment_id)s | %(message)s"
    )
    filt = _ExperimentFilter()
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    console.addFilter(filt)
    root.addHandler(console)
    if log_file:
        path = Path(log_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(path, encoding="utf-8")
        fh.setFormatter(fmt)
        fh.addFilter(filt)
        root.addHandler(fh)
    root.propagate = False
    return root


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"rudra.{name}")

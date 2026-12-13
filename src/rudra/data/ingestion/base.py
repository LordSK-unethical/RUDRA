"""Ingestion contract: a source yields raw rows/dicts; validation lives
in ``rudra.data.validation`` so provenance and failures stay explicit."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import Any


class DataSource(ABC):
    """Abstract historical/live observation source."""

    source_name: str = "unknown"
    license_note: str = "must be documented by concrete sources"

    @abstractmethod
    def iter_raw_rows(self) -> Iterator[dict[str, Any]]:
        """Yield raw row dicts (unvalidated)."""
        raise NotImplementedError


class InMemoryDataSource(DataSource):
    """Trivial source serving in-memory rows (tests/fixtures)."""

    def __init__(self, rows: list[dict[str, Any]], source_name: str = "in-memory") -> None:
        self._rows = rows
        self.source_name = source_name
        self.license_note = "caller-supplied rows"

    def iter_raw_rows(self) -> Iterator[dict[str, Any]]:
        yield from self._rows

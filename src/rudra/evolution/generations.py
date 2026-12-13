"""Generation bookkeeping records (persisted via database repositories)."""

from __future__ import annotations

from rudra.core.types import GenerationIdentifier, new_id
from rudra.evolution.interfaces import GenerationRecord


def new_generation_record(
    index: int, member_count: int, best_fitness: float | None = None
) -> GenerationRecord:
    ident = GenerationIdentifier(
        generation_id=new_id("gen"),  # type: ignore[arg-type]
        index=index,
    )
    return GenerationRecord(
        generation_id=ident.generation_id,
        index=index,
        member_count=member_count,
        best_fitness=best_fitness,
    )

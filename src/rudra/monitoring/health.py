from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HealthReport:
    live: bool
    ready: bool
    database_ok: bool | None = None

    def to_dict(self) -> dict[str, object]:
        return {"live": self.live, "ready": self.ready, "database_ok": self.database_ok}

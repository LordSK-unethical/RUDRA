"""Append-only episode event recording + deterministic replay.

Every event has a monotonically increasing sequence number and a stable
JSON-safe payload (Decimals as strings) so an episode can be persisted
and reconstructed exactly (docs/genesis/REPLAY_AND_REPRODUCIBILITY.md).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from rudra.core.types import new_id, utcnow
from rudra.genesis.models import GenesisAction


@dataclass(frozen=True)
class EpisodeEvent:
    seq: int
    event_id: str
    timestamp: datetime
    kind: str  # episode_start | action | execution | position | account | reward | episode_end
    payload: dict[str, Any]


@dataclass
class EpisodeRecorder:
    episode_id: str = field(default_factory=lambda: new_id("epi"))
    agent_id: str = "unknown"
    seed: int = 0
    events: list[EpisodeEvent] = field(default_factory=list)

    def record(
        self, kind: str, payload: dict[str, Any], at: datetime | None = None
    ) -> EpisodeEvent:
        ev = EpisodeEvent(
            seq=len(self.events),
            event_id=new_id("evt"),
            timestamp=at or utcnow(),
            kind=kind,
            payload=payload,
        )
        self.events.append(ev)
        return ev

    def requested_actions(self) -> list[dict[str, Any]]:
        """Agent action dicts in submission order (replay input)."""
        return [e.payload["action"] for e in self.events if e.kind == "action"]

    def executions(self) -> list[dict[str, Any]]:
        return [e.payload for e in self.events if e.kind == "execution"]

    def to_jsonl(self) -> str:
        return "\n".join(
            json.dumps(
                {
                    "seq": e.seq,
                    "event_id": e.event_id,
                    "timestamp": e.timestamp.isoformat(),
                    "kind": e.kind,
                    "payload": e.payload,
                },
                sort_keys=True,
            )
            for e in self.events
        )

    @classmethod
    def from_jsonl(cls, text: str) -> EpisodeRecorder:
        rec = cls()
        for line in text.strip().splitlines():
            if not line.strip():
                continue
            d = json.loads(line)
            rec.events.append(
                EpisodeEvent(
                    seq=int(d["seq"]),
                    event_id=d["event_id"],
                    timestamp=datetime.fromisoformat(d["timestamp"]),
                    kind=d["kind"],
                    payload=d["payload"],
                )
            )
        rec.events.sort(key=lambda e: e.seq)
        return rec

    def summary(self) -> dict[str, Any]:
        kinds: dict[str, int] = {}
        for e in self.events:
            kinds[e.kind] = kinds.get(e.kind, 0) + 1
        return {
            "episode_id": self.episode_id,
            "agent_id": self.agent_id,
            "seed": self.seed,
            "event_count": len(self.events),
            "event_kinds": kinds,
            "executions": len(self.executions()),
        }


def action_from_dict(data: dict[str, Any]) -> GenesisAction:
    """Rebuild a GenesisAction from a recorded payload (replay)."""
    from decimal import Decimal

    from rudra.genesis.models import ActionType

    def dec(key: str) -> Decimal | None:
        return Decimal(str(data[key])) if data.get(key) is not None else None

    return GenesisAction(
        type=ActionType(str(data["type"])),
        instrument=data.get("instrument"),
        position_id=data.get("position_id"),
        quantity=dec("quantity"),
        stop_loss=dec("stop_loss"),
        take_profit=dec("take_profit"),
        action_id=str(data.get("action_id") or new_id("act")),
    )

"""Trading action mechanics.

``TradingAction`` is a *request* an agent makes. It is validated by the
risk engine before anything happens. ``ActionKind`` enumerates available
mechanics only; it encodes no entry/exit policy (that is what an agent
must discover). The Gymnasium ``Discrete`` mapping in ``base.py`` is a
provisional plumbing placeholder documented as a research decision.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from rudra.core.exceptions import AgentError
from rudra.core.types import Direction, Symbol


class ActionKind(StrEnum):
    NO_OP = "no_op"
    OPEN = "open"
    CLOSE = "close"


@dataclass(frozen=True)
class TradingAction:
    kind: ActionKind = ActionKind.NO_OP
    symbol: Symbol | None = None
    direction: Direction | None = None
    size: float = 0.0
    stop_loss: float | None = None
    take_profit: float | None = None
    position_id: str | None = None

    def __post_init__(self) -> None:
        if self.kind is ActionKind.OPEN:
            if self.symbol is None or self.direction is None:
                raise AgentError("OPEN action requires symbol and direction")
            if self.size <= 0:
                raise AgentError("OPEN action requires size > 0")
        elif self.kind is ActionKind.CLOSE and self.position_id is None:
            raise AgentError("CLOSE action requires position_id")

    @classmethod
    def no_op(cls) -> TradingAction:
        return cls(kind=ActionKind.NO_OP)

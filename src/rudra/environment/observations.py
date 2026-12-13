"""Observation models: raw market window + account/position facts.

No indicators, patterns, or interpretations are added here — features are
an agent-side research decision.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from rudra.data.schemas.ohlcv import OHLCVRecord
from rudra.execution.models import AccountState, Position


@dataclass(frozen=True)
class MarketObservation:
    """One step's observation: latest bar, a raw window, account, positions."""

    timestamp: datetime
    latest: OHLCVRecord
    window: tuple[OHLCVRecord, ...] = ()
    account: AccountState = field(default_factory=AccountState)
    open_positions: tuple[Position, ...] = ()

    def as_feature_vector(self) -> np.ndarray:
        """Flattened raw OHLCV window (float32). Shape-preserving plumbing,
        not feature engineering: values are the raw fields in order."""
        rows = list(self.window) or [self.latest]
        feats: list[float] = []
        for r in rows:
            feats.extend([r.open, r.high, r.low, r.close, r.volume])
        feats.extend([self.account.cash, self.account.equity, float(len(self.open_positions))])
        return np.asarray(feats, dtype=np.float32)

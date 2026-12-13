"""Genesis 3a experiment agents — ENVIRONMENT VALIDATION ONLY.

Neither agent below is a learner, a strategy, or evidence of intelligence:
``ScriptedValidationAgent`` follows a fixed step script; ``SeededRandomAgent``
samples actions from a seeded RNG. Random-action outcomes must never be
reported as training or learned behaviour.
"""

from __future__ import annotations

import random
from decimal import Decimal
from typing import Any

from rudra.genesis.models import ActionType, GenesisAction

AGENT_VERSION = "3a-validation-v1"


class ScriptedValidationAgent:
    """Fixed action script (step-indexed; uses only ids/entry prices from info)."""

    kind = "scripted-validation"
    version = AGENT_VERSION

    def __init__(self) -> None:
        self.counter = 0

    def act(self, info: dict[str, Any]) -> GenesisAction:
        self.counter += 1
        positions = info.get("positions") or []

        def find(symbol: str) -> dict[str, Any] | None:
            return next((p for p in positions if p["instrument"] == symbol), None)

        n = self.counter
        if n == 1:
            return GenesisAction(type=ActionType.BUY, instrument="XAUUSD", quantity=Decimal("1"))
        if n == 2 and (p := find("XAUUSD")):
            entry = Decimal(p["entry_price"])
            return GenesisAction(
                type=ActionType.SET_TP,
                position_id=p["position_id"],
                take_profit=(entry * Decimal("1.05")).quantize(Decimal("0.01")),
            )
        if n == 3 and (p := find("XAUUSD")):
            entry = Decimal(p["entry_price"])
            return GenesisAction(
                type=ActionType.SET_SL,
                position_id=p["position_id"],
                stop_loss=(entry * Decimal("0.98")).quantize(Decimal("0.01")),
            )
        if n == 6 and (p := find("XAUUSD")):
            return GenesisAction(type=ActionType.CLOSE, position_id=p["position_id"])
        if n == 7:
            return GenesisAction(type=ActionType.BUY, instrument="BTCUSD", quantity=Decimal("0.01"))
        if n == 8 and (p := find("BTCUSD")):
            entry = Decimal(p["entry_price"])
            return GenesisAction(
                type=ActionType.SET_SL,
                position_id=p["position_id"],
                stop_loss=(entry * Decimal("0.98")).quantize(Decimal("1")),
            )
        if n == 10 and (p := find("BTCUSD")):
            return GenesisAction(type=ActionType.CLOSE, position_id=p["position_id"])
        if n == 11:
            return GenesisAction(type=ActionType.SELL, instrument="XAUUSD", quantity=Decimal("1"))
        if n == 14 and (p := find("XAUUSD")):
            return GenesisAction(type=ActionType.CLOSE, position_id=p["position_id"])
        return GenesisAction.hold()


class SeededRandomAgent:
    """Seeded random actions — labelled environment validation, NOT training."""

    kind = "seeded-random-validation"
    version = AGENT_VERSION

    def __init__(self, seed: int = 42, symbols: tuple[str, ...] = ("XAUUSD", "BTCUSD")) -> None:
        self._rng = random.Random(seed)
        self.symbols = symbols
        self.seed = seed

    def act(self, info: dict[str, Any]) -> GenesisAction:
        positions = info.get("positions") or []
        roll = self._rng.random()
        if roll < 0.45:
            return GenesisAction.hold()
        if roll < 0.70 or not positions:
            sym = self._rng.choice(self.symbols)
            qty = Decimal("1") if sym == "XAUUSD" else Decimal("0.01")
            atype = ActionType.BUY if self._rng.random() < 0.5 else ActionType.SELL
            return GenesisAction(type=atype, instrument=sym, quantity=qty)
        pos = self._rng.choice(positions)
        entry = Decimal(pos["entry_price"])
        choice = self._rng.random()
        if choice < 0.45:
            return GenesisAction(type=ActionType.CLOSE, position_id=pos["position_id"])
        if choice < 0.6:
            # random SL/TP offsets from entry (mechanics exercise, not a rule)
            mult = Decimal("0.97") if pos["direction"] == "long" else Decimal("1.03")
            if pos.get("stop_loss"):
                return GenesisAction(
                    type=ActionType.MODIFY_SL,
                    position_id=pos["position_id"],
                    stop_loss=(entry * mult).quantize(Decimal("0.01")),
                )
            return GenesisAction(
                type=ActionType.SET_SL,
                position_id=pos["position_id"],
                stop_loss=(entry * mult).quantize(Decimal("0.01")),
            )
        if choice < 0.75:
            mult = Decimal("1.04") if pos["direction"] == "long" else Decimal("0.96")
            if pos.get("take_profit"):
                return GenesisAction(
                    type=ActionType.MODIFY_TP,
                    position_id=pos["position_id"],
                    take_profit=(entry * mult).quantize(Decimal("0.01")),
                )
            return GenesisAction(
                type=ActionType.SET_TP,
                position_id=pos["position_id"],
                take_profit=(entry * mult).quantize(Decimal("0.01")),
            )
        sym = pos["instrument"]
        qty = Decimal("1") if sym == "XAUUSD" else Decimal("0.01")
        atype = ActionType.BUY if self._rng.random() < 0.5 else ActionType.SELL
        return GenesisAction(type=atype, instrument=sym, quantity=qty)

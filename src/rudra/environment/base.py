"""Gymnasium-compatible simulation environment (foundation).

Walks a fixed OHLCV series bar-by-bar. Each ``step`` submits the agent's
requested :class:`TradingAction` through the order manager (risk-validated)
at the current bar's close. Termination: data exhausted. Truncation:
optional ``max_steps``.

PROVISIONAL Gym-action mapping (research placeholder, see ADR-0004):
``0=NO_OP, 1=OPEN long size=1, 2=OPEN short size=1, 3=CLOSE oldest open
position``. This maps mechanics only; it is not a strategy and is expected
to be replaced by whatever action representation agent research selects.
Agents may also call :meth:`step_structured` with full ``TradingAction``.
"""

from __future__ import annotations

from typing import Any, ClassVar

import gymnasium as gym
import numpy as np

from rudra.core.config import RiskConfig
from rudra.core.types import Direction, Symbol
from rudra.data.schemas.ohlcv import OHLCVRecord
from rudra.environment.actions import ActionKind, TradingAction
from rudra.environment.observations import MarketObservation
from rudra.environment.rewards import RewardCalculator, pnl_delta_reward
from rudra.execution.models import AccountState, ExecutionResult
from rudra.execution.order_manager import OrderManager
from rudra.execution.position_manager import PositionManager
from rudra.execution.risk.engine import RiskEngine

PROVISIONAL_ACTION_MEANINGS = {0: "no_op", 1: "open_long", 2: "open_short", 3: "close_oldest"}


class RudraEnv(gym.Env):
    """Simulation-only environment over an in-memory OHLCV series."""

    metadata: ClassVar[dict[str, list[str]]] = {"render_modes": []}  # type: ignore[misc]

    def __init__(
        self,
        records: list[OHLCVRecord],
        *,
        window_size: int = 8,
        max_steps: int | None = None,
        risk: RiskConfig | None = None,
        reward_fn: Any = None,
        initial_cash: float = 100_000.0,
    ) -> None:
        super().__init__()
        if len(records) < 2:
            raise ValueError("RudraEnv needs at least 2 records")
        self._records = records
        self._window_size = window_size
        self._max_steps = max_steps
        self._risk_config = risk or RiskConfig()
        self._reward = RewardCalculator(reward_fn or pnl_delta_reward)
        self._initial_cash = initial_cash
        self._symbol: Symbol = records[0].symbol
        obs_dim = window_size * 5 + 3
        self.observation_space = gym.spaces.Box(
            low=-np.inf, high=np.inf, shape=(obs_dim,), dtype=np.float32
        )
        self.action_space = gym.spaces.Discrete(4)
        self._idx = 0
        self._positions = PositionManager()
        self._orders = OrderManager(RiskEngine(self._risk_config), self._positions)
        self._account = AccountState(cash=initial_cash, equity=initial_cash)
        self._steps = 0
        self._last_unrealized = 0.0
        self._last_realized = 0.0

    # -- Gymnasium API ----------------------------------------------------
    def reset(
        self, *, seed: int | None = None, options: dict[str, Any] | None = None
    ) -> tuple[np.ndarray, dict[str, Any]]:
        super().reset(seed=seed)
        self._idx = 0
        self._steps = 0
        self._positions = PositionManager()
        self._orders = OrderManager(RiskEngine(self._risk_config), self._positions)
        self._account = AccountState(cash=self._initial_cash, equity=self._initial_cash)
        self._last_unrealized = 0.0
        self._last_realized = 0.0
        obs = self._observation()
        return obs.as_feature_vector(), {"info": self._info()}

    def step(self, action: int) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
        structured = self._decode(int(action))
        return self.step_structured(structured)

    def step_structured(
        self, action: TradingAction
    ) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
        """Step with a full structured action (preferred agent path)."""
        record = self._records[self._idx]
        realized_before = self._account.realized_pnl
        result = self._apply(action, record)
        if result is not None and result.accepted and result.realized_pnl:
            self._account.apply_close(result.realized_pnl)
        # mark open positions to this bar
        unrealized = 0.0
        for p in self._positions.open_positions():
            unrealized += p.update_with_price(record.close, record)
        self._account.equity = self._account.cash + unrealized
        reward = self._reward(
            self._account.realized_pnl - realized_before,
            unrealized - self._last_unrealized,
        )
        self._last_unrealized = unrealized
        self._last_realized = self._account.realized_pnl
        self._idx += 1
        self._steps += 1
        terminated = self._idx >= len(self._records)
        truncated = (
            self._max_steps is not None and self._steps >= self._max_steps and not terminated
        )
        obs = self._observation() if not terminated else self._observation(at_end=True)
        info = self._info()
        info["execution"] = result.reason if result else "no_op"
        info["execution_accepted"] = bool(result and result.accepted)
        return obs.as_feature_vector(), float(reward), terminated, truncated, info

    # -- internals ---------------------------------------------------------
    def _decode(self, action: int) -> TradingAction:
        if action == 0:
            return TradingAction.no_op()
        if action == 1:
            return TradingAction(
                kind=ActionKind.OPEN, symbol=self._symbol, direction=Direction.LONG, size=1.0
            )
        if action == 2:
            return TradingAction(
                kind=ActionKind.OPEN, symbol=self._symbol, direction=Direction.SHORT, size=1.0
            )
        if action == 3:
            open_pos = self._positions.open_positions()
            if open_pos:
                return TradingAction(
                    kind=ActionKind.CLOSE, position_id=str(open_pos[0].position_id)
                )
            return TradingAction.no_op()
        raise ValueError(f"invalid discrete action {action}")

    def _apply(self, action: TradingAction, record: OHLCVRecord) -> ExecutionResult | None:
        if action.kind is ActionKind.NO_OP:
            return None
        if action.kind is ActionKind.OPEN:
            assert action.symbol is not None and action.direction is not None
            return self._orders.submit_open(
                symbol=action.symbol,
                direction=action.direction,
                size=action.size,
                reference_price=record.close,
                stop_loss=action.stop_loss,
                take_profit=action.take_profit,
            )
        if action.kind is ActionKind.CLOSE:
            assert action.position_id is not None
            return self._orders.submit_close(action.position_id, record.close)
        return None

    def _observation(self, *, at_end: bool = False) -> MarketObservation:
        idx = min(self._idx, len(self._records) - 1)
        latest = self._records[idx]
        start = max(0, idx - self._window_size + 1)
        window = tuple(self._records[start : idx + 1])
        # pad at episode start by repeating earliest bar (shape stability)
        while len(window) < self._window_size:
            window = (window[0], *window)
        return MarketObservation(
            timestamp=latest.timestamp,
            latest=latest,
            window=window,
            account=AccountState(
                cash=self._account.cash,
                equity=self._account.equity,
                realized_pnl=self._account.realized_pnl,
            ),
            open_positions=tuple(self._positions.open_positions()),
        )

    def _info(self) -> dict[str, Any]:
        return {
            "step": self._steps,
            "index": self._idx,
            "open_positions": len(self._positions.open_positions()),
            "account": {
                "cash": self._account.cash,
                "equity": self._account.equity,
                "realized_pnl": self._account.realized_pnl,
            },
            "env": "rudra-simulation-v0",
        }

    @property
    def positions(self) -> PositionManager:
        return self._positions

    @property
    def account(self) -> AccountState:
        return self._account

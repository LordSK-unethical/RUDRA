"""GenesisEnv — Gymnasium trading simulation environment (Genesis v1).

Event sequence per step (conservative, documented in EXECUTION_MODEL.md):
present observation for bar t → receive action → validate → (market
orders execute at bar t+1 open; SL/TP-management applies immediately) →
advance clock → SL/TP scan on the new bar → mark to close → recorder →
next observation. No future bar is ever in an observation, and no order
executes at a price known only after submission (next-bar convention).

The structured external contract is ``GenesisAction``; the Gymnasium
``Dict`` action space is a translator over the same mechanics.
"""

from __future__ import annotations

import dataclasses
from decimal import Decimal
from typing import Any, ClassVar

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from rudra.core.exceptions import PositionError
from rudra.core.types import Direction
from rudra.genesis.accounting import AccountLedger
from rudra.genesis.config import D, EpisodeEndPolicy, GenesisConfig
from rudra.genesis.evaluation import evaluate_episode
from rudra.genesis.execution import ExecutionEngine
from rudra.genesis.market_data import MarketClock, MarketDataset
from rudra.genesis.models import (
    ActionOutcome,
    ActionType,
    ClosingReason,
    ExecutionRecord,
    GenesisAction,
    GenesisPosition,
)
from rudra.genesis.recording import EpisodeRecorder
from rudra.genesis.rewards import RewardAdapter, ZeroReward
from rudra.genesis.risk import GenesisRiskEngine

ACTION_ORDER = [
    ActionType.HOLD,
    ActionType.BUY,
    ActionType.SELL,
    ActionType.CLOSE,
    ActionType.SET_SL,
    ActionType.MODIFY_SL,
    ActionType.REMOVE_SL,
    ActionType.SET_TP,
    ActionType.MODIFY_TP,
    ActionType.REMOVE_TP,
]
_MARKET_ORDER_TYPES = {ActionType.BUY, ActionType.SELL, ActionType.CLOSE}


class GenesisEnv(gym.Env):
    """Single-instrument, multi-position, simulation-only environment."""

    metadata: ClassVar[dict[str, list[str]]] = {"render_modes": ["human"]}  # type: ignore[misc]

    def __init__(
        self,
        dataset: MarketDataset,
        config: GenesisConfig | None = None,
        *,
        reward_adapter: RewardAdapter | None = None,
        agent_id: str = "unknown",
    ) -> None:
        super().__init__()
        self.config = config or GenesisConfig(instrument=dataset.instrument)
        self.dataset = (
            dataset.slice_range(self.config.start, self.config.end)
            if (self.config.start or self.config.end)
            else dataset
        )
        if self.dataset.instrument != self.config.instrument:
            raise ValueError(
                f"instrument mismatch: dataset={self.dataset.instrument} config={self.config.instrument}"
            )
        if len(self.dataset) < 2:
            raise ValueError("GenesisEnv needs at least 2 bars")
        self._reward_adapter = reward_adapter or ZeroReward()
        self._agent_id = agent_id
        w = self.config.window_size
        self.observation_space = spaces.Dict(
            {
                "market": spaces.Box(-np.inf, np.inf, shape=(w, 5), dtype=np.float32),
                "account": spaces.Box(-np.inf, np.inf, shape=(10,), dtype=np.float32),
                "positions": spaces.Box(
                    -np.inf, np.inf, shape=(self.config.max_position_slots, 8), dtype=np.float32
                ),
                "env": spaces.Box(-np.inf, np.inf, shape=(4,), dtype=np.float32),
            }
        )
        self.action_space = spaces.Dict(
            {
                "type": spaces.Discrete(len(ACTION_ORDER)),
                "quantity": spaces.Box(
                    0.0, float(self.config.max_order_quantity), shape=(1,), dtype=np.float32
                ),
                "position_slot": spaces.Discrete(self.config.max_position_slots + 1),
                "stop_loss": spaces.Box(0.0, np.inf, shape=(1,), dtype=np.float32),
                "take_profit": spaces.Box(0.0, np.inf, shape=(1,), dtype=np.float32),
            }
        )
        self._clock = MarketClock(self.dataset)
        self._reset_state(seed=0)

    # -- state init ------------------------------------------------------------
    def _reset_state(self, seed: int) -> None:
        self._clock.reset()
        self._account = AccountLedger(
            initial_cash=self.config.initial_cash, leverage=self.config.leverage
        )
        self._risk = GenesisRiskEngine(self.config, self._account)
        self._execution = ExecutionEngine(self.config, self._account)
        self._positions: list[GenesisPosition] = []
        self._step_count = 0
        self._peak_equity = self.config.initial_cash
        self._equity_curve: list[Decimal] = [self.config.initial_cash]
        self._exposure_curve: list[Decimal] = [Decimal("0")]
        self._margin_util_curve: list[Decimal] = [Decimal("0")]
        self._terminated = False
        self._truncated = False
        self._account_stopped = False
        self._seed = seed
        self._recorder = EpisodeRecorder(agent_id=self._agent_id, seed=seed)
        self._recorder.record(
            "episode_start",
            {
                "dataset": {
                    k: (v.isoformat() if hasattr(v, "isoformat") else v)
                    for k, v in self.dataset.metadata.__dict__.items()
                },
                "config": {k: str(v) for k, v in self.config.model_dump().items()},
                "instrument": self.config.instrument,
                "reward_adapter": self._reward_adapter.name,
            },
            at=self._clock.timestamp,
        )

    # -- Gymnasium API ------------------------------------------------------------
    def reset(
        self, *, seed: int | None = None, options: dict[str, Any] | None = None
    ) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
        super().reset(seed=seed)
        self._reset_state(seed=seed or 0)
        return self._observation(), self._info(executions=[])

    def render(self) -> str:
        acc = self._account.snapshot(self._positions)
        return (
            f"Genesis step={self._step_count} ts={self._clock.timestamp} "
            f"balance={acc['balance']} equity={acc['equity']} "
            f"open={acc['open_position_count']}"
        )

    def close(self) -> None:
        return None

    def step(self, action: Any) -> tuple[dict[str, np.ndarray], float, bool, bool, dict[str, Any]]:
        """Step with a ``GenesisAction`` or a Gymnasium Dict action."""
        if isinstance(action, dict):
            action = self.translate_gym_action(action)
        return self.step_structured(action)

    def step_structured(
        self, action: GenesisAction
    ) -> tuple[dict[str, np.ndarray], float, bool, bool, dict[str, Any]]:
        if self._terminated or self._truncated:
            return (
                self._observation(),
                0.0,
                self._terminated,
                self._truncated,
                self._info(executions=[], extra={"already_ended": True}),
            )
        bar = self._clock.current
        # canonical per-episode action id (deterministic info/replay; the
        # agent-supplied id is superseded at submission, documented)
        stamped = dataclasses.replace(
            action,
            sim_timestamp=bar.timestamp,
            action_id=f"act_{self._step_count:06d}",
        )
        equity_before = self._account.equity(self._positions)
        realized_before = self._account.realized_pnl
        accepted, reason = self._validate(stamped)
        self._recorder.record(
            "action",
            {
                "action": stamped.to_dict(),
                "accepted": accepted,
                "reason": reason,
                "observation_step": self._step_count,
            },
            at=bar.timestamp,
        )
        executions = []
        outcome_reason = reason
        stopped = False

        if not accepted:
            rec = self._execution.reject(stamped, bar=bar, step=self._clock.index, reason=reason)
            executions.append(rec)
            self._record_execution(rec)
        elif stamped.type is ActionType.HOLD:
            pass
        elif stamped.type in _MARKET_ORDER_TYPES:
            executions.extend(self._execute_market_order(stamped))
        else:
            # SL/TP management: immediate, no price execution
            self._apply_management(stamped)
            self._recorder.record(
                "position",
                {
                    "action": stamped.type.value,
                    "position_id": stamped.position_id,
                    "stop_loss": str(stamped.stop_loss) if stamped.stop_loss else None,
                    "take_profit": str(stamped.take_profit) if stamped.take_profit else None,
                },
                at=bar.timestamp,
            )

        # Advance one bar for HOLD / management / rejected actions (accepted
        # market orders already advanced inside _execute_market_order).
        if stamped.type not in _MARKET_ORDER_TYPES or not accepted:
            nxt = self._clock.advance()
            if nxt is not None:
                executions.extend(
                    self._execution.scan_bar(self._positions, bar=nxt, step=self._clock.index)
                )
                for rec in executions:
                    self._record_execution(rec)
                self._mark_all(nxt)
            else:
                executions.extend(self._finish_episode(reason="data_exhausted"))

        self._step_count += 1
        # equity / safety tracking
        equity_now = self._account.equity(self._positions)
        self._peak_equity = max(self._peak_equity, equity_now)
        self._equity_curve.append(equity_now)
        exposure = self._account.gross_exposure(self._positions)
        self._exposure_curve.append(exposure)
        used = self._account.used_margin(self._positions)
        self._margin_util_curve.append(used / equity_now if equity_now > 0 else Decimal("0"))
        self._recorder.record(
            "account",
            {"snapshot": self._account.snapshot(self._positions), "step": self._step_count},
            at=self._clock.timestamp,
        )
        if not self._terminated and not self._truncated:
            if equity_now <= 0:
                stopped = True
                self._account_stopped = True
                executions.extend(
                    self._close_all(self._clock.current, ClosingReason.INSOLVENCY, "insolvency")
                )
                self._terminated = True
            elif self._risk.check_drawdown_stop(self._positions, self._peak_equity):
                stopped = True
                self._account_stopped = True
                executions.extend(
                    self._close_all(self._clock.current, ClosingReason.RISK_STOP, "risk_stop")
                )
                self._terminated = True
            elif self.config.max_steps is not None and self._step_count >= self.config.max_steps:
                self._truncated = True
                executions.extend(self._finish_episode(reason="max_steps"))

        reward = float(
            self._reward_adapter.reward(
                equity_delta=self._account.equity(self._positions) - equity_before,
                realized_delta=self._account.realized_pnl - realized_before,
            )
        )
        self._recorder.record(
            "reward",
            {"reward": reward, "adapter": self._reward_adapter.name, "step": self._step_count},
            at=self._clock.timestamp,
        )
        if self._terminated or self._truncated:
            self._recorder.record(
                "episode_end",
                {
                    "terminated": self._terminated,
                    "truncated": self._truncated,
                    "account_stopped": self._account_stopped,
                    "summary": self.episode_summary(),
                },
                at=self._clock.timestamp,
            )
        info = self._info(
            executions=[r.to_dict() for r in executions],
            extra={
                "action_outcome": ActionOutcome(accepted, outcome_reason).reason,
                "reward_adapter": self._reward_adapter.name,
                "account_stopped": stopped or self._account_stopped,
            },
        )
        return self._observation(), reward, self._terminated, self._truncated, info

    # -- internals -------------------------------------------------------------
    def _find(self, position_id: str | None) -> GenesisPosition | None:
        return next((p for p in self._positions if p.position_id == position_id), None)

    def _validate(self, action: GenesisAction) -> tuple[bool, str]:
        t = action.type
        if t is ActionType.HOLD:
            return True, "accepted"
        if action.instrument is not None and action.instrument != self.config.instrument:
            return False, f"instrument mismatch: {action.instrument}"
        if t in (ActionType.BUY, ActionType.SELL):
            if action.instrument is None:
                return False, "instrument required"
            verdict = self._risk.check_open(
                action, positions=self._positions, reference_price=D(self._clock.current.close)
            )
            if action.stop_loss is not None or action.take_profit is not None:
                # side-check against current close as reference (final check at execution)
                direction = Direction.LONG if t is ActionType.BUY else Direction.SHORT
                ref = D(self._clock.current.close)
                if action.stop_loss is not None:
                    if direction is Direction.LONG and action.stop_loss >= ref:
                        return False, "long stop_loss must be below reference price"
                    if direction is Direction.SHORT and action.stop_loss <= ref:
                        return False, "short stop_loss must be above reference price"
                if action.take_profit is not None:
                    if direction is Direction.LONG and action.take_profit <= ref:
                        return False, "long take_profit must be above reference price"
                    if direction is Direction.SHORT and action.take_profit >= ref:
                        return False, "short take_profit must be below reference price"
            return verdict.accepted, verdict.reason
        # position-targeted actions
        pos = self._find(action.position_id)
        if pos is None:
            return False, f"unknown position_id {action.position_id}"
        if not pos.is_open:
            return False, f"position {pos.position_id} is closed"
        if t is ActionType.CLOSE:
            if action.quantity is not None and action.quantity > pos.remaining_quantity:
                return False, "close quantity exceeds remaining quantity"
            return True, "accepted"
        if t in (ActionType.REMOVE_SL, ActionType.REMOVE_TP):
            if not self.config.allow_remove_sl_tp:
                return False, "SL/TP removal disabled by configuration"
            if t is ActionType.REMOVE_SL and pos.stop_loss is None:
                return False, "no stop_loss to remove"
            if t is ActionType.REMOVE_TP and pos.take_profit is None:
                return False, "no take_profit to remove"
            return True, "accepted"
        if t in (ActionType.SET_SL, ActionType.MODIFY_SL):
            if t is ActionType.SET_SL and pos.stop_loss is not None:
                return False, "stop_loss already set (use MODIFY_SL)"
            if t is ActionType.MODIFY_SL and pos.stop_loss is None:
                return False, "no stop_loss to modify (use SET_SL)"
            assert action.stop_loss is not None
            if pos.direction is Direction.LONG and action.stop_loss >= pos.entry_price:
                return False, "long stop_loss must be below entry price"
            if pos.direction is Direction.SHORT and action.stop_loss <= pos.entry_price:
                return False, "short stop_loss must be above entry price"
            return True, "accepted"
        if t in (ActionType.SET_TP, ActionType.MODIFY_TP):
            if t is ActionType.SET_TP and pos.take_profit is not None:
                return False, "take_profit already set (use MODIFY_TP)"
            if t is ActionType.MODIFY_TP and pos.take_profit is None:
                return False, "no take_profit to modify (use SET_TP)"
            assert action.take_profit is not None
            if pos.direction is Direction.LONG and action.take_profit <= pos.entry_price:
                return False, "long take_profit must be above entry price"
            if pos.direction is Direction.SHORT and action.take_profit >= pos.entry_price:
                return False, "short take_profit must be below entry price"
            return True, "accepted"
        return False, f"unsupported action {t}"

    def _execute_market_order(self, action: GenesisAction) -> list[ExecutionRecord]:
        nxt = self._clock.advance()
        bar = self._clock.current
        if nxt is None:
            rec = self._execution.reject(
                action,
                bar=bar,
                step=self._clock.index,
                reason="no next bar available for execution (episode end)",
            )
            self._record_execution(rec)
            recs = [rec]
            recs.extend(self._finish_episode(reason="data_exhausted"))
            return recs
        records: list[ExecutionRecord] = []
        try:
            if action.type in (ActionType.BUY, ActionType.SELL):
                pos, rec = self._execution.execute_open(action, bar=nxt, step=self._clock.index)
                self._positions.append(pos)
                records.append(rec)
                self._recorder.record(
                    "position",
                    {"event": "opened", "position": pos.snapshot(self._clock.index)},
                    at=nxt.timestamp,
                )
            else:  # CLOSE
                cpos = self._find(action.position_id)
                assert cpos is not None
                _, rec = self._execution.execute_close(
                    action, cpos, bar=nxt, step=self._clock.index
                )
                records.append(rec)
        except PositionError as exc:
            rec = self._execution.reject(action, bar=nxt, step=self._clock.index, reason=str(exc))
            records.append(rec)
        for rec in records:
            self._record_execution(rec)
        # SL/TP scan on the execution bar, then mark survivors to its close
        sltp = self._execution.scan_bar(self._positions, bar=nxt, step=self._clock.index)
        for rec in sltp:
            self._record_execution(rec)
        records.extend(sltp)
        self._mark_all(nxt)
        return records

    def _apply_management(self, action: GenesisAction) -> None:
        pos = self._find(action.position_id)
        assert pos is not None
        t = action.type
        if t in (ActionType.SET_SL, ActionType.MODIFY_SL):
            pos.set_sl(action.stop_loss)  # type: ignore[arg-type]
        elif t is ActionType.REMOVE_SL:
            pos.stop_loss = None
            pos.history.append({"event": "sl_removed"})
        elif t in (ActionType.SET_TP, ActionType.MODIFY_TP):
            pos.set_tp(action.take_profit)  # type: ignore[arg-type]
        elif t is ActionType.REMOVE_TP:
            pos.take_profit = None
            pos.history.append({"event": "tp_removed"})

    def _mark_all(self, bar: Any) -> None:
        for p in self._positions:
            if p.is_open:
                p.update_mark(D(bar.close), D(bar.high), D(bar.low))

    def _close_all(self, bar: Any, reason: ClosingReason, _label: str) -> list[ExecutionRecord]:
        records: list[ExecutionRecord] = []
        for p in list(self._positions):
            if not p.is_open:
                continue
            synth = GenesisAction(
                type=ActionType.CLOSE,
                position_id=p.position_id,
                action_id=f"act_sys_{p.position_id}_{self._clock.index}",
            )
            _, rec = self._execution.execute_close(
                synth,
                p,
                bar=bar,
                step=self._clock.index,
                reason=reason,
                base_price=D(bar.close),
            )
            self._record_execution(rec)
            records.append(rec)
        return records

    def _finish_episode(self, reason: str) -> list[ExecutionRecord]:
        records: list[ExecutionRecord] = []
        if self.config.episode_end_policy is EpisodeEndPolicy.CLOSE_AT_FINAL:
            records.extend(self._close_all(self._clock.current, ClosingReason.EPISODE_END, reason))
        else:
            self._mark_all(self._clock.current)
        if reason == "data_exhausted":
            self._terminated = True
        return records

    def _record_execution(self, rec: Any) -> None:
        self._recorder.record("execution", rec.to_dict(), at=rec.timestamp)

    # -- observations / info -----------------------------------------------------
    def _observation(self) -> dict[str, np.ndarray]:
        win = self.dataset.window_upto(self._clock.index, self.config.window_size)
        market = np.array(
            [[r.open, r.high, r.low, r.close, r.volume] for r in win], dtype=np.float32
        )
        acc = self._account.snapshot(self._positions)
        account = np.array(
            [
                float(acc["initial_balance"]),
                float(acc["balance"]),
                float(acc["equity"]),
                float(acc["available_margin"]),
                float(acc["used_margin"]),
                float(acc["realized_pnl_gross"]),
                float(acc["unrealized_pnl"]),
                float(acc["transaction_costs"]),
                float(acc["gross_exposure"]),
                float(acc["open_position_count"]),
            ],
            dtype=np.float32,
        )
        slots = np.zeros((self.config.max_position_slots, 8), dtype=np.float32)
        open_pos = [p for p in self._positions if p.is_open]
        for i, p in enumerate(open_pos[: self.config.max_position_slots]):
            slots[i] = [
                1.0,
                1.0 if p.direction is Direction.LONG else -1.0,
                float(p.entry_price),
                float(p.mark_price),
                float(p.remaining_quantity),
                float(p.stop_loss) if p.stop_loss is not None else 0.0,
                float(p.take_profit) if p.take_profit is not None else 0.0,
                float(p.unrealized_pnl),
            ]
        env_vec = np.array(
            [
                float(self._step_count),
                float(self._clock.progress),
                float(self._clock.remaining),
                1.0 if self._clock.is_last else 0.0,
            ],
            dtype=np.float32,
        )
        return {"market": market, "account": account, "positions": slots, "env": env_vec}

    def _info(self, executions: list[Any], extra: dict[str, Any] | None = None) -> dict[str, Any]:
        info: dict[str, Any] = {
            "account": self._account.snapshot(self._positions),
            "positions": [p.snapshot(self._clock.index) for p in self._positions if p.is_open],
            "closed_positions": [
                p.snapshot(self._clock.index) for p in self._positions if not p.is_open
            ],
            "executions": executions,
            "timestamp": self._clock.timestamp.isoformat(),
            "step": self._step_count,
            "bar_index": self._clock.index,
            "remaining_bars": self._clock.remaining,
            "terminated": self._terminated,
            "truncated": self._truncated,
            "account_stopped": self._account_stopped,
            "permissions": {"live_trading": False, "simulation_only": True},
        }
        if extra:
            info.update(extra)
        return info

    # -- Gym translator -------------------------------------------------------------
    def translate_gym_action(self, gym_action: dict[str, Any]) -> GenesisAction:
        """Gym Dict action → GenesisAction. ``position_slot`` is 1-based over
        open positions in creation order (0 = none). Quantity 0 on CLOSE
        means full close."""
        atype = ACTION_ORDER[int(np.asarray(gym_action["type"]).item())]
        qty_raw = float(np.asarray(gym_action["quantity"]).reshape(-1)[0])
        slot = int(np.asarray(gym_action["position_slot"]).item())
        sl_raw = float(np.asarray(gym_action["stop_loss"]).reshape(-1)[0])
        tp_raw = float(np.asarray(gym_action["take_profit"]).reshape(-1)[0])
        position_id: str | None = None
        if slot > 0:
            open_pos = [p for p in self._positions if p.is_open]
            if slot <= len(open_pos):
                position_id = open_pos[slot - 1].position_id
        if position_id is None and atype not in (ActionType.HOLD, ActionType.BUY, ActionType.SELL):
            # invalid/absent slot -> env records a rejection (never crashes)
            position_id = "__invalid_slot__"
        kwargs: dict[str, Any] = {
            "type": atype,
            "instrument": self.config.instrument
            if atype in (ActionType.BUY, ActionType.SELL)
            else None,
            "position_id": position_id,
            "stop_loss": D(str(sl_raw)) if sl_raw > 0 else None,
            "take_profit": D(str(tp_raw)) if tp_raw > 0 else None,
        }
        if atype in (ActionType.BUY, ActionType.SELL):
            kwargs["quantity"] = D(str(qty_raw)) if qty_raw > 0 else Decimal("0.000000001")
        elif atype is ActionType.CLOSE and qty_raw > 0:
            kwargs["quantity"] = D(str(qty_raw))
        return GenesisAction(**kwargs)

    # -- summaries / accessors --------------------------------------------------------
    @property
    def recorder(self) -> EpisodeRecorder:
        return self._recorder

    @property
    def positions(self) -> list[GenesisPosition]:
        return list(self._positions)

    @property
    def clock(self) -> MarketClock:
        return self._clock

    def episode_summary(self) -> dict[str, Any]:
        metrics = evaluate_episode(
            self._positions,
            self._equity_curve,
            exposure_curve=self._exposure_curve,
            margin_utilisation_curve=self._margin_util_curve,
            final_equity=self._account.equity(self._positions),
            initial_cash=self.config.initial_cash,
        )
        return {
            "episode_id": self._recorder.episode_id,
            "agent_id": self._agent_id,
            "steps": self._step_count,
            "bars": len(self.dataset),
            "account": self._account.snapshot(self._positions),
            "metrics": metrics,
            "recorder": self._recorder.summary(),
            "terminated": self._terminated,
            "truncated": self._truncated,
            "account_stopped": self._account_stopped,
        }

"""Multi-instrument Genesis environment (Genesis 3a).

One shared USD account/ledger/risk/recorder; per-instrument market data,
clocks, execution engines (own spread/slippage/fees) and risk checks.
The shared clock advances over the union of instrument timestamps: an
instrument only moves when it legitimately has a new bar — no fabricated
candles during closures, and each instrument's observation window ends
at its latest legitimately available bar (staleness reported in info).
Pending market orders execute at that instrument's next bar after
submission (next-bar convention per instrument). Positions in different
instruments coexist; opposite positions in the same instrument are
rejected (no hedging), exactly as in single-instrument Genesis.
"""

from __future__ import annotations

import bisect
import dataclasses
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, ClassVar

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from rudra.core.exceptions import PositionError
from rudra.core.types import Direction
from rudra.data.schemas.ohlcv import OHLCVRecord
from rudra.genesis.accounting import AccountLedger
from rudra.genesis.config import D, EpisodeEndPolicy, GenesisConfig
from rudra.genesis.evaluation import evaluate_episode
from rudra.genesis.execution import ExecutionEngine
from rudra.genesis.instrument_specs import InstrumentSpec
from rudra.genesis.market_data import MarketDataset
from rudra.genesis.models import (
    ActionType,
    ClosingReason,
    ExecutionRecord,
    GenesisAction,
    GenesisPosition,
)
from rudra.genesis.recording import EpisodeRecorder
from rudra.genesis.rewards import RewardAdapter, ZeroReward
from rudra.genesis.risk import GenesisRiskEngine

_MARKET = {ActionType.BUY, ActionType.SELL, ActionType.CLOSE}


@dataclass
class MultiGenesisConfig:
    instrument_configs: dict[str, GenesisConfig]
    initial_cash: Decimal = Decimal("10000")
    leverage: Decimal = Decimal("1")
    window_size: int = 8
    max_position_slots: int = 32
    max_steps: int | None = None
    episode_end_policy: EpisodeEndPolicy = EpisodeEndPolicy.CLOSE_AT_FINAL
    max_drawdown_fraction: Decimal | None = None

    @property
    def symbols(self) -> list[str]:
        return sorted(self.instrument_configs)


@dataclass
class _Runtime:
    symbol: str
    dataset: MarketDataset
    config: GenesisConfig
    execution: ExecutionEngine
    risk: GenesisRiskEngine
    timestamps: list[datetime] = field(default_factory=list)
    idx: int = -1

    @property
    def latest(self) -> OHLCVRecord | None:
        return self.dataset.at(self.idx) if self.idx >= 0 else None


def build_multi_config(
    specs: dict[str, InstrumentSpec],
    *,
    initial_cash: Decimal = Decimal("10000"),
    leverage: Decimal = Decimal("1"),
    window_size: int = 8,
    max_position_slots: int = 32,
    max_open_positions: int = 16,
    max_position_size: Decimal = Decimal("100000"),
    max_order_quantity: Decimal = Decimal("100000"),
    max_gross_exposure: Decimal = Decimal("10000000"),
    max_steps: int | None = None,
    fee_bps: Decimal = Decimal("5"),
) -> MultiGenesisConfig:
    """Per-instrument GenesisConfigs from specs (assumptions labelled)."""
    from rudra.genesis.config import FeeKind

    cfgs: dict[str, GenesisConfig] = {}
    for sym, spec in specs.items():
        cfgs[sym] = GenesisConfig(
            instrument=sym,
            initial_cash=initial_cash,
            window_size=window_size,
            max_position_slots=max_position_slots,
            max_steps=max_steps,
            spread_bps=spec.spread_bps_assumption,
            slippage_bps=spec.slippage_bps_assumption,
            fee_kind=FeeKind.PROPORTIONAL_BPS,
            fee_bps=fee_bps,
            leverage=leverage,
            max_position_size=max_position_size,
            max_order_quantity=max_order_quantity,
            max_open_positions=max_open_positions,
            max_gross_exposure=max_gross_exposure,
        )
    return MultiGenesisConfig(
        instrument_configs=cfgs,
        initial_cash=initial_cash,
        leverage=leverage,
        window_size=window_size,
        max_position_slots=max_position_slots,
        max_steps=max_steps,
    )


class MultiGenesisEnv(gym.Env):
    """Shared-account multi-instrument Genesis environment."""

    metadata: ClassVar[dict[str, list[str]]] = {"render_modes": ["human"]}  # type: ignore[misc]

    def __init__(
        self,
        datasets: dict[str, MarketDataset],
        config: MultiGenesisConfig,
        *,
        reward_adapter: RewardAdapter | None = None,
        agent_id: str = "unknown",
    ) -> None:
        super().__init__()
        if set(datasets) != set(config.instrument_configs):
            raise ValueError("dataset symbols must match config instruments")
        if len(datasets) < 2:
            raise ValueError("MultiGenesisEnv needs >= 2 instruments (use GenesisEnv for one)")
        self.config = config
        self.datasets = datasets
        self._reward_adapter = reward_adapter or ZeroReward()
        self._agent_id = agent_id
        self.symbols = config.symbols
        w = config.window_size
        obs: dict[str, spaces.Space[Any]] = {
            f"market_{s}": spaces.Box(-np.inf, np.inf, shape=(w, 5), dtype=np.float32)
            for s in self.symbols
        }
        obs["account"] = spaces.Box(-np.inf, np.inf, shape=(10,), dtype=np.float32)
        obs["positions"] = spaces.Box(
            -np.inf, np.inf, shape=(config.max_position_slots, 9), dtype=np.float32
        )
        obs["env"] = spaces.Box(-np.inf, np.inf, shape=(4 + len(self.symbols),), dtype=np.float32)
        self.observation_space = spaces.Dict(obs)
        self.action_space = spaces.Dict(
            {
                "type": spaces.Discrete(10),
                "instrument": spaces.Discrete(len(self.symbols)),
                "quantity": spaces.Box(0.0, float("inf"), shape=(1,), dtype=np.float32),
                "position_slot": spaces.Discrete(config.max_position_slots + 1),
                "stop_loss": spaces.Box(0.0, np.inf, shape=(1,), dtype=np.float32),
                "take_profit": spaces.Box(0.0, np.inf, shape=(1,), dtype=np.float32),
            }
        )
        self._master: list[datetime] = sorted(
            {t for ds in datasets.values() for t in (r.timestamp for r in ds.records)}
        )
        self._reset_state(seed=0)

    # -- state -------------------------------------------------------------------
    def _reset_state(self, seed: int) -> None:
        self._account = AccountLedger(
            initial_cash=self.config.initial_cash, leverage=self.config.leverage
        )
        self._runtimes: dict[str, _Runtime] = {}
        for sym in self.symbols:
            cfg = self.config.instrument_configs[sym]
            rt = _Runtime(
                symbol=sym,
                dataset=self.datasets[sym],
                config=cfg,
                execution=ExecutionEngine(cfg, self._account, id_prefix=f"{sym}_", instrument=sym),
                risk=GenesisRiskEngine(cfg, self._account),
                timestamps=[r.timestamp for r in self.datasets[sym].records],
            )
            self._runtimes[sym] = rt
        self._master_idx = 0
        self._positions: list[GenesisPosition] = []
        self._pending: GenesisAction | None = None
        self._step_count = 0
        self._peak_equity = self.config.initial_cash
        self._equity_curve: list[Decimal] = [self.config.initial_cash]
        self._exposure_curve: list[Decimal] = [Decimal("0")]
        self._margin_curve: list[Decimal] = [Decimal("0")]
        self._terminated = self._truncated = self._account_stopped = False
        self._seed = seed
        self._recorder = EpisodeRecorder(agent_id=self._agent_id, seed=seed)
        self._recorder.record(
            "episode_start",
            {
                "datasets": {
                    s: {
                        "records": len(self.datasets[s].records),
                        "checksum": self.datasets[s].metadata.checksum_sha256,
                    }
                    for s in self.symbols
                },
                "instruments": self.symbols,
                "initial_cash": str(self.config.initial_cash),
                "reward_adapter": self._reward_adapter.name,
            },
            at=self._master[0],
        )
        self._advance_to(self._master[0], initial=True)

    def _advance_to(self, ts: datetime, *, initial: bool = False) -> dict[str, list[OHLCVRecord]]:
        """Move each instrument to its latest bar ≤ ts. Returns new bars."""
        advanced: dict[str, list[OHLCVRecord]] = {}
        for sym, rt in self._runtimes.items():
            j = bisect.bisect_right(rt.timestamps, ts) - 1
            if j > rt.idx:
                bars = [rt.dataset.at(k) for k in range(rt.idx + 1, j + 1)]
                rt.idx = j
                advanced[sym] = bars
        return advanced

    # -- Gym API -------------------------------------------------------------------
    def reset(
        self, *, seed: int | None = None, options: dict[str, Any] | None = None
    ) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
        super().reset(seed=seed)
        self._reset_state(seed=seed or 0)
        return self._observation(), self._info([])

    def render(self) -> str:
        acc = self._account.snapshot(self._positions)
        return f"MultiGenesis step={self._step_count} equity={acc['equity']} open={acc['open_position_count']}"

    def close(self) -> None:
        return None

    def step(self, action: Any) -> tuple[dict[str, np.ndarray], float, bool, bool, dict[str, Any]]:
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
                self._info([], {"already_ended": True}),
            )
        now = self._master[self._master_idx]
        stamped = dataclasses.replace(
            action, sim_timestamp=now, action_id=f"act_{self._step_count:06d}"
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
            at=now,
        )
        executions: list[ExecutionRecord] = []
        if not accepted:
            ref_bar = self._ref_bar(stamped)
            rec = self._any_execution(stamped).reject(
                stamped, bar=ref_bar, step=self._master_idx, reason=reason
            )
            executions.append(rec)
            self._record_execution(rec)
        elif stamped.type in _MARKET:
            self._pending = stamped
        elif stamped.type is not ActionType.HOLD:
            self._apply_management(stamped)
            self._recorder.record(
                "position",
                {"action": stamped.type.value, "position_id": stamped.position_id},
                at=now,
            )

        # advance shared clock by one union timestamp (unless already last)
        if self._master_idx < len(self._master) - 1:
            self._master_idx += 1
            advanced = self._advance_to(self._master[self._master_idx])
            executions.extend(self._process_advanced(advanced))
        else:
            executions.extend(self._finish_at_end())

        self._step_count += 1
        equity_now = self._account.equity(self._positions)
        self._peak_equity = max(self._peak_equity, equity_now)
        self._equity_curve.append(equity_now)
        self._exposure_curve.append(self._account.gross_exposure(self._positions))
        used = self._account.used_margin(self._positions)
        self._margin_curve.append(used / equity_now if equity_now > 0 else Decimal("0"))
        self._recorder.record(
            "account",
            {"snapshot": self._account.snapshot(self._positions), "step": self._step_count},
            at=self._master[self._master_idx],
        )
        if not self._terminated and not self._truncated:
            limit = self.config.max_drawdown_fraction
            insolvent = equity_now <= 0
            dd_stop = bool(
                limit is not None
                and self._peak_equity > 0
                and (self._peak_equity - equity_now) / self._peak_equity >= limit
            )
            if insolvent or dd_stop:
                self._account_stopped = True
                self._terminated = True
                executions.extend(
                    self._close_all(
                        ClosingReason.INSOLVENCY if insolvent else ClosingReason.RISK_STOP
                    )
                )
            elif self.config.max_steps is not None and self._step_count >= self.config.max_steps:
                self._truncated = True
                executions.extend(self._finish_at_end(set_terminated=False))
        reward = float(
            self._reward_adapter.reward(
                equity_delta=self._account.equity(self._positions) - equity_before,
                realized_delta=self._account.realized_pnl - realized_before,
            )
        )
        self._recorder.record(
            "reward",
            {"reward": reward, "adapter": self._reward_adapter.name, "step": self._step_count},
            at=self._master[self._master_idx],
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
                at=self._master[self._master_idx],
            )
        return (
            self._observation(),
            reward,
            self._terminated,
            self._truncated,
            self._info(
                [r.to_dict() for r in executions],
                {"action_outcome": reason, "account_stopped": self._account_stopped},
            ),
        )

    # -- internals -------------------------------------------------------------------
    def _ref_bar(self, action: GenesisAction) -> OHLCVRecord:
        sym = action.instrument or self._instrument_of(action.position_id) or self.symbols[0]
        rt = self._runtimes[sym]
        return rt.latest or rt.dataset.at(0)

    def _any_execution(self, action: GenesisAction) -> ExecutionEngine:
        sym = action.instrument or self._instrument_of(action.position_id) or self.symbols[0]
        return self._runtimes[sym].execution

    def _instrument_of(self, position_id: str | None) -> str | None:
        p = self._find(position_id or "")
        return p.instrument if p else None

    def _find(self, position_id: str) -> GenesisPosition | None:
        return next((p for p in self._positions if p.position_id == position_id), None)

    def _validate(self, action: GenesisAction) -> tuple[bool, str]:
        t = action.type
        if t is ActionType.HOLD:
            return True, "accepted"
        if t in (ActionType.BUY, ActionType.SELL):
            if action.instrument not in self._runtimes:
                return False, f"unknown instrument {action.instrument}"
            if self._pending is not None and self._pending.instrument == action.instrument:
                return False, "order already pending for instrument (awaiting its next bar)"
            rt = self._runtimes[action.instrument]
            if rt.latest is None:
                return False, "instrument has no available bar yet"
            verdict = rt.risk.check_open(
                action, positions=self._positions, reference_price=D(rt.latest.close)
            )
            return verdict.accepted, verdict.reason
        pos = self._find(action.position_id or "")
        if pos is None:
            return False, f"unknown position_id {action.position_id}"
        if not pos.is_open:
            return False, f"position {pos.position_id} is closed"
        if t is ActionType.CLOSE:
            if self._pending is not None and self._pending.position_id == pos.position_id:
                return False, "close already pending for position"
            if action.quantity is not None and action.quantity > pos.remaining_quantity:
                return False, "close quantity exceeds remaining quantity"
            return True, "accepted"
        # SL/TP management (same rules as single-instrument Genesis)
        cfg = self._runtimes[pos.instrument].config
        if t in (ActionType.REMOVE_SL, ActionType.REMOVE_TP):
            if not cfg.allow_remove_sl_tp:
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

    def _apply_management(self, action: GenesisAction) -> None:
        pos = self._find(action.position_id or "")
        assert pos is not None
        if action.type in (ActionType.SET_SL, ActionType.MODIFY_SL):
            pos.set_sl(action.stop_loss)  # type: ignore[arg-type]
        elif action.type is ActionType.REMOVE_SL:
            pos.stop_loss = None
            pos.history.append({"event": "sl_removed"})
        elif action.type in (ActionType.SET_TP, ActionType.MODIFY_TP):
            pos.set_tp(action.take_profit)  # type: ignore[arg-type]
        elif action.type is ActionType.REMOVE_TP:
            pos.take_profit = None
            pos.history.append({"event": "tp_removed"})

    def _process_advanced(self, advanced: dict[str, list[OHLCVRecord]]) -> list[ExecutionRecord]:
        records: list[ExecutionRecord] = []
        for sym in self.symbols:
            bars = advanced.get(sym)
            if not bars:
                continue
            rt = self._runtimes[sym]
            if self._pending is not None and self._pending.instrument == sym:
                records.extend(self._execute_pending(rt, bars[0]))
                self._pending = None
            records.extend(e for e in self._scan_after(rt, bars))
            # mark open positions of this instrument to its newest bar
            latest = bars[-1]
            for p in self._positions:
                if p.is_open and p.instrument == sym:
                    p.update_mark(D(latest.close), D(latest.high), D(latest.low))
        return records

    def _scan_after(self, rt: _Runtime, bars: list[OHLCVRecord]) -> list[ExecutionRecord]:
        out: list[ExecutionRecord] = []
        # if a pending order just executed on bars[0], its SL/TP scan for
        # later bars in `bars` is covered by scanning all bars here in
        # order (positions opened before this advance are unaffected by
        # the new position object).
        for bar in bars:
            for rec in rt.execution.scan_bar(self._positions, bar=bar, step=self._master_idx):
                self._record_execution(rec)
                out.append(rec)
        return out

    def _execute_pending(self, rt: _Runtime, bar: OHLCVRecord) -> list[ExecutionRecord]:
        assert self._pending is not None
        action = self._pending
        records: list[ExecutionRecord] = []
        try:
            if action.type in (ActionType.BUY, ActionType.SELL):
                pos, rec = rt.execution.execute_open(action, bar=bar, step=self._master_idx)
                self._positions.append(pos)
                records.append(rec)
                self._recorder.record(
                    "position",
                    {
                        "event": "opened",
                        "instrument": rt.symbol,
                        "position": pos.snapshot(self._master_idx),
                    },
                    at=bar.timestamp,
                )
            else:
                cpos = self._find(action.position_id or "")
                assert cpos is not None
                _, rec = rt.execution.execute_close(action, cpos, bar=bar, step=self._master_idx)
                records.append(rec)
        except PositionError as exc:
            records.append(
                rt.execution.reject(action, bar=bar, step=self._master_idx, reason=str(exc))
            )
        for rec in records:
            self._record_execution(rec)
        return records

    def _close_all(self, reason: ClosingReason) -> list[ExecutionRecord]:
        records: list[ExecutionRecord] = []
        for p in list(self._positions):
            if not p.is_open:
                continue
            rt = self._runtimes[p.instrument]
            bar = rt.latest
            assert bar is not None
            synth = GenesisAction(
                type=ActionType.CLOSE,
                position_id=p.position_id,
                instrument=p.instrument,
                action_id=f"act_sys_{p.position_id}_{self._master_idx}",
            )
            _, rec = rt.execution.execute_close(
                synth, p, bar=bar, step=self._master_idx, reason=reason, base_price=D(bar.close)
            )
            self._record_execution(rec)
            records.append(rec)
        return records

    def _finish_at_end(self, *, set_terminated: bool = True) -> list[ExecutionRecord]:
        records: list[ExecutionRecord] = []
        if self._pending is not None:
            rt = self._runtimes[self._pending.instrument or self.symbols[0]]
            bar = rt.latest or rt.dataset.at(0)
            rec = rt.execution.reject(
                self._pending,
                bar=bar,
                step=self._master_idx,
                reason="no next bar available for instrument (episode end)",
            )
            self._record_execution(rec)
            records.append(rec)
            self._pending = None
        if self.config.episode_end_policy is EpisodeEndPolicy.CLOSE_AT_FINAL:
            records.extend(self._close_all(ClosingReason.EPISODE_END))
        if set_terminated:
            self._terminated = True
        return records

    def _record_execution(self, rec: ExecutionRecord) -> None:
        self._recorder.record("execution", rec.to_dict(), at=rec.timestamp)

    # -- observation/info ------------------------------------------------------------
    def _observation(self) -> dict[str, np.ndarray]:
        out: dict[str, np.ndarray] = {}
        w = self.config.window_size
        for sym in self.symbols:
            rt = self._runtimes[sym]
            if rt.idx < 0:
                out[f"market_{sym}"] = np.zeros((w, 5), dtype=np.float32)
            else:
                win = rt.dataset.window_upto(rt.idx, w)
                out[f"market_{sym}"] = np.array(
                    [[r.open, r.high, r.low, r.close, r.volume] for r in win], dtype=np.float32
                )
        acc = self._account.snapshot(self._positions)
        out["account"] = np.array(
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
        slots = np.zeros((self.config.max_position_slots, 9), dtype=np.float32)
        sym_index = {s: i + 1 for i, s in enumerate(self.symbols)}
        for i, p in enumerate(
            [p for p in self._positions if p.is_open][: self.config.max_position_slots]
        ):
            slots[i] = [
                1.0,
                float(sym_index[p.instrument]),
                1.0 if p.direction is Direction.LONG else -1.0,
                float(p.entry_price),
                float(p.mark_price),
                float(p.remaining_quantity),
                float(p.stop_loss) if p.stop_loss is not None else 0.0,
                float(p.take_profit) if p.take_profit is not None else 0.0,
                float(p.unrealized_pnl),
            ]
        n = len(self._master)
        env_vec = [
            float(self._step_count),
            self._master_idx / (n - 1) if n > 1 else 1.0,
            float(n - 1 - self._master_idx),
            1.0 if self._master_idx >= n - 1 else 0.0,
        ] + [1.0 if self._runtimes[s].idx >= 0 else 0.0 for s in self.symbols]
        out["positions"] = slots
        out["env"] = np.array(env_vec, dtype=np.float32)
        return out

    def _info(self, executions: list[Any], extra: dict[str, Any] | None = None) -> dict[str, Any]:
        now = self._master[self._master_idx]
        info: dict[str, Any] = {
            "account": self._account.snapshot(self._positions),
            "positions": [p.snapshot(self._master_idx) for p in self._positions if p.is_open],
            "closed_positions": [
                p.snapshot(self._master_idx) for p in self._positions if not p.is_open
            ],
            "executions": executions,
            "timestamp": now.isoformat(),
            "step": self._step_count,
            "instruments": {
                s: {
                    "latest_timestamp": (
                        latest.timestamp.isoformat()
                        if (latest := self._runtimes[s].latest)
                        else None
                    ),
                    "staleness_seconds": (
                        (now - latest.timestamp).total_seconds() if latest else None
                    ),
                    "available": self._runtimes[s].idx >= 0,
                }
                for s in self.symbols
            },
            "remaining_master_steps": len(self._master) - 1 - self._master_idx,
            "terminated": self._terminated,
            "truncated": self._truncated,
            "permissions": {"live_trading": False, "simulation_only": True},
        }
        if extra:
            info.update(extra)
        return info

    # -- translator / summaries ---------------------------------------------------------
    def translate_gym_action(self, gym_action: dict[str, Any]) -> GenesisAction:
        from rudra.genesis.env import ACTION_ORDER

        atype = ACTION_ORDER[int(np.asarray(gym_action["type"]).item())]
        sym_idx = int(np.asarray(gym_action["instrument"]).item())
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
            position_id = "__invalid_slot__"
        kwargs: dict[str, Any] = {
            "type": atype,
            "instrument": self.symbols[sym_idx] if 0 <= sym_idx < len(self.symbols) else None,
            "position_id": position_id,
            "stop_loss": D(str(sl_raw)) if sl_raw > 0 else None,
            "take_profit": D(str(tp_raw)) if tp_raw > 0 else None,
        }
        if atype in (ActionType.BUY, ActionType.SELL):
            kwargs["quantity"] = D(str(qty_raw)) if qty_raw > 0 else Decimal("0.000000001")
        elif atype is ActionType.CLOSE and qty_raw > 0:
            kwargs["quantity"] = D(str(qty_raw))
        return GenesisAction(**kwargs)

    @property
    def recorder(self) -> EpisodeRecorder:
        return self._recorder

    @property
    def positions(self) -> list[GenesisPosition]:
        return list(self._positions)

    @property
    def equity_curve(self) -> list[Decimal]:
        return list(self._equity_curve)

    def episode_summary(self) -> dict[str, Any]:
        metrics = evaluate_episode(
            self._positions,
            self._equity_curve,
            exposure_curve=self._exposure_curve,
            margin_utilisation_curve=self._margin_curve,
            final_equity=self._account.equity(self._positions),
            initial_cash=self.config.initial_cash,
        )
        per_instrument: dict[str, Any] = {}
        for sym in self.symbols:
            mine = [p for p in self._positions if p.instrument == sym]
            net_curve = [self.config.initial_cash]
            running = self.config.initial_cash
            for p in sorted(
                (p for p in mine if not p.is_open),
                key=lambda x: x.exit_timestamp or x.entry_timestamp,
            ):
                running += p.realized_pnl - p.exit_fees
                net_curve.append(running)
            per_instrument[sym] = evaluate_episode(
                mine, net_curve, final_equity=running, initial_cash=self.config.initial_cash
            )
        return {
            "episode_id": self._recorder.episode_id,
            "agent_id": self._agent_id,
            "steps": self._step_count,
            "master_steps": len(self._master),
            "instruments": self.symbols,
            "account": self._account.snapshot(self._positions),
            "metrics": metrics,
            "per_instrument_metrics": per_instrument,
            "recorder": self._recorder.summary(),
            "terminated": self._terminated,
            "truncated": self._truncated,
            "account_stopped": self._account_stopped,
        }

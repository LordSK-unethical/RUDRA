"""Deterministic bar-based execution simulator.

Timing convention (documented, tested): an action submitted against the
observation for bar *t* executes at bar *t+1*'s **open** (next-bar market
execution), adjusted adversely by spread + slippage:

- buy  (open long / close short): ask = open * (1 + spread/2 + slippage)
- sell (open short / close long): bid = open * (1 - spread/2 - slippage)

Costs are recorded per execution: spread_cost and slippage_cost are the
price-move cost vs the bar open * quantity; commission is the config fee.

SL/TP: evaluated on each newly available bar (OHLC). Gap-through-stop fills
at the bar open (worse than requested); take-profit never fills better than
requested (fills at TP). If one bar touches both SL and TP the adverse
(SL) outcome is applied first and the execution is flagged ``ambiguous``
(``AmbiguityPolicy.ADVERSE_FIRST``, the only v1 policy, ADR-0006).
"""

from __future__ import annotations

from decimal import Decimal

from rudra.core.types import Direction
from rudra.data.schemas.ohlcv import OHLCVRecord
from rudra.genesis.accounting import AccountLedger
from rudra.genesis.config import D, GenesisConfig
from rudra.genesis.models import (
    ActionType,
    ClosingReason,
    ExecutionRecord,
    ExecutionStatus,
    GenesisAction,
    GenesisPosition,
)


class ExecutionEngine:
    def __init__(
        self,
        config: GenesisConfig,
        account: AccountLedger,
        *,
        id_prefix: str = "",
        instrument: str | None = None,
    ) -> None:
        self._config = config
        self._account = account
        self._id_prefix = id_prefix
        self._instrument = instrument
        self._pos_counter = 0  # deterministic per-episode position ids (replay)
        self._exe_counter = 0

    # -- pricing helpers ------------------------------------------------------
    def _adj(self, base: Decimal, *, buy_side: bool) -> tuple[Decimal, Decimal, Decimal]:
        """Return (executed_price, spread_cost_per_unit, slippage_cost_per_unit)."""
        cfg = self._config
        half_spread = base * cfg.spread_bps / Decimal("20000")
        slip = base * cfg.slippage_bps / Decimal("10000")
        if buy_side:
            return base + half_spread + slip, half_spread, slip
        return base - half_spread - slip, half_spread, slip

    def _record(self, **kw: object) -> ExecutionRecord:
        self._exe_counter += 1
        kw.setdefault("execution_id", f"exe_{self._id_prefix}{self._exe_counter:06d}")
        return ExecutionRecord(**kw)  # type: ignore[arg-type]

    # -- market orders ----------------------------------------------------------
    def execute_open(
        self, action: GenesisAction, *, bar: OHLCVRecord, step: int
    ) -> tuple[GenesisPosition, ExecutionRecord]:
        cfg = self._config
        assert action.quantity is not None and action.instrument is not None
        if self._instrument is not None and action.instrument != self._instrument:
            raise ValueError(
                f"engine for {self._instrument} cannot open {action.instrument} position"
            )
        is_buy = action.type.value == "buy"
        base = D(bar.open)
        price, spread_unit, slip_unit = self._adj(base, buy_side=is_buy)
        fee = cfg.fee_for(action.quantity, price)
        self._pos_counter += 1
        pos = GenesisPosition(
            position_id=f"pos_{self._id_prefix}{self._pos_counter:06d}",
            instrument=action.instrument,
            direction=Direction.LONG if is_buy else Direction.SHORT,
            entry_price=price,
            entry_timestamp=bar.timestamp,
            initial_quantity=action.quantity,
            entry_step=step,
            stop_loss=action.stop_loss,
            take_profit=action.take_profit,
            entry_fees=fee,
        )
        self._account.book_entry_fee(fee, pos, bar.timestamp, step)
        rec = self._record(
            action_id=action.action_id,
            timestamp=bar.timestamp,
            instrument=action.instrument,
            action_type=action.type.value,
            status=ExecutionStatus.FILLED,
            requested_quantity=action.quantity,
            executed_quantity=action.quantity,
            requested_price=base,
            execution_price=price,
            spread_cost=spread_unit * action.quantity,
            slippage_cost=slip_unit * action.quantity,
            commission=fee,
            position_id=pos.position_id,
            step=step,
        )
        return pos, rec

    def execute_close(
        self,
        action: GenesisAction,
        position: GenesisPosition,
        *,
        bar: OHLCVRecord,
        step: int,
        reason: ClosingReason = ClosingReason.MANUAL,
        base_price: Decimal | None = None,
        ambiguous: bool = False,
    ) -> tuple[Decimal, ExecutionRecord]:
        """Close (full/partial). Returns gross realised P&L for closed part."""
        if self._instrument is not None and position.instrument != self._instrument:
            raise ValueError(
                f"engine for {self._instrument} cannot close {position.instrument} position"
            )
        qty = position.remaining_quantity if action.quantity is None else action.quantity
        is_buy_close = position.direction is Direction.SHORT  # closing short = buy
        base = base_price if base_price is not None else D(bar.open)
        price, spread_unit, slip_unit = self._adj(base, buy_side=is_buy_close)
        fee = self._config.fee_for(qty, price)
        gross = position.close(
            exit_price=price,
            quantity=qty,
            exit_fee=fee,
            at=bar.timestamp,
            reason=reason,
            step=step,
        )
        self._account.book_close(gross, fee, position, bar.timestamp, step)
        rec = self._record(
            action_id=action.action_id,
            timestamp=bar.timestamp,
            instrument=position.instrument,
            action_type=action.type.value,
            status=ExecutionStatus.FILLED,
            requested_quantity=qty,
            executed_quantity=qty,
            requested_price=base,
            execution_price=price,
            spread_cost=spread_unit * qty,
            slippage_cost=slip_unit * qty,
            commission=fee,
            position_id=position.position_id,
            ambiguous=ambiguous,
            step=step,
        )
        return gross, rec

    def reject(
        self, action: GenesisAction, *, bar: OHLCVRecord, step: int, reason: str
    ) -> ExecutionRecord:
        return self._record(
            action_id=action.action_id,
            timestamp=bar.timestamp,
            instrument=action.instrument or "unknown",
            action_type=action.type.value,
            status=ExecutionStatus.REJECTED,
            requested_quantity=action.quantity,
            position_id=action.position_id,
            rejection_reason=reason,
            step=step,
        )

    # -- SL / TP ------------------------------------------------------------------
    def scan_bar(
        self, positions: list[GenesisPosition], *, bar: OHLCVRecord, step: int
    ) -> list[ExecutionRecord]:
        """Evaluate SL/TP for every open position against one new bar."""
        records: list[ExecutionRecord] = []
        hi, lo, op = D(bar.high), D(bar.low), D(bar.open)
        for pos in positions:
            if not pos.is_open:
                continue
            if self._instrument is not None and pos.instrument != self._instrument:
                continue  # never scan another instrument's position on this bar
            is_long = pos.direction is Direction.LONG
            sl_hit = (
                (lo <= pos.stop_loss)
                if (is_long and pos.stop_loss is not None)
                else (hi >= pos.stop_loss)
                if (not is_long and pos.stop_loss is not None)
                else False
            )
            tp_hit = (
                (hi >= pos.take_profit)
                if (is_long and pos.take_profit is not None)
                else (lo <= pos.take_profit)
                if (not is_long and pos.take_profit is not None)
                else False
            )
            if not (sl_hit or tp_hit):
                continue
            ambiguous = sl_hit and tp_hit
            synth = GenesisAction(
                type=ActionType.CLOSE,
                position_id=pos.position_id,
                action_id=f"act_sltp_{pos.position_id}_{step}",
            )
            if sl_hit:
                # gap-through: fill at open if open is already beyond SL
                if (is_long and pos.stop_loss is not None and op < pos.stop_loss) or (
                    not is_long and pos.stop_loss is not None and op > pos.stop_loss
                ):
                    base = op
                elif pos.stop_loss is not None:
                    base = pos.stop_loss
                else:
                    base = op
                _, rec = self.execute_close(
                    synth,
                    pos,
                    bar=bar,
                    step=step,
                    reason=ClosingReason.AMBIGUOUS_ADVERSE
                    if ambiguous
                    else ClosingReason.STOP_LOSS,
                    base_price=base,
                    ambiguous=ambiguous,
                )
            else:
                assert pos.take_profit is not None
                # TP never better than requested: base is exactly TP
                _, rec = self.execute_close(
                    synth,
                    pos,
                    bar=bar,
                    step=step,
                    reason=ClosingReason.TAKE_PROFIT,
                    base_price=pos.take_profit,
                )
            records.append(rec)
        return records

"""Genesis demonstration (synthetic data, scripted dummy — NOT intelligence).

Clearly labelled SYNTHETIC dataset. The "agent" below is an explicitly
scripted infrastructure dummy that follows a fixed action script; it
interprets nothing about the market. Two identical runs are compared for
reproducibility. No profitability claim is made or implied.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from rudra.data.schemas.ohlcv import OHLCVRecord
from rudra.genesis import GenesisAction, GenesisConfig, GenesisEnv
from rudra.genesis.market_data import MarketDataset
from rudra.genesis.models import ActionType
from rudra.genesis.replay import summaries_equivalent

SYNTHETIC_LABEL = "SYNTHETIC-DATA-FOR-INFRASTRUCTURE-TESTS-ONLY"


def synthetic_dataset() -> MarketDataset:
    t0 = datetime(2024, 1, 1, tzinfo=UTC)
    bars = [
        (100.0, 101.0, 99.0, 100.0),
        (100.0, 102.0, 99.5, 101.0),
        (101.0, 103.0, 100.5, 102.0),
        (102.0, 104.0, 101.0, 103.0),
        (103.0, 105.0, 102.0, 104.0),
        (104.0, 106.0, 103.0, 105.0),
        (105.0, 107.0, 104.0, 106.0),
        (106.0, 108.0, 105.0, 107.0),
        (107.0, 108.0, 104.0, 105.0),
        (105.0, 106.0, 102.0, 103.0),
        (103.0, 104.0, 101.0, 102.0),
        (102.0, 103.0, 100.0, 101.0),
    ]
    records = [
        OHLCVRecord(
            symbol="SYNTH",
            timestamp=t0 + i * timedelta(hours=1),
            open=o,
            high=h,
            low=lo,
            close=c,
            volume=1000.0,
        )
        for i, (o, h, lo, c) in enumerate(bars)
    ]
    return MarketDataset.from_records(records, source=SYNTHETIC_LABEL, dataset_id="synthetic-demo")


class ScriptedDummy:
    """Fixed action script (test fixture semantics, not a policy)."""

    def __init__(self) -> None:
        self.step_no = 0

    def act(self, info: dict) -> GenesisAction:
        self.step_no += 1
        open_pos = info.get("positions") or []
        pid = open_pos[0]["position_id"] if open_pos else None
        script = {
            1: GenesisAction(type=ActionType.BUY, instrument="SYNTH", quantity=Decimal("10")),
            5: GenesisAction(type=ActionType.CLOSE, position_id=pid)
            if pid
            else GenesisAction.hold(),
            6: GenesisAction(type=ActionType.SELL, instrument="SYNTH", quantity=Decimal("5")),
        }
        if pid and self.step_no == 2:
            return GenesisAction(
                type=ActionType.SET_TP, position_id=pid, take_profit=Decimal("130")
            )
        if pid and self.step_no == 3:
            return GenesisAction(type=ActionType.SET_SL, position_id=pid, stop_loss=Decimal("98"))
        if pid and self.step_no == 4:
            return GenesisAction(
                type=ActionType.MODIFY_SL, position_id=pid, stop_loss=Decimal("99")
            )
        if pid and self.step_no == 7:
            return GenesisAction(type=ActionType.SET_SL, position_id=pid, stop_loss=Decimal("118"))
        return script.get(self.step_no, GenesisAction.hold())


def run_once() -> dict:
    env = GenesisEnv(
        synthetic_dataset(), GenesisConfig(instrument="SYNTH"), agent_id="scripted-dummy"
    )
    _, info = env.reset(seed=42)
    agent = ScriptedDummy()
    terminated = truncated = False
    while not (terminated or truncated):
        _, _, terminated, truncated, info = env.step_structured(agent.act(info))
    for exe in env.recorder.executions():
        print(
            f"  [{exe['status']}] {exe['action_type']} qty={exe['executed_quantity']} "
            f"price={exe['execution_price']} fee={exe['commission']} pos={exe['position_id']}"
        )
    summary = env.episode_summary()
    acc = summary["account"]
    print(f"  balance={acc['balance']} equity={acc['equity']} costs={acc['transaction_costs']}")
    print(
        f"  metrics: net_pnl={summary['metrics']['net_pnl']:.4f} trades={summary['metrics']['trade_count']}"
    )
    return summary


def main() -> int:
    print(f"WARNING: dataset is {SYNTHETIC_LABEL} — mechanics demo only, no market claim.")
    print("Run 1:")
    s1 = run_once()
    print("Run 2:")
    s2 = run_once()
    ok = summaries_equivalent(s1, s2)
    print(f"Reproducible (identical economics across runs): {ok}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

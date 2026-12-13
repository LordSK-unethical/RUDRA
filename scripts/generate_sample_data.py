"""Generate clearly-labelled SYNTHETIC OHLCV data for infrastructure tests.

Writes a Parquet file (default: data/processed/synthetic_ohlcv.parquet) plus
a sidecar warning. This is not market data and carries no licensing claim.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from rudra.data.processing.synthetic import SYNTHETIC_LABEL, generate_synthetic_ohlcv
from rudra.data.storage.parquet_store import write_parquet
from rudra.data.validation.ohlcv import validate_records


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", default="data/processed/synthetic_ohlcv.parquet")
    ap.add_argument("--bars", type=int, default=240)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    print(f"WARNING: {SYNTHETIC_LABEL}")
    records = generate_synthetic_ohlcv(bars=args.bars, seed=args.seed)
    report = validate_records(records)
    print(f"validation: {report.summary()}")
    if not report.is_valid:
        return 1
    out = write_parquet(records, args.output)
    Path(str(out) + ".synthetic.txt").write_text(
        SYNTHETIC_LABEL + "\nseed=" + str(args.seed) + "\n", encoding="utf-8"
    )
    print(f"wrote {out} ({len(records)} bars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

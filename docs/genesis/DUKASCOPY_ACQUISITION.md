# Dukascopy Acquisition (Genesis 3a)

## Library reality check

The prompt names `dukascpy`. Verified 2026-12-13: PyPI returns **404 for
`dukascpy`** (legacy package, pre-Python-3.12). The maintained Dukascopy
provider library is **`dukascopy-python` 7.0.0** (installed via uv;
import name `dukascopy_python`). Same provider (Dukascopy Bank SA
historical feed), maintained API. This deviation is recorded here and in
every manifest (`requested_library_name`).

Verified API (signature inspection + live probe, not assumed):
`fetch_candles(instrument: str, interval: int, time_unit, offer_side,
start: datetime, end: datetime) -> Iterable[Candle]`, Candle fields
`timestamp, open, high, low, close, volume`. `create_session(retries,
backoff_factor, status_forcelist)` exists for HTTP-level retries; the
library logs progress itself. Timestamps are tz-aware UTC bar-start;
request range is **[start, end)** (probed: Oct 1→Oct 2 returns
00:00–23:59 bars). CLI `--end` is therefore exclusive: use `2026-12-01`
to cover November.

## Instruments (verified constants)

| RUDRA symbol | dukascopy-python constant | Provider id | Oct 2026 M1 | Nov 2026 M1 |
|---|---|---|---|---|
| XAUUSD | `I_XAU_USD` | `XAU-USD` | 30,240 (Oct 1 00:00 → Oct 30 20:59 UTC; Oct 31 = Saturday) | 28,755 (Nov 1 23:00 → Nov 30 23:59) |
| BTCUSD | `I_BTC_USD` | `BTC-USD` | 44,476 (full month span) | 43,154 (full month span) |

Price representation: **BID** OHLC candles (`OfferSide.BID`, explicit in
code). Volume: provider-reported units (small decimals; treated as
summable provider volume for M15 — semantics beyond that are not
claimed). No credentials are used or required; no live account access.

## Reliability (`genesis/dukascopy_data.py`)

Calendar-month chunks; bounded exponential-backoff retries (4 attempts,
1s·2ⁿ, injectable sleep for tests); throttle hook; immutable raw
Parquet written once under `data/raw/dukascopy/{SYM}/M1/{YYYY-MM}/`;
manifest JSON per instrument-month under `data/manifests/{SYM}/`
(provider, library+version, requested/actual ranges, counts, size,
SHA-256, price/volume/timestamp conventions, gap report, duplicates,
invalid rows, config). A complete manifest whose checksum matches the
file makes re-runs no-ops (resume/duplicate protection). Datasets with
duplicates/invalid rows/unsorted timestamps are **never marked
complete** and the CLI fails loudly. Data and manifests are gitignored.

## Validation (`datasets3a.analyze_records` + `build_processed`)

Duplicates, ordering, OHLC invariants (schema), NaN/inf (schema rejects
non-finite), negative prices/volume — all via the existing validators.
Coverage analysis reports gaps >1min (XAUUSD has expected daily/weekend
closures; BTCUSD missing minutes are counted within its span). Nothing
is interpolated or deleted; processed M1 is a separate validated copy.

## M15 generation (`genesis/timeframes.py`)

UTC-aligned 15-minute buckets; complete iff all 15 expected M1 bars are
present. Open=first, High=max, Low=min, Close=last, Volume=sum.
Incomplete buckets are listed (XAU Oct/Nov: 0; BTC Oct: 68, Nov: 27) and
never emitted. Complete candles are timestamped at **bucket close**
(start+15m) — their availability time — so presenting a candle at its
timestamp can never leak intra-bucket future data.

# Historical OHLCV CSV connector and validation

## Current scope

`akhand_arth.historical_data.load_historical_csv` imports a user- or vendor-supplied OHLCV CSV into the canonical `Bar` contract. The adapter is deliberately file-based: it does not download exchange history, authenticate with a broker, or claim that a source is licensed.

Required CSV columns:

```csv
time,open,high,low,close,volume
2026-12-01T09:15:00+05:30,100,102,99,101,10
2026-12-01T09:16:00+05:30,101,103,100,102,12
```

Timestamps must be ISO-8601 with an explicit UTC offset. Naive timestamps are rejected.

## Provenance requirements

Callers must provide:
- source name and source kind (exchange, broker, licensed_vendor, or user_file);
- whether the relevant entitlement has been verified;
- timezone label, instrument identifier and declared bar interval;
- optional expected interval for detecting gaps.

The loader computes a SHA-256 fingerprint of the exact source file. It does not treat a user-supplied label as proof of licensing.

## Validation and eligibility

The loader reports:
- required-column and malformed-row failures;
- non-finite or non-positive prices and negative volume;
- OHLC consistency using the canonical `Bar` model;
- duplicate and out-of-order timestamps;
- missing expected intervals when configured;
- row-limit violations;
- source file SHA-256 and row counts.

No bars are fabricated or backfilled. Invalid rows are reported and excluded from the accepted series. Duplicates are reported; the first occurrence is retained. Gaps remain visible.

Two eligibility levels are intentionally separate:
- `eligible_for_research`: accepted records are structurally usable for exploratory research; malformed, duplicate, or out-of-order records block eligibility. Gaps remain visible for exploratory analysis but block signal eligibility. This is not a claim of licensed/live data.
- `eligible_for_signal`: requires structural validity, verified entitlement, no duplicate or out-of-order timestamps, and no configured interval gaps.

An unentitled file may be used for exploration, but it cannot qualify a trading signal. A signal pipeline must also enforce its own freshness, instrument-master, session/calendar, corporate-action and strategy-specific checks.

## Example

```python
from datetime import timedelta
from akhand_arth.historical_data import HistoricalDataProvenance, load_historical_csv

source = HistoricalDataProvenance(
    source_name="Approved vendor export",
    source_kind="licensed_vendor",
    entitled=True,  # Set only after checking the actual licence/entitlement.
    timezone_name="Asia/Kolkata",
    instrument_id="NIFTY-INDEX",
    interval=timedelta(minutes=1),
    expected_interval=timedelta(minutes=1),
)
result = load_historical_csv("nifty_1m.csv", provenance=source)
if not result.report.eligible_for_signal:
    raise RuntimeError(f"Historical data blocked: {result.report}")
bars = result.bars
```

## Not yet complete

This is a local CSV ingestion and validation foundation, not the complete historical-data connector requested for the Super Hub. Still required:
- official/vendor API adapters and entitlement-specific integration tests;
- exchange instrument-master and trading-calendar validation;
- corporate-action adjustment lineage for equities;
- partitioned storage, incremental ingestion, retry/backfill and resumable jobs;
- data retention, access control, monitoring and dataset versioning;
- source reconciliation and independent validation against a second lawful source;
- tick/trade/quote/depth historical ingestion where licensed.

Until those are implemented and verified, do not describe NSE/BSE/MCX historical connectivity as complete.

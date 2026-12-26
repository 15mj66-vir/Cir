# Historical multi-source reconciliation

`reconcile_historical_sources` compares two independently loaded OHLCV datasets
for the same instrument and interval. It does not average prices, fill gaps,
choose a preferred source, or rewrite either dataset.

## Checks

- distinct source names;
- matching instrument identifiers and bar intervals;
- both datasets structurally research-eligible;
- both datasets signal-eligible, including verified entitlements;
- exact UTC-normalized timestamp coverage;
- per-field OHLC price and volume difference thresholds.

Default tolerances are 1 basis point for OHLC prices and 5 basis points for
volume. These are configurable comparison thresholds, not exchange guarantees.
A missing timestamp, metadata mismatch, unverified entitlement, or tolerance
breach blocks signal eligibility. Discrepancies remain inspectable with both
source values and the measured basis-point difference.

## Important boundary

Two feeds can share an upstream vendor or transformation pipeline. Distinct
source labels alone do not prove statistical independence. Production approval
must verify source ownership, licence, exchange/broker lineage, adjustment
policy, timezone, corporate-action treatment and instrument mapping.

This module is a comparison engine, not an automatic source-of-truth selector.
Only a separate governance process may promote a reconciled dataset. Until
official licensed adapters and lineage checks are connected, do not claim
independent NSE/BSE/MCX market-data verification is operational.

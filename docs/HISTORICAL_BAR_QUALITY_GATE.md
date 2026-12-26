# Historical Bar Quality Gate

## Purpose

Provide a deterministic, fail-closed structural validation report for caller-
supplied historical OHLCV bars before downstream regime mapping or portfolio
analysis consumes them.

## Checks

- ISO-8601 timestamps with explicit timezone offsets.
- Duplicate and non-monotonic timestamps.
- Explicit completed-bar marker.
- Numeric, finite OHLCV values.
- OHLC range consistency and non-negative prices/volume.
- Optional expected session identifier.
- Optional expected interval spacing, including gaps and shorter-than-expected
  spacing.

Any reported issue blocks the dataset. Reports preserve issue order and include
bar indices and stable issue codes.

## Important limitations

This is not a full market-data certification service. It cannot prove source
authenticity, feed completeness, exchange-calendar correctness, holiday/session
membership, corporate-action adjustment, symbol mapping, futures roll handling,
or whether the upstream provider truthfully marked a bar complete. Timestamp
interval checks should be applied only within a known continuous session; do
not span exchange breaks or overnight boundaries with a single expected interval.

## Safety

Research-only. No data fetching, broker access, orders, forecasts, strategy
ranking, promotion, or live execution. Downstream consumers must reject any
report whose \`is_valid\` value is false.

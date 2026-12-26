# Historical storage and incremental backfill

`HistoricalBarStore` is a SQLite persistence layer for bars already accepted by
`load_historical_csv`. It stores dataset-batch provenance (source, entitlement,
instrument, interval, source SHA-256, row counts and eligibility) alongside OHLCV.

## Safety and consistency

- Research-ineligible datasets are rejected before persistence.
- Unentitled datasets may be retained for exploratory research, but their stored
  batch remains signal-ineligible.
- Bar keys are unique by source, instrument, interval and UTC-normalized timestamp.
- Re-importing identical values is idempotent.
- A conflicting value at an existing key aborts the transaction; it is not
  overwritten silently.
- SQLite WAL and full synchronous durability are enabled.
- Queries normalize timestamp bounds to UTC so equivalent instants with
  different source offsets compare consistently.

## Incremental backfill planning

`plan_backfill` identifies missing timestamp windows at the declared interval.
It returns candidate ranges only. It does not fetch data, generate bars, or
assume every interval is a trading interval. Callers must intersect candidates
with an entitled exchange calendar before requesting data; weekends, holidays,
special sessions and halts must not be filled as if they were missing bars.

## Still required

This is a local SQLite foundation, not a distributed production data lake.
Remaining work includes official/broker/vendor download adapters, resumable
network retries, durable job checkpoints, object-store partitioning, dataset
version promotion, access controls, retention, monitoring, reconciliation
against independent licensed sources, and tick/trade/quote/depth history.


## Signal-eligible reads for portfolio research

load_signal_eligible reads one named source and joins each bar to its batch provenance. It rejects empty ranges and any batch not marked both research-eligible and signal-eligible. load_price_observations_from_store uses this read path to supply close-price observations to the portfolio backtester. Independent-source reconciliation remains a separate explicit gate; the store does not imply that a passing source reconciliation has occurred.

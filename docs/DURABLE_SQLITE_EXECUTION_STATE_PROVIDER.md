# Durable SQLite Execution State Provider

`SQLiteExecutionStateProvider` builds coordinator snapshots from the persisted circuit-breaker and protective-checkpoint stores. Both stores maintain monotonic versions incremented transactionally with each state update. Existing databases are migrated by adding version columns with a zero baseline.

The provider requires both adapters to reference the same SQLite database file. It reads breaker state/version and recovery checkpoint/version inside one SQLite read transaction, so both values come from the same database snapshot. Recovery is ready only when a completed cycle exists, the last outcome is `OK`, and recovery is not required. The coordinator then applies snapshot age and version-regression checks.

## Operational boundary

This provides a consistent local SQLite read snapshot, not a distributed lock or multi-database transaction. Use one active coordinator per execution partition and define a single-writer policy for state transitions. Multi-host deployment requires a shared coordination service and fencing/lease design before use.

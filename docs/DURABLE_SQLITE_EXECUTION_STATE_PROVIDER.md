# Durable SQLite Execution State Provider

`SQLiteExecutionStateProvider` now builds coordinator snapshots from the persisted circuit-breaker and protective-checkpoint stores. Both stores maintain monotonic versions, incremented transactionally with each state update. Existing SQLite databases are migrated by adding version columns with a zero baseline.

The provider reads the breaker state/version and recovery checkpoint/version on every call. Recovery is ready only when a completed cycle exists, the last outcome is `OK`, and recovery is not required. The coordinator then applies snapshot age and version-regression checks.

## Operational boundary

Use the same SQLite database file for both stores where practical. Each individual read and update is durable, but the provider currently reads the two tables sequentially; it does not open one shared read transaction across both adapters. Therefore the snapshot is versioned and restart-aware, but not a fully atomic cross-store snapshot. A subsequent hardening step should provide one connection and a single read transaction, and production multi-process use still requires a defined writer/locking policy.

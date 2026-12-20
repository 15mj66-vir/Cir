# Durable Paper Execution Lease and Fencing

`SQLiteExecutionLease` provides a file-backed single-database lease with monotonically increasing fencing tokens. A lease acquisition is serialized with `BEGIN IMMEDIATE`; another unexpired owner is denied. Expired leases can be reclaimed only with a higher fencing token.

When enabled, `PaperExecutionCoordinator` requires the lease store and durable paper ledger to share the same SQLite file. The ledger validates owner, token and expiry inside the same `BEGIN IMMEDIATE` transaction that records the simulated fill. A stale coordinator therefore cannot write a fill after a newer lease has been acquired.

## Limits

This is a single-host SQLite coordination mechanism, not a distributed consensus service. It assumes a reliable, sufficiently synchronized host clock and one shared local database file. It does not support multi-host NFS-style SQLite deployment, broker orders, or live trading. Use a dedicated distributed lease/fencing service before multi-host execution.

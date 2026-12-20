# Durable Paper Execution Lease and Fencing

`SQLiteExecutionLease` provides a file-backed single-database lease with monotonically increasing fencing tokens. A lease acquisition is serialized with `BEGIN IMMEDIATE`; another unexpired owner is denied. Expired leases can be reclaimed only with a higher fencing token.

When enabled, `PaperExecutionCoordinator` requires the lease store and durable paper ledger to share the same SQLite file. The ledger validates owner, token and expiry inside the same `BEGIN IMMEDIATE` transaction that records the simulated fill. A stale coordinator therefore cannot write a fill after a newer lease has been acquired.

## Limits

This is a single-host SQLite coordination mechanism, not a distributed consensus service. It assumes a reliable, sufficiently synchronized host clock and one shared local database file. It does not support multi-host NFS-style SQLite deployment, broker orders, or live trading. Use a dedicated distributed lease/fencing service before multi-host execution.

## Renewal and restart behavior

The lease owner may call `renew(lease, now, ttl)` while its lease is still live. Renewal preserves the fencing token and is denied after expiry or takeover; expired leases cannot be resurrected. `current()` exposes the persisted owner/token/expiry for diagnostics after process restart. A crashed process needs no cleanup action: another owner may acquire after the stored expiry, receiving a strictly higher token. Release is conditional on the exact owner and token, so a stale process cannot release a successor's lease.

The coordinator renews and revalidates its lease immediately before the paper-ledger commit. The current coordinator API performs a bounded submit operation rather than holding a lease for an indefinite worker loop; a future long-running worker must schedule repeated renewals and fail closed on any renewal error.

## Concurrency and failure-injection coverage

The lease test suite includes a two-process acquisition race against the same SQLite file and expects exactly one winner. A ledger trigger injects an insert failure to verify that no partial fill is persisted and that a later valid insert can proceed. Non-duplicate SQLite integrity failures are surfaced as ledger-integrity errors rather than incorrectly reported as duplicate proposal consumption.

These are deterministic local integration tests, not a substitute for filesystem crash-consistency tests, power-loss testing, or multi-host distributed-lock validation.

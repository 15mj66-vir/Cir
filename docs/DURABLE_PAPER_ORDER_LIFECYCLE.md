# Durable Paper Order Lifecycle

`PaperOrderLifecycle(SQLitePaperOrderLedger(path))` persists order snapshots and append-only event rows in a local SQLite database.

- Order state and the transition event are written in one `BEGIN IMMEDIATE` transaction.
- Mutating transitions are prepared on a deep-copied candidate. The candidate is persisted first; only after the database transaction succeeds is the existing in-memory object updated. Caller-held order references therefore remain valid, and a failed write leaves memory unchanged.
- Failure-injection tests abort event inserts after the snapshot write attempt and verify SQLite rollback plus unchanged in-memory and reloaded state.
- Proposal IDs and event IDs are unique in the database.
- Each durable order carries a monotonically increasing version. Writes compare the caller's expected version under `BEGIN IMMEDIATE`; stale service instances are rejected rather than overwriting newer state. Snapshot version increment and event insert commit atomically.
- Existing SQLite databases are migrated by adding a version column with a conservative initial version; new databases create it directly.
- Restart recovery reconstructs orders, statuses, quantities, average prices, and their event history.
- A partially filled cancellation preserves its already-filled open quantity; it cancels only the unfilled remainder.
- Stop/target triggers record the observed mark as an assumed simulated exit price.

## Boundaries

This is a single-node local SQLite paper simulator. It is not a distributed transaction coordinator, exchange order manager, or broker adapter. In-process locking prevents concurrent mutation through one engine instance; independent processes still require a stronger concurrency/ownership design. Events are append-only by API convention, not tamper-proof or cryptographically signed. No quote source, freshness check, slippage model, exchange calendar, stop watcher, or real fill reconciliation is connected. Do not treat a simulated stop as a guaranteed execution price or loss cap.

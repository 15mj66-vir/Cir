# SQLite Durable Department Queue

## Scope

SQLiteTaskQueue is the first durable backend for the department task queue. It persists queue state in a file-backed SQLite database and uses BEGIN IMMEDIATE transactions to serialize claims and state transitions on one host.

## Guarantees

- Task records survive application/process restarts when the same database file is reused.
- Duplicate task IDs are idempotent only for an identical versioned envelope; changed envelopes are rejected.
- Worker claims are serialized transactionally so two queue instances cannot claim the same queued task.
- Random lease tokens fence stale workers from heartbeat, acknowledge, or reject operations.
- Task deadlines, lease expiry, retry limits, terminal-record eviction, and bounded capacity are enforced.
- Connections are closed after each operation; SQLite busy timeout is configurable.

## Deployment boundary

- Use a persistent local disk path. The :memory: database is not durable and is not suitable for restart recovery.
- This is a single-host SQLite backend, not a multi-host distributed queue. For multiple hosts or high write concurrency, migrate to PostgreSQL or a managed broker with equivalent transactional claim semantics.
- WAL improves local reader/writer behavior but does not make the database a distributed coordination service.
- Queue delivery is at-least-once. Worker side effects must be idempotent; a crash after a side effect but before acknowledgement can cause a retry.
- This module does not start workers or execute trading actions.

## Validation

Tests cover persistence across independently initialized queue instances, duplicate intake, changed-envelope rejection, serialized claims, lease ownership, retry exhaustion, terminal-only eviction, deadline expiry, and counts.

## Integration gates

1. Configure a durable database path through application settings and protect it with filesystem permissions and backups.
2. Add authenticated worker identity and department-scoped authorization before exposing queue operations through an API.
3. Add outbox/inbox idempotency for external side effects and dead-letter review.
4. Connect one non-trading vertical slice first; keep Risk Guardian and human approval mandatory before any paper order.
5. Run crash/restart and concurrent-worker integration tests on the deployment target.

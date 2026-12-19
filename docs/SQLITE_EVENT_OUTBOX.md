# SQLite event outbox and department delivery

Status: implementation branch prototype; no production deployment.

## What it provides

- Durable event envelopes stored as JSON with event ID, event type, schema version, correlation ID, source department, creation time and expiry.
- SQLite WAL and FULL synchronous writes.
- Per-subscriber delivery rows with pending, inflight, delivered and dead states.
- Atomic claim transactions using `BEGIN IMMEDIATE`, worker identity and expiring leases.
- Retry of failed subscriber callbacks on a later `drain()` or duplicate `publish()`.
- Recovery of abandoned inflight deliveries after the lease expires.
- Backfill for subscribers that register after an event was persisted.
- Expired event cleanup with foreign-key cascade.
- Persisted payload fingerprint verification before delivery; corrupt or tampered envelopes are dead-lettered.
- Sanitized failure records: exception type only, not raw callback error text.

## Delivery semantics

Delivery is **at least once**, not exactly once. If a process crashes after a callback has acted but before its delivery acknowledgement is committed, the event can be delivered again after lease expiry. Every subscriber must therefore be idempotent by event ID. Callback execution occurs outside the SQLite transaction.

The lease is not renewed while a callback runs. A callback that takes longer than the configured lease can be delivered concurrently by another process. Keep subscribers short-running or use a longer lease and move long work to a separate task queue.

## Scope and limits

- This is a durable local SQLite outbox, not a distributed message broker or multi-host queue.
- Each process must register its own callbacks; subscriber registration backfills unexpired stored events.
- SQLite file locking coordinates local processes on a suitable shared filesystem, but a network filesystem or multi-host deployment needs a dedicated database/queue and operational validation.
- Expired events are not delivered. Call `purge_expired()` periodically to remove expired records.
- No market-data or broker credentials are stored in event envelopes.
- `DhanStreamPump` can publish through either `InMemoryEventBus` or `SqliteEventBus` via the shared `EventPublisher` protocol; select SQLite explicitly in the hosting service.

## Validation

Offline tests cover persistence across instances, late subscriber replay, idempotent publish, changed-content ID rejection, failed-callback retry, sanitized errors, expired-event purge, lease recovery, corrupt-envelope dead-lettering and Dhan stream integration with both publisher types. No live Dhan connection was used.

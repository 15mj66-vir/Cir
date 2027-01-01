# SQLite audit outbox primitive

This module provides a durable, retryable audit-delivery queue on an existing SQLite
connection. It is intentionally a primitive, not yet wired into PaperBroker.

## Transaction contract

Call `enqueue_in_transaction` only while the caller's paper-state transaction is
active. The event then commits or rolls back with that state. The outbox does not
commit the caller's transaction.

A worker claims pending events with a short SQLite `BEGIN IMMEDIATE` transaction.
Claims are leased; an expired lease can be reclaimed after worker interruption.
After an idempotent sink accepts an event, the worker acknowledges its event ID.
On transient failure it releases the lease for retry.

Delivery is at-least-once, not exactly-once. Consumers must deduplicate by event_id.
The outbox does not yet rebuild the existing hash-chained JSONL AuditLog or replace it.
PaperBroker integration and restart/recovery tests are required before calling audit
recovery end-to-end complete.

## Safety

- Uses the same SQLite connection supplied by the host.
- Rejects non-finite JSON and naive timestamps.
- No credentials, broker calls, network transport or live execution.
- A sink failure must not change the committed paper order or Guardian nonce.

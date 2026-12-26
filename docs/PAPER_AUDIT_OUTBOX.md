# PaperBroker durable audit delivery

## Transaction boundary

When `PaperBroker` is configured with `SqliteAuditOutbox`, both objects must share the exact `SqliteStore.connection`. A paper submission writes the order state and a stable `paper:submitted:<proposal_id>` audit intent in one SQLite transaction. Guardian-protected submissions additionally consume the signed verdict nonce in that same transaction. A failure before commit rolls back all three records.

## Delivery and recovery

`PaperBroker.drain_audit_outbox()` claims bounded leases, appends each event to the hash-chained `AuditLog` using `record_once(event_id, ...)`, then acknowledges the outbox row. If the process stops after the file append but before acknowledgement, the event can be reclaimed; `record_once` detects its top-level event ID and avoids a duplicate chain entry before the outbox is acknowledged.

Delivery is at-least-once. The audit file and SQLite database are not a single atomic storage system. A crash during a partially written JSONL line can still require operator recovery; this implementation does not claim distributed exactly-once durability or automatic repair of arbitrary file corruption. Audit verification remains fail-closed.

## Scope

Submission, fill/partial-fill, cancel, stop movement and close mutations persist their paper-state snapshot and durable audit intent in one shared SQLite transaction when the outbox is configured. Kill now commits the killed flag, cancellation of all working orders and their ordered audit intents together; resume and reconciliation intents are also persisted through the outbox. In-memory order/position/stop/P&L/kill state is restored if the transaction fails. A reconciliation mismatch persists the protective kill before its mismatch event. Outbox claims use SQLite row insertion order as a tie-breaker when events share the same timestamp, preserving mutation order under a frozen/test clock. No network sink, broker order API or live execution is introduced. Human YES/NO, independent Risk Guardian veto, kill switch, ₹20,00,000 simulated capital and 0.5% planned per-trade risk including estimated costs remain mandatory. Planned risk is not a realized-loss guarantee.

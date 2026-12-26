# PaperBroker durable audit delivery

## Transaction boundary

When `PaperBroker` is configured with `SqliteAuditOutbox`, both objects must share the exact `SqliteStore.connection`. A paper submission writes the order state and a stable `paper:submitted:<proposal_id>` audit intent in one SQLite transaction. Guardian-protected submissions additionally consume the signed verdict nonce in that same transaction. A failure before commit rolls back all three records.

## Delivery and recovery

`PaperBroker.drain_audit_outbox()` claims bounded leases, appends each event to the hash-chained `AuditLog` using `record_once(event_id, ...)`, then acknowledges the outbox row. If the process stops after the file append but before acknowledgement, the event can be reclaimed; `record_once` detects its top-level event ID and avoids a duplicate chain entry before the outbox is acknowledged.

Delivery is at-least-once. The audit file and SQLite database are not a single atomic storage system. A half-written last JSONL line is moved to `audit.jsonl.torn-*` at start-up, an `audit_recovered` entry is added to the chain, and the broker starts killed with protective stops still working until the owner resumes. Any other damage is still refused; this implementation does not claim distributed exactly-once durability or automatic repair of arbitrary file corruption. Audit verification remains fail-closed.

## Scope

Submission, fill/partial-fill, cancel, stop movement and close mutations persist their paper-state snapshot and durable audit intent in one shared SQLite transaction when the outbox is configured. Kill now commits the killed flag, cancellation of all working orders and their ordered audit intents together; resume and reconciliation intents are also persisted through the outbox. For ordinary lifecycle mutations, in-memory order/position/stop/P&L state is restored if the transaction fails. A failed kill is deliberately different: `_killed` remains `True` in the running process, working-order memory is restored to match the rolled-back SQLite snapshot, and `on_quote` refuses to fill any working order while the kill latch is active. New submissions are also rejected. The independent latch below keeps the kill on across a restart. The restart then completes the interrupted kill, and `resume()` cancels any order still working from it instead of reviving it. If the latch cannot be written, the kill still goes to SQLite; if neither can be written, the running process stays killed and the error says the switch may turn off after a restart. `/v1/paper/state` lists the reason for a startup kill in `notices`. A reconciliation mismatch persists the protective kill before its mismatch event. Outbox claims use SQLite row insertion order as a tie-breaker when events share the same timestamp, preserving mutation order under a frozen/test clock. No network sink, broker order API or live execution is introduced. Human YES/NO, independent Risk Guardian veto, kill switch, ₹20,00,000 simulated capital and 0.5% planned per-trade risk including estimated costs remain mandatory. Planned risk is not a realized-loss guarantee.


## Independent emergency kill latch

`EmergencyKillLatch` stores a single fail-closed bit in a dedicated SQLite file and connection, separate from the paper-state/audit-outbox database. When configured on `PaperBroker`, startup checks the latch and forces the in-process kill switch on if the durable latch is tripped. A failed or unreadable latch check rejects broker construction; it is never interpreted as an untripped latch.

`kill()` trips and synchronously persists the independent latch before attempting paper-state cancellation and audit-outbox writes. If the latter transaction rolls back, the independent latch remains tripped across process restart and `on_quote` will not fill rolled-back working orders. `resume()` first persists the paper resume/audit event and only then clears the independent latch. A failed resume keeps the in-process switch on; a restart will still see the latch as tripped unless the explicit reset succeeded.

The latch is an opt-in constructor dependency (`emergency_kill_latch=EmergencyKillLatch(path)`) and must be provisioned on a durable local volume with appropriate filesystem permissions, backup and single-writer operational controls. It is not a broker-side or hardware kill control, and it cannot guarantee protection if the host/storage itself is unavailable or compromised. Production must fail closed when the latch is not configured and must pair it with broker-side order cancellation/reconciliation before any live execution is considered.


## API deployment wiring

The FastAPI paper entrypoint provisions `emergency-kill.sqlite3` in `AKHAND_DATA_DIR` and injects it into `PaperBroker` on startup. The API therefore reloads a tripped latch before accepting paper actions after restart. Keep this file on durable storage with the same access controls and backup policy as the paper database; do not place it on ephemeral container storage. The API closes both SQLite connections on shutdown. This remains paper-only and does not imply broker-side order cancellation.

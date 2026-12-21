# Tamper-evident paper execution audit

`SQLiteExecutionAudit` appends timestamped JSON events to a local SQLite table.
Each event hashes its canonical fields and the previous event hash, producing a
hash chain. Verification detects modified payloads, altered metadata, reordered
links, and broken chain continuity. Events survive process restarts.

Initial scope is deliberately limited: this audit store is not yet wired into
the coordinator's decision path. The next integration step must record both
allowed and denied decisions, approval identity and proposal digest, risk
decision, safety snapshot versions/provenance, and final simulated fill outcome.
The current hash chain is tamper-evident, not tamper-proof: a privileged actor
who can rewrite the whole database can rebuild the chain. It has no external
signature, trusted timestamp, WORM retention, or independent identity proof.
Never treat it as production-grade compliance evidence or as live broker audit.


## Coordinator integration

When configured with an audit store, the paper coordinator appends
execution_denied events for guard and kill-switch denials, execution_authorized
events before the simulated fill, and paper_fill_recorded events after it.
Authorization evidence includes proposal digest, approval decision/approver/time,
risk decision fields, breaker/kill-switch/recovery state, snapshot issues, and
coordinator ID. Fill evidence includes assumed price, instrument, side, size,
and simulated marker.

The coordinator fails closed if the pre-fill audit append fails. The final
fill event is appended after the paper ledger commit; if that append fails,
the simulated fill may already exist and requires reconciliation against the
ledger. This remains paper-only and single-node. Production would need atomic
audit/execution persistence via a transactional outbox, authenticated approval,
signed or externally anchored chain checkpoints, and independent retention.


## Atomic paper-fill outbox

The simulated fill row and its `paper_fill_recorded` hash-chain event now use
the same SQLite `BEGIN IMMEDIATE` transaction. If the audit insert fails,
the fill insert rolls back too. The earlier `execution_authorized` event is
intentionally separate because it records the decision before execution; a
failed fill therefore leaves authorization evidence without a fill event.
A regression test injects an audit-table failure and verifies that no fill is
committed. This is atomic only when the paper ledger and audit store share the
same file-backed SQLite database. It does not provide distributed atomicity,
signed approval identity, WORM retention, or live broker reconciliation.

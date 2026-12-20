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

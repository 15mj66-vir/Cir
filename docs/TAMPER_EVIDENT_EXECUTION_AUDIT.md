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

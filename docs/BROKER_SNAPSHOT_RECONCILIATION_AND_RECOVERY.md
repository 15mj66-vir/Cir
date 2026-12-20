# Broker Snapshot Reconciliation and Controlled Stream Recovery

## Snapshot reconciliation

`reconcile_broker_snapshot` compares the locally persisted normalized order
set with an authoritative broker snapshot. It checks missing/unknown orders,
duplicate client order IDs, and key lifecycle fields including instrument,
side, quantity, status, broker order ID, cumulative fills, average fill price,
and rejection reason.

The function is read-only. A mismatch produces a non-consistent report and
does not modify local order state or stream cursors. It does not infer fills,
repair orders, or place/cancel orders.

## Controlled cursor recovery

A clean snapshot report can carry a broker-provided stream checkpoint. Cursor
reinitialization requires:
- a consistent report with stream ID and non-negative broker sequence;
- an explicit operator identity;
- a timezone-aware confirmation timestamp.

The cursor update and a `broker_stream_recovery_audit` row are committed in
one SQLite transaction. The audit records the previous sequence, new sequence,
operator identity, and confirmation time. An inconsistent report cannot reset
the cursor.

## Operational limitations

The broker adapter must obtain the snapshot and sequence from an authoritative
broker endpoint and establish that the snapshot and stream cursor represent
the same sequence domain and a consistent point in time. A clean comparison
against an incomplete or non-atomic snapshot is not proof of broker state.
The implementation is single-host SQLite and does not connect to Dhan or any
other broker. Operator identity is recorded as supplied; production requires
authenticated identity, authorization, and tamper-resistant audit controls.


A reconciliation result is an in-memory assessment, not a signed proof of broker state. Callers must retain the raw broker snapshot, endpoint response metadata, and adapter provenance in the production evidence store before treating the checkpoint as operationally verified. The current SQLite recovery audit is an operator-action log, not a substitute for that evidence.


## Durable snapshot evidence

`SQLiteBrokerSnapshotEvidenceStore` stores a canonical, sorted representation of each broker order snapshot together with source label, timezone-aware observation time, optional stream checkpoint, order count, and SHA-256 digest. Evidence IDs are unique and records are append-only through the public API. `get_verified` recomputes the digest and checks the stored order count before returning provenance metadata.

Cursor recovery now requires a reconciliation report that references a persisted evidence ID and digest. The evidence record must verify and its stream ID and sequence must match the report. An in-memory-only report cannot authorize cursor reinitialization.

The digest detects accidental or unauthorized content changes only when the digest itself is trusted; it is not a digital signature or WORM guarantee. Production still needs authenticated broker-source identity, immutable/externally anchored evidence, access controls, retention policy, and a verified snapshot-to-stream consistency contract. The source string is caller-supplied and is not independently authenticated.

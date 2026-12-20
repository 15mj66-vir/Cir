# Durable Paper Execution Lease

The paper coordinator can optionally acquire a SQLite-backed execution lease before evaluating its safety gates and submitting a simulated fill.

## Guarantees in this implementation

- A single row in the shared SQLite database represents the current lease owner, fencing token, and expiry.
- Acquisition uses `BEGIN IMMEDIATE`, so concurrent processes contending for the same database serialize their lease acquisition.
- A different owner is denied while the current lease is unexpired.
- Expiry or explicit release allows a new owner to acquire a higher fencing token.
- Renewal requires the same owner and fencing token and refuses expired or superseded leases.
- The paper-fill transaction validates the owner, fencing token, expiry, and persisted kill-switch state in the same SQLite transaction as the fill insert.
- A stale process cannot commit a fill after another owner has acquired a newer fencing token.
- The coordinator releases its lease in a `finally` block, including when a guard denies the proposal.

## Operational boundaries

This is a local, single-host SQLite coordination mechanism, not a distributed consensus service. It assumes all coordinators and the paper ledger use the same file-backed database and a reliable shared clock. It does not protect against host clock rollback, storage corruption, network-filesystem locking defects, or a machine-wide failure model. Do not put the database on an unverified network filesystem or treat this as production broker execution infrastructure.

The current lease is acquired and renewed during the synchronous submit path. A process crash leaves the lease until expiry; recovery then requires a later coordinator to take over with a higher fencing token. Monitor lease age and database health operationally.

All fills remain simulated paper fills. There is no live broker route, exchange fill, or guarantee of realized loss limits. Human YES approval and the independent risk/safety gates remain mandatory.

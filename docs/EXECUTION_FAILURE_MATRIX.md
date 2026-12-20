# Paper Execution Failure Matrix

This matrix describes the implemented paper-only coordinator controls and regression coverage. It is not a live-trading certification.

| Failure or race | Expected behavior | Regression coverage |
|---|---|---|
| Human approval is NO, missing, expired, or mismatched | Deny before ledger insert | execution guard and coordinator tests |
| Risk decision denies or quantity/loss does not match proposal | Deny before ledger insert | execution guard and coordinator tests |
| Market-data breaker is OPEN | Deny before ledger insert | coordinator open-breaker test |
| Recovery consistency is not ready | Deny before ledger insert | coordinator recovery test |
| Safety snapshot is stale, future-dated, or version-regressing | Deny before ledger insert | versioned snapshot coordinator tests |
| Persisted kill switch is TRIPPED before submit | Deny before ledger insert | coordinator and ledger kill-switch tests |
| Kill switch trips after initial coordinator read | Final ledger transaction rejects the fill | kill-switch race test |
| Another coordinator holds an unexpired lease | Competing coordinator is denied | shared-lease coordinator test |
| Lease expires and a new owner takes over | Fencing token advances; stale fill is rejected | lease expiry and stale-fence tests |
| Snapshot provider raises after lease acquisition | Lease is released in finally; retry may proceed after provider recovery | provider-crash recovery test |
| Ledger insert fails | Transaction rolls back; proposal can be retried | ledger rollback test |
| Duplicate proposal ID is submitted | Unique ledger key prevents a second fill | duplicate coordinator and ledger tests |

## Transaction ordering

1. Optionally acquire the shared SQLite lease.
2. Read persisted kill-switch state and obtain safety snapshot.
3. Validate snapshot freshness/version and evaluate approval, risk, breaker, recovery, expiry, and paper-mode gates.
4. Renew the lease.
5. In the ledger's BEGIN IMMEDIATE transaction, revalidate fencing ownership and persisted kill switch, then insert the simulated fill.
6. Release the lease in a finally block.

The ledger transaction is the final local authority for fencing and kill-switch state. A kill-switch trip that commits before the fill transaction is checked blocks that fill. If the fill transaction commits first, the switch cannot retroactively erase that already-recorded paper fill.

## Explicit limitations and production gates

- The lease and ledger are local SQLite mechanisms intended for a single host and a shared file-backed database. They are not distributed consensus.
- Lease expiry relies on caller-supplied timezone-aware timestamps and a trustworthy clock; clock rollback and host/storage failures are not solved.
- Provider reads are not one atomic snapshot with the later ledger write. Critical fencing and kill-switch controls are rechecked inside the ledger transaction, but market data, breaker, and recovery snapshots can change after they are sampled.
- The ledger records assumed paper fills, not exchange acknowledgements, slippage, partial fills, or broker-side positions.
- No live broker route is enabled. Dhan/Angel One/Zerodha/Upstox credentials, exchange connectivity, SEBI registration, broker reconciliation, signed human approvals, operational alerting, and independent production review remain separate prerequisites.
- Passing CI proves only that repository automated tests passed on tested Python versions; it does not certify profitability, loss guarantees, or live execution safety.
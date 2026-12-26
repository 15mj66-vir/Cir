# Paper Exit Idempotency and Atomic Accounting V1

## What changed

Every approved paper exit now carries a unique, nonblank `approval_id`.
The accounting SQLite database stores that ID in
`paper_exit_approval_claims`, with a unique constraint on both approval ID
and exit event ID.

The approval claim, FIFO lot reductions, cash credit and SELL journal event
are committed in one SQLite transaction. If any operation inside that
transaction fails, SQLite rolls back the claim and accounting changes
together. A reused approval ID is rejected even when the caller changes the
exit price, costs or timestamp, and the protection survives process restart.

## Audit recovery

The audit journal remains a separate SQLite database, so a single ACID
transaction cannot span both databases. The exit intent is written before the
accounting transaction and the simulated outcome after it. If the process
crashes after accounting commits but before the audit outcome is appended,
restart inspection detects the persisted accounting claim without its
matching `PAPER_EXIT_SIMULATED` audit event and returns `BLOCKED`.

This is deliberate fail-closed behavior. It does not automatically replay the
exit or release the approval. Manual reconciliation is required.

## Example

```python
approval = PaperExitApproval(
    proposal_id="position-123",
    decision="YES",
    authorized=True,
    approval_id="user-confirmation-unique-id",
)
```

The `approval_id` must be unique per explicit exit approval and persisted by
the caller. Reuse is prohibited. The feature remains paper-only and does not
connect to a broker, obtain live prices or submit orders.

## Tests

Coverage includes single-use approval across restart, changed-input replay,
duplicate exit protection, validation failure before transaction, accounting
reconciliation and restart detection when the audit outcome is missing.

# Paper Exit Approval & Accounting V1

## Flow

1. The kill-switch controller emits a review-only `PaperExitProposal`.
2. A caller supplies a position-bound `PaperExitApproval` with explicit YES.
3. The caller supplies an exit price, brokerage, other costs and timezone-aware
   timestamp. No price feed is queried.
4. The service checks the open paper quantity and posts a FIFO SELL event to
   `PaperAccountingLedger`.
5. The result records the realized P&L and can be anchored in the audit hash chain.

## Safety

- NO, missing, stale, mismatched or already-executed approvals are rejected.
- Exit quantity cannot exceed the open paper position.
- An exit proposal alone never changes accounting.
- A posted exit is a paper accounting simulation, not a broker execution.
- Caller-supplied price is not a guaranteed market fill price.
- No live order, broker API, or market data access is implemented.

## Example

```python
result = simulate_approved_paper_exit(
    proposal,
    PaperExitApproval(proposal.position_id, "YES", True),
    exit_price=caller_supplied_price,
    brokerage=caller_supplied_brokerage,
    other_costs=caller_supplied_costs,
    occurred_at=timestamp,
    accounting=paper_accounting,
    audit_trail=paper_audit,
)
```

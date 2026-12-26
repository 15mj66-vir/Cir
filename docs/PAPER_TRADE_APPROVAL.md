# Explicit paper-trade YES/NO approval

The approval module is a policy and audit-record boundary, not an execution
adapter.

## Flow

1. The historical readiness, reconciliation, covariance and capital-allocation
   gates produce a constrained paper-only proposal.
2. `create_paper_trade_approval_request` creates a content-bound request for
   one asset allocation. Its fingerprint covers the allocation amount, planned
   risk, capital, reconciliation report IDs and dataset batch IDs.
3. The user must explicitly decide `YES` or `NO`.
4. `record_paper_trade_decision` checks that the displayed proposal fingerprint
   still matches and records the decision with a timezone-aware UTC timestamp.
5. YES produces an authorization receipt; NO produces a declined receipt.
   Both receipts explicitly have `executed=False`.

A changed proposal invalidates the old request. Missing, blocked or non-paper
proposals cannot be sent for approval. The module does not submit orders,
connect to a broker, persist credentials, or imply that approval itself
executes a paper trade. A separate paper execution adapter would need to
consume a valid YES receipt and independently re-check risk immediately before
any simulated fill. Live execution is out of scope and remains disabled.

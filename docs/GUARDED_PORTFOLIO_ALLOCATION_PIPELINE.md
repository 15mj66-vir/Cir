# End-to-end guarded portfolio allocation

The new `build_guarded_reconciled_capital_allocation` function composes the
existing audited allocation pipeline with the independent Risk Guardian.

## Gate sequence

1. Historical readiness, reconciliation report identity and dataset lineage
   are validated by the existing primary gate.
2. The primary capital allocator proposes a paper allocation subject to cash,
   liquidity, concentration, gross exposure and planned-risk limits.
3. The independent Risk Guardian checks sector concentration, correlated
   clusters, covariance VaR, expected shortfall and any supplied explicit
   scenario losses. It can scale allocations or veto the proposal.
4. Every scaled proposal is re-evaluated against the primary portfolio risk
   limits using the existing positions plus the adjusted proposed positions.
5. The final proposal carries the Guardian report and a
   `risk_guardian_passed` flag.

A Guardian veto returns a blocked allocation with no asset allocations. A
post-scaling primary risk failure also blocks the final proposal. The Guardian
does not submit orders or authorize execution.

## Approval integration

`create_paper_trade_approval_request` now requires
`risk_guardian_passed=True`. The content fingerprint includes the Guardian
clearance flag, veto evidence and scaling factors so an approval request is
bound to the reviewed risk-adjusted proposal. A changed proposal requires a
new YES/NO decision.

## Safety boundary

All proposals remain paper-only. Explicit user YES/NO approval is mandatory.
A YES receipt records authorization only; it does not place a live order.
Risk models and stress scenarios cannot guarantee maximum realized loss.

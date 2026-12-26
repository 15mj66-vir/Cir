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
   When no stress report is supplied, the gate builds covariance stress
   internally from existing market values plus the primary proposed allocation.
   Invested weights are measured against total capital; residual cash remains
   uninvested and is not silently normalized into risky assets. A supplied
   report is accepted only when its type, capital, asset set and exact portfolio
   weights match the combined holdings and proposal.
4. Every scaled proposal is re-evaluated against the primary portfolio risk
   limits using the existing positions plus the adjusted proposed positions.
5. The gate rebuilds covariance stress from the final scaled allocation and
   existing holdings, then checks final VaR and expected shortfall limits.
6. The final proposal carries both the Guardian report and the final
   `covariance_stress_report`, plus a `risk_guardian_passed` flag.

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

Incomplete or malformed covariance matrices fail closed. The covariance model
uses the analytics sample covariance and a zero-mean multivariate-normal
sensitivity assumption; it is not a forecast and does not replace explicit gap
or liquidity stress scenarios.

The final covariance report is distinct from the pre-scaling Guardian input:
its weights represent the adjusted allocation plus existing positions, with
uninvested capital retained as cash. A final covariance breach blocks the
allocation even if the earlier Guardian stage passed.

## Composite stress controls

The covariance stress builder also supports explicit volatility and correlation
shocks. The volatility multiplier scales asset standard deviations; the
correlation stress fraction moves every pairwise correlation toward +1 while
preserving the original marginal volatilities before applying the multiplier.
The resulting matrix must still pass the positive-semidefinite check.

Deterministic gap scenarios can include per-asset liquidity haircuts. These
haircuts are added as conservative unwind-loss amounts based on absolute
position exposure; they are not market-impact estimates unless calibrated with
validated liquidity data. Scenario inputs remain explicit rather than being
invented by the gate.

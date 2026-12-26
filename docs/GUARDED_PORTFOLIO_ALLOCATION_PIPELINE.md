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

## Empirical historical downside scenarios

`build_historical_stress_scenarios` creates per-asset marginal downside
scenarios from the aligned return series already held by converged portfolio
analytics. Default confidence levels are 95% and 99%. Each asset uses its
empirical lower-tail return; positive tail values are floored at zero because
these are downside-only shocks. The scenarios can be passed to the explicit
scenario evaluator / Risk Guardian, optionally with validated per-asset
liquidity haircuts.

These are deliberately labelled *marginal-tail* scenarios: each asset's tail
observation may come from a different historical date, so the combined shock
is a conservative constructed scenario, not a claim that all shocks occurred
together. At least 20 aligned observations are required. The source data must
already have passed the two-source reconciliation and readiness gates. This
does not establish that the sample is representative or that future losses
are bounded by historical outcomes.

## Historical downside stress in the allocation gate

The guarded allocation gate now automatically derives 95% and 99% empirical
marginal-tail scenarios from the same converged analytics return series that
passed the historical readiness and two-source reconciliation checks. It
evaluates those shocks against existing holdings plus the initial proposed
allocation and sends the results to the Risk Guardian alongside any explicit
caller-provided scenarios.

After Guardian scaling, the gate evaluates the historical scenarios again
against the final adjusted exposure. A final scenario loss above the configured
Guardian stress-loss fraction blocks the allocation. The final scenario
results are exposed on the gated result for audit. No historical tail is
treated as a guaranteed maximum loss or as a substitute for gap, liquidity,
and forward-looking stress tests.

## Portfolio risk attribution

The final guarded result now includes `risk_attribution` computed from the
final covariance stress weights. The attribution uses Euler decomposition:
asset variance contributions sum to portfolio variance, volatility
contributions sum to portfolio volatility, and parametric VaR / expected
shortfall contributions sum to their corresponding portfolio totals.

The report also exposes marginal volatility per unit of capital weight,
signed contribution fractions, standalone variance, and the covariance
interaction effect versus a diagonal-only portfolio. Negative asset
contributions are possible when an asset diversifies the portfolio. These are
local model sensitivities, not promises that reducing a position by a given
amount will realize the displayed risk reduction; costs, nonlinear options
exposures, changing correlations, and execution effects require separate
models.

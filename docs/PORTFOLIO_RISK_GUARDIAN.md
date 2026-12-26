# Independent Portfolio Risk Guardian

`evaluate_risk_guardian` is a second, independent gate after the primary
historical-data/readiness and capital-allocation checks. It does not replace
those checks and it does not submit orders.

## Controls

- Sector concentration: scales proposed allocations when a sector exceeds the
  configured share of capital.
- Correlation concentration: identifies connected groups of assets whose
  absolute pairwise correlation meets the configured threshold, then scales
  the group's combined proposal to its concentration ceiling.
- Parametric tail risk: vetoes the proposal if covariance VaR or expected
  shortfall exceeds the configured fraction of capital.
- Explicit scenario risk: vetoes when any caller-supplied stress scenario
  exceeds the configured loss fraction.
- Fail-closed behavior: blocked primary allocations, incomplete sector
  mappings, invalid correlations, and unconverged analytics are rejected.

## Output and next gate

The report contains original and adjusted amounts, scaling factors, sector
weights, correlated clusters, warnings and veto reasons. A veto returns no
adjusted allocation. A scaled proposal must be sent back through the primary
capital-allocation/risk gate before approval; this Guardian does not itself
authorize execution.

## Limitations

Correlation is estimated from the historical analytics sample and can change
abruptly. A high-correlation cluster is a conservative exposure grouping, not
a causal relationship. Parametric VaR/expected shortfall rely on the normal
covariance model and can understate tail events. Explicit scenario losses
remain caller-supplied and do not guarantee maximum realized loss. All
outputs are paper/research only and require explicit YES/NO user approval
before any paper execution.

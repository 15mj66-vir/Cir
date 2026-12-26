# Portfolio stress testing

`evaluate_stress_scenarios` applies explicit, user-supplied simple-return
shocks to signed position market values. Positive exposure is long; negative
exposure is short. Each scenario must cover exactly the held-asset set. Missing
shocks are rejected rather than filled or inferred.

For each scenario the engine reports asset-level P&L, aggregate P&L, loss
amount, loss as a fraction of stated capital, and whether the scenario reaches
the 1.5% emergency drawdown trigger.

## Boundaries

- Scenarios are hypothetical what-if inputs, not forecasts.
- Stress loss is not a guaranteed maximum loss.
- This module does not fetch prices, infer correlations, net complex derivatives,
  calculate option Greeks, estimate liquidity impact, or submit orders.
- Scenario outputs are not a trade approval. Paper trading remains subject to
  the separate explicit YES/NO approval gate; live execution remains disabled.

# Portfolio performance attribution

`attribute_portfolio_performance` decomposes a single portfolio measurement
period into beginning-weighted asset contributions:

`contribution(asset) = beginning_weight(asset) × asset_return(asset)`

The sum of contributions is the portfolio return under the supplied
beginning-of-period weights. Asset returns and weights must describe the same
period and exactly the same asset universe. Weights must be long-only and sum
to 100%; missing data is rejected, never forward-filled or inferred.

Benchmark-relative active return is calculated only when an explicit,
period-matched benchmark return is supplied. This is a single-period
contribution decomposition, not a full Brinson-Fachler attribution model:
sector allocation, security selection, interaction effects, cash flows, fees,
taxes and intra-period rebalancing are not inferred.

The module is analytics-only. It does not source prices or benchmark data,
recommend trades, or execute orders. Paper trade approval remains a separate
explicit YES/NO step; live execution remains disabled.

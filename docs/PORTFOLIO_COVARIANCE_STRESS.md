# Portfolio covariance risk attribution and Monte Carlo stress

The existing explicit-shock stress engine is extended with covariance-based
risk contribution and reproducible Monte Carlo sensitivity analysis.

## Risk contribution

`build_covariance_stress_report` uses the sample covariance matrix from
`PortfolioAnalytics` and an explicit long-only portfolio weight vector.
For asset i, variance contribution is:

`weight_i * (covariance_matrix * weights)_i`

Contributions sum to portfolio variance. Volatility contribution divides each
asset variance contribution by portfolio volatility; these contributions sum
to portfolio volatility. Negative contributions can occur when an asset
hedges portfolio covariance and are not automatically errors.

## Parametric and Monte Carlo tail sensitivity

The report includes parametric normal VaR and expected shortfall plus
Monte Carlo VaR and expected shortfall at a caller-selected confidence level.
The simulation uses a multivariate normal model, zero expected return, the
sample per-period covariance matrix, square-root-of-time horizon scaling and a
caller-selected seed. It requires a positive-semidefinite covariance matrix.

## Important limitations

- Normality can understate fat tails, jumps, volatility clustering and
  correlation breakdown. Monte Carlo results are model-dependent sensitivities,
  not forecasts, guarantees or a maximum-loss promise.
- Historical gap, crash, circuit-breaker and liquidity scenarios must still be
  supplied explicitly through `evaluate_stress_scenarios`.
- The covariance is only as representative as the validated historical sample.
  It is not a live covariance estimate.
- The function does not create orders, adjust positions or authorize trading.
  Existing emergency drawdown and capital-allocation controls remain separate
  fail-closed gates.

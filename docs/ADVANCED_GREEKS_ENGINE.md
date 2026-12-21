# Advanced Greeks Engine

## Scope
The advanced layer extends the European Black-Scholes-Merton core using finite differences. It is a numerical research implementation, not an exchange quote or broker risk calculator.

## Higher-order sensitivities
- **Vanna**: change in Delta as implied volatility changes (also dVega/dSpot).
- **Volga / Vomma**: change in Vega as implied volatility changes.
- **Charm**: change in Delta as calendar time passes.
- **Veta**: change in Vega as calendar time passes.
- **Color**: change in Gamma as calendar time passes.
- **Speed**: change in Gamma as spot changes.
- **Zomma**: change in Gamma as implied volatility changes.
- **Ultima**: third-order volatility sensitivity (change in Volga as volatility changes).
- **Dual Delta / Dual Gamma**: first/second strike sensitivities of option value.

## Numerical controls
The module uses central finite differences, configurable bumps and a half-bump sensitivity diagnostic. Higher-order derivatives are sensitive to bump choice, rounding, stale inputs and model assumptions. Compare multiple bump sizes and, before production, validate against independent analytic/reference implementations.

## Important model limitations
- European BSM assumptions; not a full model for American-style exercise or all Indian index/stock option contract features.
- Constant volatility/rates/dividend yield assumptions; no smile dynamics or stochastic volatility.
- Greeks are per model input units; theta/charm/veta/color are per year of calendar time elapsed, Vega is per 1.00 volatility change.
- Does not include portfolio aggregation, broker margin, transaction costs, market microstructure, early exercise/assignment or live market data.
- Near expiry and extreme moneyness can make finite-difference higher-order Greeks unstable. Reject or flag unstable results.
- Not a standalone trading signal. Risk Guardian and paper validation remain mandatory.

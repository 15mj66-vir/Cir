# Market Regime Intelligence — Phase 1

## Classification model

The first slice exposes two independent axes:

### Trend
- `bullish`
- `bearish`
- `sideways`
- `unknown`

### Volatility
- `low`
- `normal`
- `high`
- `unknown`

Keeping these axes independent allows states such as bearish/high-volatility
or bullish/low-volatility without forcing them into one mutually exclusive label.

## Inputs

The classifier consumes caller-supplied features:
- Directional bias in [-1, 1].
- Trend strength in [0, 1].
- Realized volatility as a non-negative decimal over a caller-defined horizon.
- Observation count and minimum required sample count.
- Explicit trend and volatility thresholds.

The engine does not calculate these features from raw bars in this phase.
Thresholds are configuration parameters, not universal constants. Feature
horizon, annualization, instrument and timeframe must be recorded by the caller.

## Fail-closed behaviour

- Insufficient observations produce unknown states.
- Missing trend features make trend unknown without invalidating an available
  volatility classification, and vice versa.
- NaN, infinity, booleans in numeric fields, invalid ranges and inconsistent
  thresholds are rejected.
- No future bars or incomplete-bar assumptions are introduced by this module.

## Integration gates

Before using regime labels to compare strategy performance:
1. Derive features from completed bars only.
2. Version the feature definitions, lookback windows and thresholds.
3. Record instrument, timeframe, market session and source/data hash.
4. Use point-in-time regime labels in historical replay; prohibit look-ahead.
5. Report fold and regime sample counts; mark sparse regimes inconclusive.
6. Keep strategy selection separate from regime classification and require
   out-of-sample and paper-forward evidence.

## Limitations and safety

This is a deterministic classification contract, not a validated market model.
It does not forecast prices, assign probabilities, optimize strategies, rank
candidates or authorize trades. Synthetic tests validate code behaviour only.
Research/paper only; no broker access, order placement, deployment or live
execution. Human YES/NO approval, independent Risk Guardian veto and kill
switch remain mandatory.

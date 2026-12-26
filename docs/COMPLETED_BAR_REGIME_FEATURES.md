# Completed-Bar Market Regime Features

## Purpose

This module derives the three inputs consumed by the two-axis market regime
classifier: directional bias, trend strength, and realized volatility. It
operates only on caller-supplied OHLC rows and does not connect to a broker,
market-data vendor, or execution system.

## Input contract

- Rows are ordered oldest to newest.
- Every row represents a completed bar; the caller must not pass a forming
  candle.
- Each row contains numeric, finite high, low, and close values.
- Low must not exceed high; close must lie within the high/low range and be
  positive.
- At least lookback + 1 bars are required. Default lookback is 20.

The module selects only the final lookback + 1 rows. It does not sort rows,
infer timestamps, or silently repair invalid data. Chronological order and
completion status are caller responsibilities and must be established by the
upstream data validator.

## Feature definitions

For each adjacent pair of closes, calculate the close-to-close log return
r_t = ln(C_t / C_(t-1)).

- Directional bias = sum of returns / sum of absolute returns, in [-1, 1].
- Trend strength = absolute directional bias, in [0, 1].
- Realized volatility = sample standard deviation of the per-bar log returns.

Volatility is per bar and not annualized. Do not compare values across
different timeframes without explicit, justified normalization. The zero-move
window returns zero bias and zero trend strength.

## Leakage and operational safeguards

The feature function uses no bar after the final supplied row. However, it
cannot independently prove that the rows are chronological or that the last
bar was complete. The upstream connector must provide completion metadata,
exchange session context, instrument/timeframe identity, and immutable data
hashes. Historical replay must reconstruct the same point-in-time inputs.

Do not treat default classifier thresholds as calibrated universal constants.
Threshold calibration, regime transition logic, multi-instrument validation,
and regime-conditioned strategy evidence remain separate work. These features
are descriptive; they are not forecasts, trade signals, profitability claims,
or permission to promote a strategy.

No broker access, order placement, live execution, or automatic strategy
promotion is implemented.

# Regime Transition Tracker

## Scope

A deterministic debounce layer for ordered outputs from the two-axis market
regime classifier. Trend and volatility remain independent dimensions. It
emits an initial-regime event or a transition event only after the same fully
classified pair has appeared for a configured number of consecutive snapshots.

## Contract

- Input snapshots must be strictly chronological and carry ISO-8601 timezone-aware timestamps.
- Trend values: bullish, bearish, sideways, unknown.
- Volatility values: low, normal, high, unknown.
- Unknown on either axis breaks a pending candidate; it does not overwrite the last confirmed regime.
- Default confirmation count is two. This is an operational debounce parameter, not a statistically calibrated confidence level.
- The event effective_at is the first timestamp in the confirming run; confirmed_at is the timestamp at which the confirmation count is reached.

## Limitations and safety

The tracker does not establish whether upstream bars were completed, whether timestamps are exchange-session valid, or whether the classifier thresholds are calibrated. Those checks remain upstream responsibilities. Confirmation filtering reduces one-snapshot flips but does not prove that a transition is genuine or eliminate false transitions.

No forecasting, trade signal, strategy ranking/promotion, broker access, order placement, or live execution is included. Events are descriptive research records only.

# Walk-forward validation contract

## Current engine behaviour

`walk_forward` selects parameters using only each chronological training slice. The selected parameters are then evaluated on the following unseen slice. The strategy's lookback bars immediately before the test boundary are passed only as warm-up context; the first test signal is generated on the first test bar's close and is filled no earlier than the next bar's open. The existing event-driven backtest also evaluates signals on completed bars and applies a newly calculated trailing stop from the next bar.

A regression test mutates future bars after the first two training windows and verifies that their selected parameters and training scores remain unchanged.

## Limitations — not a full leakage-proof research protocol

- This is chronological expanding/rolling walk-forward, not purged or embargoed cross-validation.
- The current engine does not automatically detect overlapping labels or strategy-specific information horizons.
- It does not adjust for the number of strategy/parameter trials, multiple testing, or data-snooping/selection bias.
- It does not provide a Monte Carlo or bootstrap confidence interval in this function.
- Results are only as reliable as point-in-time data, instrument-master history, corporate-action handling, expiry mapping, costs, slippage and liquidity assumptions supplied by the caller.
- Index option spreads require point-in-time option-chain/contract replay; underlying OHLCV futures backtests cannot validate option-spread edge.
- Synthetic fixtures validate code behaviour only and are not evidence of market profitability.

## Promotion rule

A candidate remains research-only until reproducible net-of-cost out-of-sample results, robustness checks, independent review and paper-forward evidence are available. Failed, inconclusive and blocked candidates must remain visible. No fixed strategy-count target or win-rate-only ranking is permitted. No automatic live promotion is allowed.

## Safety

Research and paper only. Preserve ₹20,00,000 simulated capital, planned risk no greater than 0.5% per trade including estimated costs, explicit human YES/NO for every entry, independent Risk Guardian veto and kill switch. Planned risk is not a guarantee of realized maximum loss.

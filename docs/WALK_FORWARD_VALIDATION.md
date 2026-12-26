# Walk-forward validation contract

## Current engine behaviour

`walk_forward` selects parameters using only each chronological training slice. The selected parameters are then evaluated on the following unseen window. Strategy lookback bars immediately before the test boundary are supplied only as warm-up context; the first test signal is generated on a completed test bar and filled no earlier than the next bar's open.

## Purge and embargo controls

- `purge_bars` excludes the final N observations of each training window from parameter selection.
- `embargo_bars` skips N observations after a test window before the next fold begins.
- Both default to zero to preserve existing results; negative values and a purge that removes the whole training window are rejected.
- These are explicit bar-count controls, not automatic label-horizon detection. The caller must choose values appropriate to the instrument, timeframe, holding period and target construction.
- The test window itself remains unseen during parameter selection. Warm-up context is used only to initialize the strategy before the first test signal.

## Remaining limitations

- This is chronological rolling walk-forward with optional purge/embargo, not a complete combinatorial purged cross-validation implementation.
- The engine does not automatically infer overlapping labels or strategy-specific information horizons.
- It does not correct for multiple testing, data snooping or the number of candidate/parameter trials.
- No Monte Carlo or bootstrap confidence interval is produced here.
- Results depend on point-in-time data, instrument-master history, corporate actions, expiry mapping, costs, slippage and liquidity assumptions supplied by the caller.
- Index option spreads require point-in-time option-chain/contract replay; underlying OHLCV backtests cannot validate option-spread edge.
- Synthetic fixtures validate code behaviour only, not market profitability.

## Promotion rule

A candidate remains research-only until reproducible net-of-cost out-of-sample results, robustness checks, independent review and paper-forward evidence are available. Failed, inconclusive and blocked candidates remain visible. No fixed strategy-count ceiling or win-rate-only ranking is permitted. No automatic live promotion is allowed.

## Safety

Research and paper only. Preserve ₹20,00,000 simulated capital, planned risk no greater than 0.5% per trade including estimated costs, explicit human YES/NO for every entry, independent Risk Guardian veto and kill switch. Planned risk is not a guarantee of realized maximum loss.

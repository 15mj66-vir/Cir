# Walk-Forward Robustness Summary — Phase 1

## Purpose

Summarize consistency across chronological out-of-sample test folds using
fold-level net returns. Each fold is evaluated independently with the shared
strategy performance metric contract; the summary then reports the distribution
of fold outcomes.

## Required fold fields

- Unique `fold_id`.
- Timezone-aware ISO-8601 `test_start` and `test_end`.
- Chronologically ordered `net_returns` after modeled fees, taxes, spread
  and slippage.

Folds must be strictly chronological and non-overlapping. Gaps are permitted
for embargo windows. Each return series must satisfy the shared performance
module's finite-return and greater-than-minus-100-percent constraints.

## Summary outputs

- Number of folds and fraction with positive compounded net return.
- Median and mean fold compounded net return.
- Sample standard deviation of fold compounded returns (null for one fold).
- Best and worst fold compounded net return.
- Median fold mean net return.
- Worst observed fold maximum drawdown.
- Full per-fold metric details for auditability.

## Interpretation and limitations

- Fold count is not assumed to represent independent observations.
- Positive-fold fraction is descriptive and is not a statistical significance test.
- Fold-level returns may be dependent due to overlapping market regimes,
  instruments, strategy versions or shared data.
- This summary does not produce confidence intervals, bootstrap/Monte Carlo
  estimates, parameter stability, regime labels or benchmark-relative metrics.
- Caller-supplied dates and returns are not independently reconciled to
  exchange calendars or trade-level fills.
- Results inherit all point-in-time data, cost, slippage, liquidity, corporate
  action, contract and execution assumptions.
- No ranking or automatic promotion decision is made.

## Next gates

1. Bind folds to immutable backtest run IDs, strategy versions and data hashes.
2. Add fold parameter stability and regime coverage summaries.
3. Add block-bootstrap or other dependence-aware uncertainty estimates.
4. Apply multiple-testing correction across the full candidate/parameter universe.
5. Require independent review and paper-forward evidence before any governance
   decision. Never infer profitability from synthetic fixtures or a single metric.

## Safety

Research and paper only. No broker access, order placement, capital allocation,
deployment or live trading. Human YES/NO approval, independent Risk Guardian
veto and kill switch remain mandatory for any future paper entry workflow.

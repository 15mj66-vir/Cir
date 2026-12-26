# Strategy Performance Metrics — Phase 1

## Input contract

The calculator accepts an ordered sequence of decimal **net returns**. The caller
must establish that returns are chronological and net of the modeled fees,
taxes, spread and slippage. The module does not independently verify fills,
prices, data entitlement, execution costs or source provenance.

A return of `0.01` represents +1%; `-1.0` and lower are rejected because
compounded equity cannot remain positive under this simple return convention.

## Metrics

- Observation count and win rate (zero returns are not wins).
- Arithmetic mean net return and compounded cumulative net return.
- Profit factor from sums of positive and negative net returns.
- Sample standard deviation and downside deviation against a zero MAR.
- Sharpe and Sortino per observation.
- Maximum drawdown from the chronological compounded equity curve.
- Optional annualized Sharpe/Sortino, only when the caller supplies a valid
  periods-per-year value for the actual observation frequency.

Undefined ratios are represented as `null`, not infinity or a fabricated zero.
Profit factor is `null` when there are gains but no losses, and zero when
neither gains nor losses exist.

## Important limitations

- These are descriptive metrics, not proof of a repeatable trading edge.
- Annualization is mathematically supplied by the caller; an incorrect
  observation frequency makes annualized ratios misleading.
- The Sharpe calculation uses a zero risk-free rate and sample standard
  deviation; Sortino uses zero minimum acceptable return.
- Maximum drawdown depends on the supplied ordering and does not model
  intratrade excursions, gaps, margin calls or liquidation.
- No confidence intervals, regime analysis, benchmark-relative returns,
  portfolio aggregation, multiple-testing correction or walk-forward split
  validation are implemented in this phase.
- Metrics must be accompanied by data period, sample size, instrument,
  strategy version, costs, provenance and out-of-sample status before review.
- No strategy ranking or promotion decision is made here.

## Safety

Research-only calculations. No broker access, order placement, position sizing,
capital allocation, deployment or live trading. Human YES/NO approval, Risk
Guardian veto and kill-switch requirements remain unchanged.

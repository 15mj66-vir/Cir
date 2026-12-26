# Portfolio Backtesting — Buy and Hold

The portfolio backtest accepts only caller-supplied `PriceObservation` records from a separately validated historical data pipeline. It does not fetch data, invent bars, fill missing timestamps, interpolate, or place orders.

## Method

- Uses the exact UTC-normalized intersection of timestamps across every asset.
- Requires at least three common price observations.
- Invests the initial capital once using explicit long-only weights that sum to one.
- Holds fixed units; weights drift naturally as asset prices change. No implicit rebalancing.
- Computes the equity curve, simple period returns, annualized sample volatility, and peak-to-trough maximum drawdown.
- Benchmark return is included only when an explicit benchmark series exactly matches portfolio timestamps.
- Sharpe ratio is omitted unless the caller supplies a per-period risk-free return; it is also omitted when sample variance is zero.

## Limitations and safety

Returns are gross of transaction costs, taxes, slippage, and market impact. The engine is a deterministic research calculation, not a forecast, execution simulator, or proof of future performance. It does not submit live or paper orders. Any later integration with paper execution must retain the separate approval gate and risk controls.


## Validated historical-store adapter

load_price_observations_from_store converts closes from one explicitly named source into backtest observations. It reads only batches marked both research-eligible and signal-eligible, and fails closed if the requested source range contains any ineligible batch or no bars. The adapter does not silently combine sources. Where policy requires independent-source confirmation, callers must also require a passing reconcile_historical_sources report for the same instrument, interval and covered timestamps before treating the run as multi-source validated. The reconciliation report is not yet persisted in the SQLite store, so that gate remains an explicit orchestration responsibility.


## Reconciliation-gated orchestration

`backtest_reconciled_store_sources` requires one successful independent-source reconciliation report for every portfolio asset. The report must identify the exact primary and secondary source names, contain no unmatched timestamps, discrepancies or unresolved reasons, and report a matched-bar count equal to the two signal-eligible source series loaded from the store. The orchestration then confirms exact timestamp equality between the stored sources and runs the deterministic backtest using the primary source series only. It never averages source prices. A failed or mismatched reconciliation blocks the run. This is a code-level gate; upstream callers must generate the reconciliation reports from the actual same instrument, interval and requested time range.

The reconciliation report is bound to the instrument identifier, interval in seconds, and the complete ordered list of matched UTC timestamps. The orchestrator checks all three against the stored series, in addition to source identities and matched-bar count; a report from another instrument or date range cannot be reused merely because its row count happens to match.


## Data readiness report

The portfolio_readiness module builds a per-asset and portfolio-level readiness report from the historical store and per-asset reconciliation reports. It exposes source bar counts, matched bars, source agreement, signal eligibility, readiness, and explicit blocking reasons in a JSON-compatible dictionary. If a separately verified expected timestamp schedule is supplied, it also reports missing timestamps for each source and blocks readiness when coverage is incomplete. Without that schedule, the report does not infer exchange sessions, holidays, or expected bars; it only checks stored-source alignment and reconciliation scope. A ready report is a data-readiness gate, not a profitability claim or a live-trading authorization.


## Portfolio data-quality dashboard summary

`build_portfolio_data_quality_dashboard` converts the readiness report into a compact portfolio snapshot for a dashboard or downloadable JSON audit. It summarizes total, ready and blocked assets; signal-eligible assets; source disagreements; assets with an explicit expected schedule; and missing bars by source. Per-asset rows retain instrument identity, bar counts, source agreement, readiness, reasons and coverage fractions when an expected schedule exists. Coverage is deliberately `null` when no verified expected schedule was supplied; the dashboard does not invent a denominator. The summary cannot upgrade an asset's readiness or override the underlying fail-closed backtest gate.

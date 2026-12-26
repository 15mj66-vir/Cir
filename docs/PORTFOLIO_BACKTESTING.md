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

# Persistent equity curve and risk-adjusted performance

This stage adds an append-only SQLite store for timestamped paper equity
snapshots and expands performance reporting. Equity capture is blocked unless
the source paper accounting journal reconciles.

## Equity snapshots

`PaperEquityCurveStore.capture()` reads the cash and marked position value
from `PaperAccountingLedger`, checks its cash/quantity journal reconciliation,
and persists cash, market value, total equity, realized P&L and unrealized P&L.
Snapshot IDs and UTC timestamps are unique. The store can be reopened after a
process restart to recover the saved curve.

Marks must be supplied by the caller; this module does not fetch live or
historical prices. Omitting a mark uses the accounting lot cost basis and is
not represented as a current market price.

## Performance and risk metrics

The performance report now includes:
- Daily, weekly and monthly return buckets based on supplied equity observations.
- Annualized Sharpe and Sortino ratios using caller-specified observation
  cadence and annual risk-free rate.
- Calmar ratio using annualized return and maximum drawdown.
- Benchmark return and strategy excess return when benchmark start/end
  timestamps match the strategy curve.
- Existing closed-trade win rate, profit factor, gross profit/loss and
  average win/loss.

## Interpretation and limitations

Risk ratios depend on the equity observation cadence and chosen annualization
factor. They are descriptive statistics, not predictions. Benchmark alignment
currently validates matching start/end timestamps; callers remain responsible
for selecting a comparable benchmark and matching valuation conventions.
Daily/weekly/monthly returns are computed from the last supplied observation
in each calendar bucket; they do not synthesize missing sessions.

The equity curve is captured only when the caller invokes capture; automated
end-of-day scheduling, exchange calendar integration, sector/asset attribution,
cash-flow-adjusted TWR/IRR, corporate actions and external statement
reconciliation remain future work. Everything remains paper-only.

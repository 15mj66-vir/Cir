# Paper portfolio reconciliation and performance

This stage adds journal reconciliation and deterministic performance metrics.
Both operate on paper-only records and caller-supplied equity observations.

## Accounting reconciliation

`PaperAccountingLedger.reconcile()` recomputes expected cash from the event
journal and expected open quantities from BUY/SELL events. It compares those
values with the stored cash balance and remaining FIFO lots. It returns a
structured report with expected and recorded balances, event count, and
explicit errors. Any mismatch makes `reconciled=False`; consumers should
block portfolio reporting or new simulated risk until investigated.

## Performance metrics

`calculate_paper_performance()` accepts a strictly chronological sequence of
timezone-aware equity observations and net P&L values for fully closed trades.
It calculates:

- Total return fraction from initial to ending equity.
- Maximum peak-to-trough drawdown across supplied observations.
- Closed trade count and win-rate fraction.
- Gross profit, gross loss, profit factor, average win and average loss.

No losing trades means profit factor is reported as `None`, not infinity.
No closed trades means win rate and trade averages are `None`. An empty equity
curve leaves ending equity equal to initial equity and return at zero.

## Important limits

- The equity curve is not automatically captured or scheduled; callers must
  supply timestamped equity observations.
- Trade P&L inputs must be net of all applicable costs and include closed
  trades only.
- The ledger reconciliation currently checks cash and quantity, not independent
  broker statements or the separate order-lifecycle database.
- Tax/statutory charges, dividends, corporate actions, deposits/withdrawals,
  margin and short positions remain outside this paper-only accounting scope.
- These metrics are descriptive historical measurements, not predictions or
  guarantees of future returns.

# Paper cash and position accounting

`PaperAccountingLedger` adds a separate SQLite-backed accounting journal for
paper-only fills. It does not access market data or brokers.

## Accounting rules

- A simulated BUY debits notional plus slippage, brokerage and other supplied
  costs from paper cash.
- Buy-side costs are capitalized into the FIFO lot's unit cost basis.
- A SELL closes available quantity using FIFO lots, credits proceeds net of
  supplied sell costs, and records realized P&L net of both buy and sell costs.
- Open lots are valued using explicit caller-supplied marks. When a mark is
  omitted, the lot's cost basis is used; this is a neutral fallback, not a
  current market price.
- Snapshots expose remaining quantity and weighted average cost per asset.
- `trade_pnl_attribution()` exposes each closed SELL event's FIFO-net realized
  P&L, quantity, gross proceeds, costs and timestamp.
- `daily_reconciliation()` groups UTC-day BUY/SELL counts, net cash flow and
  realized P&L. It first requires the full cash and position journal to
  reconcile; any global accounting drift blocks daily reporting.
- Unrealized P&L is marked value less remaining FIFO cost basis.
- Duplicate fill/event IDs, oversells, insufficient cash, non-paper fills and
  mismatched initial cash are rejected.

## Recovery and boundaries

The initial cash amount is stored in the database and must match on reopen.
Cash, lots and accounting events are persisted transactionally in SQLite.
Snapshots recover the current cash, remaining quantities and P&L after restart.

The accounting journal is separate from the order lifecycle ledger; the
application must coordinate posting both records and reconcile them before
treating a paper order as fully accounted. Production-grade cross-database
atomicity, broker statements, taxes/statutory charges, dividends, splits,
corporate actions, deposits/withdrawals, margin/short accounting and backup
procedures are not implemented. The system remains paper-only.

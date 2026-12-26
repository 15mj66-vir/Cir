# Paper workflow audit trail

`PaperAuditTrail` provides a durable SQLite evidence journal for the paper
approval, simulated fill and accounting-reconciliation stages.

## Recorded evidence

- **GUARDED_PROPOSAL**: the approved asset and amount, capital, exact
  reconciliation report IDs, stored dataset batch IDs, instrument/interval
  lineage, matched-timestamp SHA-256 fingerprints, Guardian sector weights,
  correlated clusters, warnings and scaling factors. This event must exist
  before a decision can be recorded.

- **APPROVAL**: explicit YES/NO receipt, request ID, proposal fingerprint,
  asset, amount, risk amount and decision timestamp. The receipt must be
  paper-only and not executed.
- **PAPER_FILL**: simulated fill ID, approval request ID, proposal fingerprint,
  asset, quantity, reference/fill prices, notional, costs, planned risk and
  timestamp. A fill is accepted only if a prior audited YES receipt matches
  its request ID, fingerprint and asset. The guarded-proposal event must also
  match the fill's fingerprint and asset.
- **ACCOUNTING_RECONCILIATION**: successful reconciliation totals and event
  count from the independent cash/FIFO accounting ledger. Failed
  reconciliation is rejected and cannot be recorded as a clean checkpoint.
- **DAILY_PERFORMANCE_RECONCILIATION**: UTC-day buy/sell counts, net cash flow,
  realized P&L and per-sell FIFO attribution. It is blocked if the global
  accounting journal does not reconcile.
- **PORTFOLIO_PERFORMANCE**: total return, maximum drawdown, win rate, profit
  factor, Sharpe, Sortino, Calmar and benchmark-relative performance where
  supplied. Values are persisted as calculated evidence; no performance
  guarantee or independent market-price verification is implied.

## Tamper evidence

Each event is canonicalized as JSON and hashed with SHA-256 together with its
event ID, type and preceding event hash. The next event therefore commits to
the previous event. `verify()` checks sequence continuity, canonical payloads,
previous-hash links and event hashes.

This is tamper-evident, not cryptographically signed or externally anchored.
An operator with full database control could rewrite the entire chain. For
stronger production assurance, export periodic chain-head hashes to an
independent write-once store and add access controls and key-backed signing.

## Safety and scope

The audit trail does not submit orders, generate broker credentials or enable
live trading. It records evidence only. Accounting reconciliation is an
independent check and does not prove that caller-supplied prices or marks are
market-correct.

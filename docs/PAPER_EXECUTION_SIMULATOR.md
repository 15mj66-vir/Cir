# Paper-only simulated fills and position ledger

`simulate_approved_paper_fill` consumes a valid, unused YES approval receipt.
It currently models long-only BUY fills; it does not connect to a broker or
submit live or simulated broker orders.

## Fill model

- Quantity is rounded down to complete instrument lots within the approved
  allocation notional.
- Buy-side slippage is applied to the reference price using explicit basis
  points.
- Brokerage and other estimated costs are included in total costs.
- Planned risk plus estimated fill costs is rechecked against the current
  portfolio risk limits immediately before a simulated fill is returned.
- If concentration, gross exposure, single-position risk, aggregate risk or
  emergency drawdown blocks the proposed position, no fill result is returned.

## Ledger boundary

`PaperPositionLedger` is an immutable, append-only in-memory snapshot. It
rejects duplicate fill IDs and reuse of an approval request within that
snapshot. It is not durable across process restarts and must not be described
as a production position database. Durable SQLite/PostgreSQL persistence,
transactional idempotency, mark-to-market updates, exits, corporate actions,
and reconciliation remain future work.

Every result is explicitly marked `paper_only` and
`live_order_submitted=False`. An approval receipt is not an execution
guarantee. Paper fills are deterministic simulations based on caller-supplied
reference prices, lot sizes and cost assumptions; they are not evidence of
real market liquidity or achievable execution.

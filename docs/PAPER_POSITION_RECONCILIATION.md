# Paper Position-Level Trade Reconciliation V1

## Purpose

The independent position reconciler rebuilds open quantities and realized
profit/loss from the immutable paper accounting event journal, then compares
that reconstruction with the persisted FIFO lot table. It is read-only and
does not use broker data, market marks or execution APIs.

## Checks

- Reconstruct every BUY lot from the event journal and verify the persisted
  lot identity, asset, original quantity and unit cost.
- Replay every SELL against FIFO lots in chronological journal order.
- Compare expected and persisted remaining quantity per lot and per asset.
- Independently recompute realized P&L from FIFO cost basis and sell costs.
- Detect missing or orphan lots, invalid events, oversells, quantity drift,
  cost-basis drift and realized-P&L drift.
- Return per-position and per-lot evidence, not just a single account total.

## Restart safety

Paper restart inspection now requires both the existing cash/quantity
accounting reconciliation and this independent FIFO reconciliation. Any
position or lot mismatch adds a blocking error and prevents a READY result.
No automatic lot repair is attempted; discrepancies require manual review.

## Scope and limitations

This is paper-account ledger reconciliation. It does not verify exchange
positions, broker contract notes, live marks, corporate actions or tax lots.
The journal's stored timestamps determine event ordering; callers must supply
valid UTC-normalized timestamps for consistent cross-source sequencing.

# Paper Matched Trade Attribution V1

## Purpose

This module reconstructs trade-level performance from the paper accounting
journal. It matches each SELL quantity to its source BUY lot using FIFO and
returns one record for each matched lot/exit segment.

## Per-segment fields

- Source BUY fill ID and SELL accounting event ID.
- Asset and matched quantity.
- Entry unit cost, including allocated BUY costs.
- Exit unit price and allocated SELL costs.
- Entry cost basis and net realized P&L.
- UTC-normalized entry and exit timestamps.
- Holding duration in seconds.

Partial exits can produce multiple matched records from one SELL event. A
single BUY lot can also be represented by multiple matched records when it is
closed across multiple SELL events.

## Reconciliation

The report checks that FIFO-matched P&L equals the SELL event's stored realized
P&L. Invalid timestamps, unknown event types, invalid quantities, oversells,
and P&L differences are reported as errors. Restart recovery requires this
trade-attribution reconciliation in addition to cash/position and lot-level
FIFO reconciliation.

## Cost treatment

BUY costs are included in the FIFO lot's unit cost. SELL costs are allocated
pro-rata across the quantity matched by that SELL event. Net realized P&L is
exit gross proceeds less allocated SELL costs and allocated BUY cost basis.
The report's gross realized P&L is before SELL costs but after BUY costs.

## Limitations

This is accounting-journal attribution for paper fills, not broker statement
reconciliation. It does not estimate tax, financing, borrow, market impact, or
unrecorded exchange fees. It does not access live market data or place orders.

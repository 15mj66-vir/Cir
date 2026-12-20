# Paper Order Lifecycle State Machine

This is an in-memory deterministic simulator. It does not send broker/exchange orders.

States: pending, partially_filled, filled, cancelled, rejected, stopped, target_hit.

- Partial fills update weighted average entry price and cannot exceed requested quantity.
- Cancelling a partially filled order preserves the filled open quantity; cancellation applies to the unfilled remainder only.
- Stop and target triggers close the remaining simulated open quantity at the observed mark. This is an assumed simulation price, not a guaranteed executable fill.
- Stop takes precedence when a gap/mark simultaneously crosses stop and target.
- Each transition appends an in-memory event with timestamp and reason where applicable.

Limitations: order lifecycle events are not yet persisted into SQLite ledger; mark-price calls must be driven by a future validated quote feed; no intrabar ordering, slippage, partial exit fills, exchange session handling, or broker reconciliation is implemented. Never interpret this simulator as a live stop-loss guarantee.

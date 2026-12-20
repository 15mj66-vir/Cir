# Actual Fill and Cost Reconciliation

This module consumes broker-reported actual fills and actual cost totals. It
computes weighted average fill price, signed side-aware slippage against the
pre-trade reference, remaining quantity for partial fills, and actual-minus-
estimated cost variance.

It deliberately does not mark a partially filled order complete. It rejects
fills with the wrong side, quantities above the requested order, invalid
prices, or invalid cost inputs.

## Production binding requirements

The caller must supply authenticated broker trade-book fills and actual
charges from the broker's contract note/charge statement. The estimate must
use the same quantity and cost scope as the actual amount. Do not add statutory
charges twice or compare per-order estimates with account-level totals.
Persist raw broker evidence, timestamps, broker trade IDs, and source
provenance before producing this summary. This function does not fetch broker
data or calculate statutory charges by itself.

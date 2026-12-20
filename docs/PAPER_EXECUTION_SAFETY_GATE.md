# Human Approval and Paper Execution Gate

## Scope
This module is a process-local paper simulator. It does not connect to Dhan,
Angel One, Zerodha, Upstox, NSE, BSE or MCX, and cannot send live orders.

## Mandatory gates
1. Trade proposal must be in paper mode and not expired.
2. Human approval must be explicit YES; NO or absent approval rejects.
3. Approval proposal ID and SHA-256 proposal digest must match exactly.
4. Approval timestamp must be timezone-aware, not in the future, and before expiry.
5. Kill switch must be armed.
6. Proposal ID can be consumed only once (in-memory idempotency).

## Fill semantics
The returned record is explicitly marked simulated. Assumed price is the
proposal's entry price; it is not an exchange fill, quote, slippage model, or
proof of achievable execution. Engine state is process-local and is lost on
restart; production requires durable audit storage, authenticated approver
identity, concurrency-safe idempotency, exchange contract validation,
broker-side order reconciliation, and independent risk veto.

The 0.5% per-trade planned risk cap is enforced by upstream risk sizing and
proposal construction; this module checks the proposal's immutable hash but
does not independently recompute the option payoff or broker margin.

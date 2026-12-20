# Durable Broker Stream Sequence Cursor

## Implemented

`SQLiteBrokerStreamCursorStore` persists a cursor per broker stream (for
example, an order-update stream or trade-update stream). A consumer must
initialize the cursor from a trusted broker snapshot/reconciliation point
before advancing it.

- Every advance is serialized with SQLite `BEGIN IMMEDIATE`.
- Only the exact next sequence is accepted.
- Duplicate/stale sequence values and forward gaps are rejected.
- Rejected advances leave the persisted cursor unchanged.
- The cursor survives process restart.

## Integration contract and limitations

This store is deliberately separate from the normalized per-order event
processor. A broker adapter must establish whether the broker sequence is
global, per account, per connection, or per instrument and use a distinct
`stream_id` for each documented sequence domain. It must not invent
contiguous semantics for a broker that documents opaque or non-contiguous
cursors.

On a gap, the consumer must pause applying events, fetch an authoritative
broker order/trade snapshot, reconcile missing changes, then explicitly
reinitialize from a verified cursor. This module does not fetch snapshots,
perform automatic cursor reset, or submit/cancel orders.

The implementation is single-host SQLite, not a distributed multi-host
coordinator. It must share a reliable local database and must not be deployed
on a network filesystem without verified SQLite locking guarantees.


## Explicit sequence contract

`BrokerStreamContract` requires the adapter to declare the stream ID, sequence scope (account, connection, instrument, or channel), whether sequence values are contiguous, the official broker document supporting that claim, and the adapter version. Strict gap detection must call `require_gap_detection()` and fails closed when continuity is not documented. Observed event patterns are not sufficient evidence to infer a contiguous sequence contract. The adapter must bind each runtime stream ID to the correct documented scope and must revalidate the contract when broker documentation or adapter versions change.

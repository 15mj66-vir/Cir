# Atomic Broker Event Processing

## Implemented behavior

`SQLiteBrokerEventProcessor` stores the normalized order state and broker
event inbox in the same file-backed SQLite database. Each event application
runs under `BEGIN IMMEDIATE`:

1. Check whether the event ID already exists.
2. If it is an exact duplicate, return the current state without applying it.
3. Reject event-ID reuse with different payload.
4. Load the current persisted order state.
5. Apply the validated lifecycle transition.
6. Insert the event into the inbox.
7. Update the normalized order state.
8. Commit both changes together.

A rejected lifecycle transition leaves both the inbox and order state
unchanged. Restarted processors read the persisted state and continue from it.

## Important boundaries

- The processor is a local SQLite implementation; it is not a distributed
  multi-host event processor.
- Event IDs must be stable and unique according to the broker's documented
  event identity contract. If the broker has no event ID, the adapter must
  derive a stable deduplication identity from documented fields and preserve
  raw payload evidence.
- Event timestamp ordering alone is not a substitute for broker sequence
  numbers. A production adapter must preserve broker sequence/cursor data,
  detect gaps, and reconcile by REST order/trade book when streaming events
  are lost or arrive out of order.
- This processor does not submit, cancel, or modify broker orders.

## Dhan adapter boundary (not yet connected)

The Dhan adapter must be implemented against the current official API
specification and account entitlements. Before enabling routing, it must
validate authentication/session expiry, API permissions, exchange/segment
support, instrument identifiers, quantity and price rules, order varieties,
rate limits, WebSocket reconnect behavior, and broker-specific order/event
identifiers. Credentials must be held by a secret manager or runtime secret
injection; never commit OTPs, access tokens, client secrets, or session
cookies.

The adapter must use the outbox idempotency and ambiguous-timeout hold
semantics. It must never blindly retry a submit after an uncertain network
outcome. Reconcile by broker order book/client tag first, and require operator
review when the broker cannot prove whether the order was accepted.


## Stream sequence integration

SQLiteBrokerEventProcessor can now initialize a stream cursor from a trusted snapshot/reconciliation checkpoint and apply an event with its stream ID and sequence number. Within one BEGIN IMMEDIATE transaction it validates the next sequence, reduces normalized order state, inserts the inbox event, and advances the cursor. Any invalid transition or sequence gap rolls back all three changes. Duplicate delivery of the same event ID and payload is idempotent and does not advance the cursor twice.

The adapter must only enable this path when the broker documents a contiguous sequence domain. A gap still requires pausing the stream and reconciling against an authoritative broker snapshot; this processor does not fetch broker data or perform automatic cursor resets. The cursor and event processor must use the same SQLite database file.


Inbox records now persist the optional stream ID and sequence alongside the normalized event payload. Duplicate event IDs must match both the original payload and stream metadata; reusing an event ID with a different sequence is rejected. Existing inbox databases are upgraded in place by adding nullable metadata columns, so legacy non-stream inbox events remain supported.

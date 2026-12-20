# Durable Broker Order Outbox and Event Inbox

## Purpose

This module adds persistent transport state around the normalized broker order
lifecycle. It is a local SQLite foundation, not a live broker adapter.

## Outbox semantics

- A new order is inserted once, with unique client order ID and idempotency key.
- A pending order can be claimed exactly once in an atomic SQLite write.
- A claimed order can be marked submitted only with a broker order ID.
- A timeout/ambiguous transport result is marked `unknown`; it is not put
  back into the pending queue and is never automatically resubmitted.
- Restart preserves claimed/submitted/unknown state.

This intentionally prefers a manual reconciliation hold over duplicate live
orders. A broker-specific adapter must query by client tag/idempotency key or
broker order book before an ambiguous order can be safely resolved.

## Inbox semantics

Broker event IDs are unique. Re-delivery of the exact same event is recognized
as a duplicate. Reuse of an event ID with different content is rejected.
Accepted events are stored durably for later state reduction and reconciliation.

## Remaining production requirements

The current store does not yet provide distributed multi-host locking, broker
event-to-order reducer atomicity, event sequence cursors, dead-letter queues,
encryption-at-rest, or broker-side idempotency guarantees. A production adapter
must document each broker's actual idempotency semantics; a locally unique key
does not force the broker to deduplicate. SQLite is currently a single-host
durability mechanism. Production deployment needs a supported database,
transactional event processing, operational backups, and failure testing.

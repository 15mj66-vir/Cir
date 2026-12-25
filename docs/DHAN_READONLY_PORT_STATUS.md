# Dhan read-only mainline port — work log

Date: 2026-12-25 (Asia/Kolkata)

## Branch and source checkpoint

- Fresh base: main at `834c564aa7eb2eef394357f808e52e5f7d4abe38`.
- Branch: `chatgpt/dhan-readonly-mainline-port-2026-12-25`.
- Ported cohesive read-only adapter, quality-gated stream pump, durable local SQLite event outbox, offline tests, and documentation from the earlier stacked Dhan PR chain (#20/#21/#23/#24/#25), without merging or changing those PRs.

## Implemented in this port

- Dhan v2 binary full-packet parser and read-only WebSocket client.
- Explicit security-ID/segment mapping and subscription batching.
- Entitlement gate before socket connect; sanitized errors and credential-redacted repr.
- Freshness/provenance/entitlement quality checks.
- Packet-to-normalized-snapshot identity/content reconstruction.
- Duplicate/out-of-order and skipped local receive-ordinal rejection; advance only after publisher accepts.
- SQLite WAL/FULL local event outbox with idempotent event IDs, leases, replay and dead-letter handling.
- Optional `marketdata` extra; no mandatory WebSocket dependency.
- Added explicit test/documentation that the Dhan packet format used here does not expose a provider-issued sequence. Local ordinal checks cannot prove upstream packet continuity, and a reconnect begins a new ordinal epoch.

## Validation and limitations

- Source was ported from existing open PR branches; this fresh-main port has not yet passed exact-head CI.
- Tests are fake-socket/synthetic-frame and local SQLite tests only. No live Dhan session, credentials, entitlement check, or market data was used.
- Dhan Data API entitlement may require a paid subscription (Dhan support currently lists ₹499/month plus taxes). No subscription or account debit is authorized or performed.
- WebSocket updates must not be described as tick-by-tick exchange data; Dhan support describes event-based snapshots delivered roughly second-by-second.
- The local sequence ordinal catches bridge/client sequence anomalies only, not provider-side packet loss.
- SQLite outbox is a local durable queue, not a distributed broker; at-least-once delivery requires idempotent subscribers.

## Next tasks

1. Verify exact-head Python 3.11/3.13 + CrewAI CI; repair failures.
2. Validate Dhan captured-frame parser against current official packet specification without credentials.
3. Obtain independent owner-confirmed entitlement only if already available; do not subscribe or request tokens.
4. Add provider-supported upstream continuity/recovery only if documented source metadata exists.
5. Keep this adapter read-only; never add order methods.

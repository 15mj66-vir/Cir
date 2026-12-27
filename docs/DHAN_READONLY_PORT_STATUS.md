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

## Exact GitHub evidence

- PR: https://github.com/15mj66-vir/Cir/pull/114 (Draft/open; no merge).
- Initial fresh-main branch commits:
  - `364e839caa9f04ef02760a6ac42059f8994b74e9` — Dhan WebSocket parser/client.
  - `7ef4f2c58866aa272d2dd9c221f8851bfc951767` — stream bridge with local sequence checks.
  - `c26ec8f463bde5d5904c8e8aa2ff5c5142017449` — SQLite event outbox.
  - `91622918206850dcd7efe7982c16481fa8e497c5` — WebSocket tests.
  - `c351dc4739c886c3032cf920193157c94c794770` — stream tests.
  - `1d04456b0260ab844f5377f0323bfed6e02546d5` — SQLite outbox tests.
  - `499e5af551c2bd6bad204d3e46fe0b9f05e0292b` — adapter documentation.
  - `3ded85a07594a912093455d5ef4df25abcad8190` — outbox documentation.
  - `a018417ae53f05d8133ba913f60cabbe642e7d40` — optional marketdata dependency.
  - `5e7eaa1b921128f7bd5b50aa2cb3d4b21eabaa11` — local-sequence/entitlement limitation documentation.
  - `14c0aa2e5c5086ea12feb034f61b68f4a9adbd11` — local sequence semantics regression test.
  - `0c6a710fa1db6c40327b2e950d9981ce3b003e78` — port work log.
- Exact-head Push workflow run `51784444203` was queued at the first status check; no green CI claim is made for this port yet.


## Stream batch-limit contract hardening — 2026-12-27 22:45 IST
- Found that `DhanStreamPump.run(max_messages=...)` accepted booleans, fractional values and strings despite using the value as a bounded message count.
- The guard now accepts only positive integers and explicitly rejects booleans before connecting.
- Added parameterized regression coverage for zero, boolean, fractional and string limits; the test verifies the client remains disconnected on invalid input.
- Source commit: `e9374e681af81a785c104db4b07cf103d5351537`; source blob verified: `3f1814ecf27866d94c033a585721d722585ac232`.
- Test commit: `f395a7c523271a4ee6866dcf8b88bdafb2019b05`; test blob verified: `d0a98c8a541211090aaf0e68b678f3cac95f1b34`.
- Exact-head CI for the new head is not yet evidenced; no pass is claimed. Existing green CI at the prior head does not validate these commits.
- Limitation remains unchanged: local receive ordinals do not prove Dhan upstream packet continuity; no live entitlement or feed test was performed.
- Next: verify exact-head CI and review reconnect/sequence behavior without claiming provider-side continuity.


## Public Dhan entitlement/depth recheck — 2026-12-27
- Dhan Support currently lists Data APIs at ₹499 + GST/month and a Pro Traders tier at ₹999 + GST/month; the latter lists 200-level market depth among its features: https://dhan.co/support/platforms/dhanhq-api/what-are-the-available-api-subscription-plans-and-how-can-i-subscribe-to-them/
- Dhan's July 14, 2026 product article separately describes 20-depth WebSocket data (20 bid/ask levels) for Equity and F&O, with up to 50 instruments: https://dhan.co/blog/feature-updates/introducing-20-depth-market-data-on-dhanhq-data-apis/
- These plan/product descriptions are not proof that this account has either entitlement. No subscription, account debit, token generation or live session was performed.
- This adapter's current 162-byte full-packet parser models the standard five-level depth packet. It does not claim 20-level or 200-level support; those require a separately documented packet contract, entitlement gate and fixtures before implementation.
- Dhan Support's market-feed FAQ says WebSocket data is not tick-by-tick and describes second-by-second event snapshots, while a publicly mirrored developer guide describes tick-by-tick event-based packets. The feed-granularity contradiction remains unresolved; do not claim exchange tick-by-tick or provider-side sequence continuity.

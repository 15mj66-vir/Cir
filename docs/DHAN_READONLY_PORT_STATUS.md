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
- Duplicate/out-of-order and skipped local receive-ordinal rejection.
- SQLite WAL/FULL local event outbox with idempotent event IDs, leases, replay and dead-letter handling.
- Optional `marketdata` extra; no mandatory WebSocket dependency.
- Provider packet has no documented per-instrument sequence in the implemented contract; local ordinal checks cannot prove upstream packet continuity.

## Validation and limitations

- Tests use fake sockets, synthetic frames and local SQLite only. No live Dhan session, credentials, entitlement check, or market data was used.
- Dhan Support currently lists Data API access at ₹499 plus taxes/month. No subscription or account debit is authorized or performed.
- Dhan Support says WebSocket delivery is not tick-by-tick and describes second-by-second event snapshots; a public developer-guide mirror uses tick-by-tick event-based wording. The discrepancy remains unresolved.
- The adapter's 162-byte full packet models standard five-level depth, not 20/200-level depth.
- SQLite outbox is a local durable queue, not a distributed broker.

## Exact GitHub evidence

- PR: https://github.com/15mj66-vir/Cir/pull/114 (Draft/open; no merge).
- Fresh base SHA: `834c564aa7eb2eef394357f808e52e5f7d4abe38`.
- Initial implementation commits include `364e839caa9f04ef02760a6ac42059f8994b74e9`, `7ef4f2c58866aa272d2dd9c221f8851bfc951767`, `c26ec8f463bde5d5904c8e8aa2ff5c5142017449`, `91622918206850dcd7efe7982c16481fa8e497c5`, `c351dc4739c886c3032cf920193157c94c794770`, `1d04456b0260ab844f5377f0323bfed6e02546d5`, `499e5af551c2bd6bad204d3e46fe0b9f05e0292b`, `3ded85a07594a912093455d5ef4df25abcad8190`, `a018417ae53f05d8133ba913f60cabbe642e7d40`, `5e7eaa1b921128f7bd5b50aa2cb3d4b21eabaa11`, `14c0aa2e5c5086ea12feb034f61b68f4a9adbd11`, `0c6a710fa1db6c40327b2e950d9981ce3b003e78`.
- Branch compare against base: 17 commits ahead, 0 behind before current-run updates.

## Stream batch-limit contract hardening — 2026-12-27

- `DhanStreamPump.run(max_messages=...)` accepts only positive integers and rejects booleans, fractions and strings before connecting.
- Source commit `e9374e681af81a785c104db4b07cf103d5351537`; test commit `f395a7c523271a4ee6866dcf8b88bdafb2019b05`.

## Failed subscriber delivery sequence gate — 2026-12-28

- Found that `DhanStreamPump.pump_once()` advanced its accepted sequence after `publish()` returned a `DispatchResult` containing subscriber failures.
- The pump now advances only when the publisher reports no failures. On the first failed frame it records the preceding ordinal, so the next frame is rejected as a gap instead of silently skipping the failed event.
- Source commit: `7adb29cdcb52861b1416c4b36b98e64d1fc51fb6`; source blob: `0297a16fd3b1f6daa80a76a514115799d473369f`.
- Regression test commit: `6a7ba0607e41055b92eea7a27176a4ef98c0a270`; the first exact-head CI exposed Ruff I001 import ordering in that test. Both Python 3.11 and 3.13 stopped at Ruff; pytest was skipped. The issue is test-only, not a runtime failure.
- Import correction commit: `c23413be1b8b80d198efc4425494e29045b9d6d6`.
- The latest exact-head CI must be rechecked after the import correction. No pass is claimed until both Push and PR workflows complete.
- This is a fail-closed local bridge behavior, not upstream packet-loss detection. Recovery requires explicit stream restart/reconciliation; no automatic retry of an event is claimed.
- Paper/read-only only; no broker orders, credentials, subscription or deployment.

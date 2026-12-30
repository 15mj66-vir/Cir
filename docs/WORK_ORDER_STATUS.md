

## Audit outbox duplicate-key hardening — 2026-12-28
- Source commit: 102179f5cec2e369ece237c1c1e28f42d07d6c66 — `SqliteAuditOutbox.pending()` now rejects duplicate JSON object keys using an object-pairs hook rather than silently accepting Python's last-key-wins parser behavior.
- Regression commit: eb45793ece278570c94fa248383e4c1e497faf0a — injects a persisted JSON payload containing duplicate `action` keys and asserts fail-closed `AuditOutboxError`.
- The branch is based on a mainline ancestor but is currently 6 commits ahead and 2 behind main; do not assume the PR base is current main. Compare and reconcile before integration.
- Exact-head CI for `eb45793ece278570c94fa248383e4c1e497faf0a` has not yet been observed. No test-pass claim is made for this new change.
- Existing exact-head baseline `5ac7bcfae26d19ebe92fe8e18e4ca0087451163e` had successful Push run 51981345307 and Pull Request run 51981351627; all six jobs passed.
- Next: re-fetch the PR head and blobs, run exact-head CI, then selectively integrate the primitive with PaperBroker only after dependency reconciliation. SQLite outbox intent remains atomic only when caller enqueues on the same active transaction; JSONL delivery remains at-least-once.

# Strategy Registry mainline consolidation checkpoint

This draft ports the cohesive Strategy Registry implementation and its tests from the divergent PR #113 work onto a fresh branch created directly from current main.

## Scope
- Open-ended strategy family/strategy/variant/setup registry; no total catalogue ceiling.
- Stable identities, aliases, provenance, version history and explicit test status.
- Evidence records with validation and keyset pagination; failed and blocked outcomes remain visible.
- Built-in seeds remain NOT_TESTED; no profitability claim.

## Source evidence
- Base: main at branch creation (GitHub create-branch from base_ref=main).
- Source file copied from PR #113 branch `chatgpt/strategy-registry-ci-repair`, blob `e7b88d75cdcb8af3ca5d3d731a0ec4dc91ad6aaa`.
- Test file copied from the same branch, blob `8f1a5f0c0cc56e66e093b66e4815a9b1d11ad2f6`.
- Source commit: `b063ab266f2bd12fc58433b2b4e94ddfe755568a`.
- Test commit: `21639a1b1f2847a8df5dbb0026cfba591420dea8`.

## Validation
Exact-head CI is not yet observed. Do not treat the source PR's CI as evidence for this fresh-main branch. Reconcile import/runtime compatibility against current main, then run Ruff and coverage-gated pytest on this branch.

## Safety
Research/paper-only. Human YES/NO approval, independent Risk Guardian veto, kill switch, ₹20,00,000 paper capital and 0.5% planned per-trade risk inclusive of estimated costs remain mandatory. No live order path, credentials, deployment, merge or risk-policy change.

## SQLite initialization failure hardening — 2026-12-28
- Commit `a294d905603724a3c94dbf87f6730693f7bb4547` closes the registry connection if PRAGMA setup or schema initialization raises, including BaseException paths.
- Commit `d14cac9b32e7249477f7726232033d3c1502f283` adds a regression that opens a database with an unsupported user_version, captures the connection, and proves it is closed after constructor failure.
- Exact-head CI for the resulting branch head is pending; no test-pass claim.
- This is local resource-lifecycle hardening. It does not change registry contents, trading permissions or risk controls.


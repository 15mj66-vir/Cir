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
# Engineering checkpoint — 2026-12-29 07:49 IST

## Repository reconciliation
- Open draft PR #118 current branch: `chatgpt/sqlite-audit-outbox-2026-12-25`.
- Current branch head recorded in the PR description: `d239f5e4a0c656561d22745955f4c68fab94870f`.
- Compared with `main`: 121 commits ahead, 17 behind; merge base `ba649b9df7b6ab7612a4c4b7c6557fc9f5ce05da`. This is a divergent stacked branch; do not transplant its full history.
- Open draft PR #181 remains based directly on main at `c3be25191128c9ba0010236bf3401f06fdd0c7f2`, 18 commits ahead, 0 behind at this check.

## Exact-head CI evidence
- PR #113 head `a6616de998a49c3d6faa2320effe64da492aa1d6`: Push run `52006740933` and Pull Request run `52006675748` completed successfully.
- PR #118 head `d239f5e4a0c656561d22745955f4c68fab94870f`: Push run `51999371073` completed successfully. Python 3.11, Python 3.13 and CrewAI jobs all passed. No PR-event run was returned for this exact SHA; no PR-event pass is claimed.
- PR #181 head `3d7e58b4af1bbd550d9d07f10b1b25a1c605cd6e`: Push run `52366925928` and Pull Request run `52366956014` completed successfully; all three jobs in each workflow passed.

## Audit Outbox interruption protection
- Verified current branch source `src/akhand_arth/audit_outbox.py` blob `05a70cc353801ecc3ee8ff2e2ca35679b731658c`.
- `claim()` wraps its `BEGIN IMMEDIATE` lease transaction with `except BaseException`, conditionally rolls back while `connection.in_transaction`, and re-raises the original interruption.
- Verified regression test file `tests/test_audit_outbox.py` blob `2f6530b483bc1cd706f85a14c2d738a76ad6a7b2`. Test `test_claim_rolls_back_when_interrupted_during_lease_update` injects `KeyboardInterrupt` and asserts no transaction remains, the event remains pending, attempts remain zero and no lease token is persisted.
- These source/test changes are present on the PR #118 current branch. The exact-head Push CI above validates them.

## Safety and limitations
- SQLite paper-state + audit intent share the caller-owned SQLite transaction. JSONL delivery is at-least-once with event-ID deduplication; SQLite and JSONL are not a distributed transaction.
- No automatic arbitrary partial-JSONL repair is claimed. Corrupt/unterminated records must fail closed.
- Paper-only. No live broker orders, credentials, paid subscriptions, production deployment or merge.
- Preserve human YES/NO approval per trade, independent Risk Guardian veto, kill switch, ₹20,00,000 simulated capital and 0.5% planned per-trade risk inclusive of estimated costs. Planned risk is not a realized-loss guarantee.

## Next exact tasks
1. Selectively port the audit outbox/lifecycle components from this divergent branch onto a fresh branch from current main; inspect dependencies and avoid wholesale history transplant.
2. Add/verify deterministic recovery tests for JSONL partial append and SQLite acknowledgement failure, without claiming distributed exactly-once semantics.
3. Reconcile the Dhan read-only adapter's provider identity, entitlement and freshness contracts; local receive ordinals are not provider-issued sequence continuity.
4. Continue open-ended strategy discovery with immutable evidence, multiple-testing correction and leakage-aware walk-forward validation.

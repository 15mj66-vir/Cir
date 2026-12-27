# Akhand Arth Param AI — Engineering Build Status

Last updated: 2026-12-21

## Operating rule

ChatGPT/GitHub first. Floot is deferred until a requirement demonstrably needs its app runtime, UI, database, deployment or connected resources. Use Replit/Claude/Grok/Manus only for specific work that cannot be completed here or for independent review. Do not claim external review or execution without evidence.

## Current GitHub work

- Phase 1 foundation: draft PR #2; typed contracts, agent registry/orchestration boundary and deterministic planned-risk calculation.
- Phase 2 market microstructure: draft PR #5; market event contracts, deterministic replay and descriptive microstructure metrics.
- Phase 3 governed coordination: draft PR #6; independent-agent quorum, advisory-only findings, and explicit proposal approval state machine.
- SQLite execution safety foundation: draft PR #86; durable breaker/checkpoint state and atomic snapshot reader.

## Status by evidence level

| Capability | Status | Evidence / limitation |
|---|---|---|
| Typed agent/task/risk contracts | Implemented | PR #2 |
| Planned risk ceiling | Implemented | 0.5% max planned risk including estimated costs; not a realized-loss guarantee |
| Market event contracts | Implemented | PR #5 |
| Deterministic event replay | Implemented | PR #5 |
| Spread/depth/trade-intensity metrics | Implemented | PR #5; descriptive proxies only |
| Governed agent quorum | Implemented; CI status must be checked on exact head | PR #6 |
| Human YES/NO proposal lifecycle | Implemented; CI status must be checked on exact head | PR #6; approval does not place an order |
| External LLM provider integration | Not verified in this repository | Credentials and runtime connectivity not established |
| Live NSE/BSE/MCX feed entitlement | Not connected/verified | No live feed claim |
| Strategy runtime/backtest | Implemented | Walk-forward on real Nifty and Bank Nifty bars: no proven edge, see AUDIT_2026-12-19.md |
| Paper order lifecycle | Implemented | Approval hash, kill switch, SQLite state; paper only |
| 500 agents actively running | Not claimed | 500 is a staged logical-role target, not current runtime capacity |
| Durable SQLite breaker/checkpoint/snapshot | Implemented; exact-head CI passed | PR #86, commit e621842c27eee921cf16092a86597d6ff2098142 |
| SQLite integration/paper validation | Outstanding | PR #86 is unmerged; no end-to-end host integration or paper validation |

## CI and validation

- PR #86 exact-head Python CI run 50713326713 completed successfully on commit e621842c27eee921cf16092a86597d6ff2098142.
- Python 3.11: Ruff passed; pytest passed with 269 passed, 1 skipped; total coverage 93.93%, above the 90% gate.
- Python 3.13: Ruff passed; pytest passed with 269 passed, 1 skipped; total coverage 93.93%, above the 90% gate.
- CrewAI adapter job: 1 passed. This validates the adapter test only, not live provider connectivity.
- Non-blocking warnings remain: Starlette/httpx deprecation, CrewAI deprecations, and a ResourceWarning for an unclosed SQLite connection in an existing provider-gateway concurrency test. Track and fix the connection warning separately.
- PR #86 remains draft/open and unmerged. Its source changes are CI-tested, but not yet integration-tested with the full application host or paper-validated.
- PR #78 is still draft/open and stacked on `chatgpt/research-pipeline-host-api`; no workflow run was returned for its current head SHA at this check. Do not infer a passing status.
- No PR has been merged. No broker orders have been sent. No live trading is enabled.

## Next sequence

1. Integrate the durable SQLite safety-state provider with the application host and verify startup/restart recovery while preserving fail-closed behavior.
2. Fix the existing provider-gateway SQLite ResourceWarning and add a regression assertion that connections close on cancellation/error.
3. Revalidate PR #78's Risk Guardian freshness, direction conflict and idempotent handoff gates on an exact-head CI run.
4. Add provenance, freshness and conflict classification to agent findings.
5. Extend risk checks to market-data quality, instrument lot/tick, liquidity and execution-cost inputs.
6. Build setup/indicator contracts with completed-bar-only semantics and no look-ahead.
7. Add stop/target/time-exit calculations and cost-aware sizing.
8. Build deterministic historical replay/backtest, then walk-forward/OOS and robustness validation.
9. Build paper order/position/kill-switch lifecycle with human approval and audit.
10. Prepare an exact integration handoff list for Floot/Replit/other tools only after the ChatGPT/GitHub work is exhausted.

## Safety invariants

- ₹20,00,000 is simulated paper capital only.
- Planned risk ceiling: 0.5% per trade including estimated costs.
- Gaps, slippage, outages and rejected exits can exceed planned loss; no guaranteed maximum realized loss.
- Missing, stale or unauthorized data must fail closed.
- Every paper-trade proposal requires explicit human YES/NO.
- No live order placement, credentials, account changes, paid subscriptions, billing changes, publishing or PR merge without separate explicit authorization.

## SQLite safety-state implementation — 2026-12-21

- PR #86 adds `market_data_circuit_breaker.py`, `protective_checkpoint.py`, and `execution_state_snapshot.py`.
- Breaker and checkpoint writes use SQLite `BEGIN IMMEDIATE` and monotonic persisted versions.
- Snapshot reads both tables in one read transaction and fails closed when either row is absent or malformed.
- Tests retain the three original assertions and add concurrent multi-instance versioning, missing-state, mismatched-database and future-checkpoint cases.
- Earlier Run #1754 failed Ruff in both Python versions; four lint defects were corrected in subsequent commits.
- Exact-head Run #1762 (ID 50713326713) on PR #86 head e621842c27eee921cf16092a86597d6ff2098142 passed all jobs: Python 3.11, Python 3.13, and CrewAI.
- Both Python jobs passed Ruff and pytest: 269 passed, 1 skipped, 93.93% coverage. Skipped is not passed; preserve that distinction.
- Integration-tested and paper-validated status remain outstanding. PR #86 remains draft/open; no merge or live execution is authorized.


## Paper close persistence failure recovery — 2026-12-26

- PR #110 latest pre-change head: `ba649b9df7b6ab7612a4c4b7c6557fc9f5ce05da`. Earlier Push runs #2274 and #2270 and PR run #2271 passed on earlier commits; those results do not establish CI for the latest head.
- Added a regression test proving that a failed durable save during manual close must not remove the in-memory position or advance realized P&L.
- Updated `PaperBroker._close` to restore the position and prior realized P&L when the closing state snapshot cannot be persisted. If a partial entry cancellation already persisted, the position remains open and the entry remains cancelled: fail-closed, not a completed exit.
- Commits: `f0d0505a5684547b4fd016aa4b4197a2764076a3` (test), `d797c77d32cb8f74715e988f7f67e0ae95da0305` (explicit limits in test), `7122733e5fa7d23d6cc2db6c7ae7d7942a515e05` (fix).
- Latest source blob verified: `e3cfeb6165ab4ebf26ea2994d55ad4ed15b71881`.
- Exact-head CI for the new commits is pending; do not claim tests passed.
- Next: add durable lifecycle event outbox coverage for fill/cancel/close and crash-recovery semantics; inspect audit sink failure handling separately.


## Risk Guardian / PaperBroker CI repair — 2026-12-26 12:45 IST

- Exact head `e7d2a1878ad4b8d9ceb63472967705716f65a947` failed Push run 51907655989 and PR run 51907660960.
- Ruff passed on Python 3.11 and 3.13; CrewAI passed. Both Python pytest jobs failed at setup because `test_close_persistence_failure_preserves_in_memory_position_and_pnl` requested a nonexistent `limits` fixture (tests/test_paper.py:358).
- Removed the undefined fixture parameter; the test constructs explicit `PortfolioLimits` locally, matching the existing test module's fixture conventions.
- Correction commit: `0fa942f4ea00407eb92bcf6ff30a4962cecd25b2`; file blob verified: `0ce746e3b292692edbcf9355cc5d6aed13fb7e5b`.

- Correction verified: exact latest head `57a6e2b9f110fad13fc57e9500435827bfa76e12`; Push run 51914241922 and PR run 51914246421 both completed successfully. Python 3.11 and 3.13 Ruff + coverage-gated pytest jobs passed; CrewAI job passed. The original fixture setup error is resolved on this exact head.
- Remaining PaperBroker limitation: fill, cancel, stop movement, kill/resume and reconciliation still persist snapshots through separate mutations; durable lifecycle event outbox coverage and failure rollback/recovery remain required. JSONL audit and SQLite are not a single atomic store.
- Next: inspect corrected exact-head CI; then add fill/cancel lifecycle failure recovery with transaction-bound state persistence and durable event intent.

## Paper fill persistence rollback — 2026-12-26 12:45 IST

- Added rollback protection around the in-memory fill mutation in `PaperBroker.on_quote`: if the durable snapshot save fails, restore prior order filled quantity, average, state and prior position (or remove the newly created position).
- Source commit: `ca82b26cdd2d3c3a2d97b6e29bc8150b783a1055`; source blob verified: `e90baa3432c7b9386be1ddbaeac15dc01cfbf7d6`.
- Regression test commit: `65662aecef9591f13d80f7504ed3224a4dbd7e5c`; test blob verified: `25542cf3b60fdd19af10cd49c3850fa24f6cef27`.
- CI for this new source/test head is pending. No tests are claimed passed.
- Limitation: fill state rollback is in-memory compensation around the existing SQLite snapshot write, not yet an immutable lifecycle event outbox. Crash recovery between state persistence and JSONL audit remains a separate protocol gap.


## Verified Guardian nonce + PaperBroker transaction integration — 2026-12-26 18:50 IST

- Mainline snapshot inspected at commit `f907eeaae661f3ca4cc46364fddb44d0f3411ff8`.
- `GuardianNonceLedger` accepts the caller's shared SQLite connection and exposes `consume_in_transaction()`, which requires an active caller-owned transaction and never commits independently.
- `PaperBroker` rejects Guardian configuration without a durable `SqliteStore` and rejects a nonce ledger that does not share the store's exact connection.
- Guarded submission verifies the signed, proposal-bound, non-veto verdict, then consumes its nonce and persists the proposed order snapshot inside the same `SqliteStore.transaction()`. The in-memory order is added only after commit.
- Regression tests in `tests/test_paper.py` cover required verdict, restart replay rejection, invalid signature without nonce/order, and injected paper-state persistence failure rolling back nonce consumption so a valid retry can succeed. `tests/test_guardian_nonce_ledger.py` also covers shared-connection commit/rollback and transaction ownership.
- This is source/test integration evidence on the inspected mainline snapshot; the current run did not establish a fresh exact-main CI run for this commit. Do not infer market validation or production readiness.
- PR #108's standalone nonce primitive remains useful history but is not, by itself, the acceptance boundary; the integrated `PaperBroker.submit()` path is the relevant proof.

## Strategy registry pagination — exact-head CI confirmed — 2026-12-26 18:50 IST

- PR #113 head: `5ca9ad8d970b5f83ebaef98787be9708a6fee2e7`.
- Deterministic keyset pagination and kind filtering are implemented; regression coverage retrieves 257 entities in pages of 37 without omissions or duplicates.
- Exact-head Push run `51946382138` and Pull Request run `51946384919` completed successfully. Both runs report Python 3.11, Python 3.13 and CrewAI jobs successful.
- Built-in strategy records remain research candidates, not proven profitable strategies. The registry has no total catalogue count ceiling; per-request page size is bounded for resource safety only.

## Current blockers and next sequence

1. PR #118 is still stacked on a non-main base and has an independent emergency latch implementation. Do not transplant it wholesale; reconcile its lifecycle outbox and kill semantics against the integrated mainline before selecting minimal commits.
2. Dhan PR #114 is read-only and its latest head has green CI, but this does not verify the user's Dhan entitlement, a live authenticated session, exchange-issued sequence continuity, freshness or real-market reconnect behaviour. Those external facts remain unverified; do not request or store credentials in chat.
3. PR #115 exact-head CI is green, but leakage-aware research still requires validated point-in-time datasets, realistic costs and untouched OOS evidence before any candidate can be promoted to paper-forward eligibility.
4. PR #113, #114 and #115 were checked at exact heads in this run. Keep all draft/open and do not merge without explicit owner approval.

Safety invariants remain unchanged: ₹20,00,000 simulated paper capital, 0.5% planned per-trade risk ceiling inclusive of estimated costs, explicit human YES/NO for each trade, independent Risk Guardian veto and kill switch. Planned risk is not a guaranteed maximum realized loss. No live orders or production deployment.


## Continuous engineering run — 2026-12-26 19:44 IST

- Repository rechecked: default branch `main`; latest inspected main commit remains `f907eeaae661f3ca4cc46364fddb44d0f3411ff8`.
- PR #113 remains draft/open. Its current head was advanced with:
  - `69d95ab8b3a571626e728ebfe3f95ec30a78260b`: add keyset-paginated strategy evidence retrieval, with optional stage/outcome filters and stable `(created_at, run_id)` cursor.
  - `fa0937c5b92356c4e5bd8eb8237657d4fb03e715`: test 73 evidence rows across 11-item pages, uniqueness/completeness, outcome filtering and invalid cursor/page-size rejection.
- Both changed files were re-fetched after the writes; implementation and regression test are present. Exact-head Push/PR workflow runs had not appeared at the time of this update. Do not infer local or CI test success.
- Evidence pagination has no total-history ceiling; 1–1000 limits only a single page. Existing all-evidence retrieval remains available for compatibility.
- PR #113 exact head before this addition (`5ca9ad8d970b5f83ebaef98787be9708a6fee2e7`) had successful Push run `51946382138` and PR run `51946384919`; those runs do not validate the new head.
- PR #125 exact head `2d5f03d6f16f3575acee08b7f9f89658865a061b` has successful Push run `51959074981`; no PR-event run was returned. It remains stacked on PR #118 and is not mainline-integrated.
- PR #118 head `bae472954e82ea5d39e45ccf2b50b2f52583ffcc` is diverged from main: 74 commits ahead and 11 behind, merge base `ba649b9df7b6ab7612a4c4b7c6557fc9f5ce05da`. Its Push run `51941980667` succeeded, but no PR-event run was returned. Do not transplant wholesale; selectively reconcile lifecycle semantics onto a fresh main-based branch.
- PR #114 Dhan read-only adapter exact head `96e9a8d08dea8beccdbafaa3b22f952f8f7e9fd3`: successful Push runs `51947349554` and `51946010026`, plus PR run `51784498954`. Provider-issued sequence continuity and live entitlement remain unverified.
- PR #115 walk-forward leakage regression exact head `65818e7719a2b26b63b04a5965fe5b57f1deac2a`: Push `51942175832` and PR `51942179993` successful; PR is still marked non-mergeable in the current metadata snapshot.
- PRs #128–#132 are stacked in a dependency chain (#128 → #129 → #130 → #131 → #132). Their latest inspected Push runs were successful, but several had no PR-event run. Do not reorder or merge the chain based only on Push CI.
- Safety remains unchanged: ₹20,00,000 simulated paper capital; 0.5% planned risk ceiling per trade inclusive of estimated costs; human YES/NO approval; independent Risk Guardian veto; kill switch; no live orders or production deployment.
- Next: recheck exact-head CI for PR #113's new evidence pagination head; then create a fresh main-based selective outbox/lifecycle reconciliation branch only after reviewing current main implementations and PR #118/#125 diffs.


## Continuous engineering run — 2026-12-26 20:42 IST

- Rechecked open PRs and issues. PR #113 remains open/draft at exact head `fa0937c5b92356c4e5bd8eb8237657d4fb03e715`; Push run `51959747349` and PR run `51959749380` both completed successfully.
- PR #137 market-data quality gate exact head `d59b6b2c82133678c078ae3a19b61c36b337e6af`: Push `51965280678` and PR `51965284945` successful.
- PR #138 Dhan historical connector exact head before correction `704760bbaee42e21f53a9c462eb8d08998ce4086`: Push `51965595479` and PR `51965597505` successful, but review found a timestamp semantic defect despite CI.
- Dhan v2 timestamps are Unix epoch seconds. The adapter initially added those values to a 1980-IST base, which would shift candle dates by decades. Corrected source in `28f64db33f2822e30de119fe9b9602c05528dbf1` to use `datetime.fromtimestamp(..., Asia/Kolkata)`; corrected fixtures in `23aa44ed8474afb767ce994e840271377408b5a0` to generate Unix epoch seconds. PR #138 body now records this correction. Exact-head Push `51966496533` and PR `51966498816` are in progress; no pass is claimed.
- PR #136 historical CSV validator exact head `deb861d5e8aad91099e707f30902fea661676fa9` failed both Push `51965696461` and PR `51965705396`. Ruff and CrewAI passed; pytest failed because the empty-file and header-only fixtures reused the same path, so the first fixture was overwritten. Corrected the test helper to accept distinct filenames in commit `f1cd295bb86c4e95cfec7c34fe7597c4d9592db3`. Re-fetched the test file and verified distinct `empty.csv` and `header-only.csv` paths. Exact-head Push `51966465557` and PR `51966470396` are in progress; no pass is claimed.
- PR #118 remains stacked on `chatgpt/paperbroker-audit-failure-state-recovery`, not main. Its outbox/lifecycle work is not safe to wholesale transplant; preserve SQLite transaction atomicity and separately document JSONL at-least-once delivery.
- External Dhan entitlement, account identity and provider live feed remain unverified; no credentials or live account calls were used.
- Next: recheck exact-head CI for PRs #136 and #138; if either fails, inspect logs and repair. Then continue a fresh main-based, narrowly scoped audit-outbox integration and strategy evidence validation.
- Safety unchanged: ₹20,00,000 simulated paper capital, 0.5% planned per-trade risk ceiling inclusive of estimated costs, mandatory human YES/NO, independent Risk Guardian veto, kill switch, paper-only; no live orders, production deployment or PR merge without explicit owner approval.


## CI repair follow-up — 2026-12-26 20:50 IST

- PR #136 correction commit `f1cd295bb86c4e95cfec7c34fe7597c4d9592db3` passed exact-head PR workflow `51966470396` (Python 3.11, Python 3.13 and CrewAI all successful). Exact-head Push workflow `51966465557` was rechecked and all three jobs completed successfully.
- PR #138 timestamp correction was caught by CI: Ruff UP017 rejected `timezone.utc` in the new Unix-epoch fixture. Corrected to `datetime.UTC` in commit `286bf297f614b0978fd7de517a3b4cc68a339d1f`. The prior exact-head runs `51966496533` and `51966498816` failed at Ruff before pytest; this latest head requires fresh exact-head CI and is not yet verified.
- Re-fetched PR #138 test file after the lint correction; blob `7b112e2bb98a92be03b18e5227b66f78043ffee2` contains the UTC alias.
- Next: check exact-head CI for PR #138 at `286bf297f614b0978fd7de517a3b4cc68a339d1f`, repair any new failures, then inspect current main and begin the narrow mainline audit-outbox reconciliation. Do not merge any PR.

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


## Audit outbox constructor transaction ownership — 2026-12-29

- PR #142 adds an idle-connection precondition before schema initialization. Constructing the borrowed-connection outbox while a caller transaction is active now fails closed before any DDL is attempted.
- Regression test: `test_outbox_initialization_rejects_active_caller_transaction_without_rollback`; it proves the caller's pending row can still be committed and that no outbox table was created as a side effect.
- This is an isolated outbox primitive only. It is not yet wired into PaperBroker lifecycle mutations; JSONL delivery remains at-least-once and consumers must deduplicate by event ID.
- Exact-head CI must be checked for the resulting commit before claiming tests passed.


## Audit outbox schema constraint verification — 2026-12-29

- Strengthened constructor validation beyond column-name equality: require a single-column event_id primary key, NOT NULL payload/created_at/attempts, attempts DEFAULT 0, and the non-negative attempts CHECK constraint.
- Added malformed same-column schema regressions for a missing event_id primary key and a missing attempts CHECK. Both must fail closed rather than being accepted as compatible.
- This remains an isolated outbox primitive; PaperBroker lifecycle wiring and JSONL delivery recovery are not claimed.
- Exact-head CI is required before tests can be described as passing.

- Follow-up correction: the CHECK-schema matcher was normalized to a single regex escape per token; exact-head CI will verify the validator and malformed-schema fixtures together.


## Persisted JSON non-finite constant hardening — 2026-12-30 00:42 IST
- Source commit: 686023a920107ffd66d0753468147af8c8002d2f — `SqliteAuditOutbox.pending()` now rejects JSON parser constants NaN, Infinity and -Infinity via an explicit parse_constant rejection hook. Python's default json.loads accepts these non-standard tokens; accepting them would bypass enqueue's allow_nan=False invariant when rows are corrupted or externally modified.
- Regression commit: 5f54b86f8d687920dfb741a3e1228d971d383a60 — parameterized persisted-payload tests cover NaN, Infinity and -Infinity in addition to malformed/non-object JSON.
- Verified source blob: f7c761433bdce1531f177666e8184bb6d6f66a98; test blob: 104d338a1651127004038696d499aa60888682cb. Both were re-fetched from branch `chatgpt/sqlite-audit-outbox-primitive-2026-12-26` after writes.
- Exact-head CI has not yet been observed for the resulting branch head; no test-pass claim is made.
- Limitation: this is persisted-payload validation only. Outbox-to-PaperBroker lifecycle wiring and SQLite/JSONL delivery recovery remain separate gates.
- Next: exact-head CI inspection; then review lifecycle adapter design against PR #118 dependencies without transplanting its divergent stacked history.


## Audit outbox delivery-attempt input validation — 2026-12-30 01:50 IST
- Test commit: d8e2d61f70d98c94f5ee9bbbd99cd84fe4a4c75d — parameterized invalid event IDs (empty, whitespace-only, None, integer) are rejected by record_delivery_attempt without incrementing the pending event's attempt count.
- Test blob: d4037a3c24c7153c0c84c186803047954060645e.
- The existing implementation already rejects these identifiers; this commit closes a missing regression-coverage gap and asserts no mutation on invalid input.
- Exact-head CI for this commit must be checked before claiming test success.
- Existing PR #142 exact-head workflow runs observed for commit 5ac7bcfae26d19ebe92fe8e18e4ca0087451163e: Push run 51981345307 and Pull Request run 51981351627 both completed successfully. The newly added regression is not covered by those earlier runs.
- Next: inspect the new commit's exact-head CI; then evaluate transactional lifecycle integration with PaperBroker on a fresh-main dependency-complete branch, avoiding duplicate work with PR #118.


## Run checkpoint — 2026-12-30 02:50 IST
- Branch: chatgpt/sqlite-audit-outbox-primitive-2026-12-26 (existing Draft PR #142; no duplicate branch/PR created).
- Source update: 27a0010f36121f4d36ef402b665523b338bf23c6; blob 6abe1e05b37be85b100b2a1b8a9e6045601ecb24. Added explicit datetime type validation for enqueue created_at before timezone access; non-datetime inputs now fail with AuditOutboxError rather than leaking AttributeError.
- Regression update: 624ab06145fb191ebe70821cd3dd893e22fb6d83; blob 8f265bbc335cd911ba3dc275c71b2b2e1688d50f. Parameterized strings, integer and object timestamp cases; asserts caller transaction remains active and no outbox row is inserted.
- Exact-head CI has not yet been observed for these commits. Earlier runs for a5536908 are not evidence for this head.
- Next: inspect exact-head Push/PR workflows; then continue shared-transaction lifecycle integration with PaperBroker, preserving at-least-once JSONL delivery semantics.
- Safety: paper-only; no credentials, broker calls, live orders, deployment, risk-policy changes or merge.

## Exact-head CI completion — 2026-12-30 02:54 IST
- Source/test/ledger head before this documentation-only update: `409996ffe26e2ec96a5a194bc1c0ade68cb7a646`.
- Push workflow `52616416069`: completed success; jobs `crewai`, `test (3.11)`, `test (3.13)` all passed.
- Pull Request workflow `52616420112`: completed success; jobs `crewai`, `test (3.11)`, `test (3.13)` all passed.
- This exact-head evidence covers the enqueue timestamp type guard and its parameterized regression. A later documentation commit will have a different head and must be checked separately.
- PR #177 historical Ruff E501 logs were inspected; current branch file is already multiline, but current PR head still needs exact-head reconciliation.

## Audit outbox post-delivery retry guard — 2026-12-30 04:43 IST
- Test commit: `ad95593f5d94cbdf2fa162f2015ddec9ae15b5ee`; test blob `5e17ad6830ae9e7c4ba461ab5543ece7ad443a6a`.
- Added a regression proving that a delivered event cannot accrue a later delivery attempt: `record_delivery_attempt` must reject it, pending remains empty, and persisted attempts/last_error remain unchanged.
- This is test-only; implementation already scopes attempt updates to undelivered rows. Exact-head CI is required before claiming success.
- Next: inspect exact-head CI, then reconcile PR #118's shared-transaction lifecycle implementation with PR #181's nonce/order transaction before selecting a minimal integration patch. Do not transplant divergent history or duplicate the outbox primitive.
- Safety: paper-only; no credentials, live broker calls, deployment, risk-policy changes or merge.

## Strict persisted JSON exponent validation — 2026-12-30 05:47 IST
- Source commit: `2866862cc5ae05f7ba926257f30e46461be89ac1`; source blob `6aa517547dfb4db202ee5f9647d18bba9e8aa78b`.
- Test commit: `8373e627315d78a6f3cb9699db68bb70e22f0d26`; test blob `00cf739f53dacdb350e150bbc65e0b189372a233`.
- Added strict float parsing for persisted JSON: exponent values such as `1e999` decode to infinity in Python's default JSON parser despite containing no NaN/Infinity token. The outbox now rejects non-finite decoded floats using `math.isfinite`.
- Added `{"price":1e999}` to the corrupt-payload regression matrix.
- These commits are pushed to the existing PR #142 branch; exact-head CI has not yet been observed. No test-pass claim.
- Next: inspect exact-head CI and selectively reconcile PR #118 lifecycle dependencies with PR #181's nonce/order transaction. Keep JSONL delivery at-least-once with event-ID deduplication.
- Paper-only; no credentials, live orders, deployment, risk-policy changes or merge.


## Persisted outbox attempt-count validation — 2026-12-30 06:47 IST
- Source commit: `a79d65997f969d2eac9769b566ce9624ae50a31b`; blob `f24965af8a99aefb074f2b022a790c0073e66b32`.
- Test commit: `bd45d11cd2ae54d586a98db09dbf1a086499c9cd`; blob `9f66eb44cba39b3bb18385ba6fd53c319d73d518`.
- `pending()` now fails closed when a persisted attempts value is not a non-negative integer (including SQLite values with dynamic storage classes); boolean values are also rejected.
- Added parameterized corruption tests for text, negative and fractional attempt counts; each expects an explicit `AuditOutboxError`.
- Exact-head Push and Pull Request CI have not yet been observed for this new head. No test-pass claim.
- Next: inspect exact-head CI; then review PR #118 lifecycle semantics and implement the smallest fresh-main integration with PR #181's nonce/order transaction. Do not transplant divergent history.
- Paper-only; no credentials, live orders, deployment, risk-policy changes or merge.


## Outbox corruption error preservation — 2026-12-30 06:47 IST
- Follow-up source commit: `942c7f51423b259bd26991e4ce3a87e3df903fe7`; blob `798f33b9e525d5bb8c5e0f1ab09f83f54c09eb07`.
- Preserved explicit `AuditOutboxError` messages before the generic JSON parser exception handler. This is required because `AuditOutboxError` subclasses `ValueError`; without the dedicated except clause, the new attempt-count corruption error would be incorrectly rewritten as a payload-corruption error.
- Exact-head CI from the preceding head `0d6beafaacc03384f1f0335f3cdaf51ffa32d6e5` is still running (Push run 52653337700; PR run 52653346706) and does not cover this follow-up commit.
- Next: fetch exact-head Push/PR runs for the new source commit and inspect results. Paper-only; no broker credentials, live orders, deployment, risk-policy changes or merge.


## Exact-head CI failure diagnosis and regression-fixture correction — 2026-12-30 07:46 IST
- Inspected Push run `52653389156` and Pull Request run `52653391086` for prior head `80efe9c01ffd50a45c71029e6c5b9b7bd9953971`.
- Ruff passed in both Python jobs; CrewAI passed. Both Python 3.11 and 3.13 pytest jobs failed only at `test_pending_rejects_corrupt_delivery_attempt_count[-1]` because the test attempted a negative UPDATE while the production schema correctly enforced `CHECK (attempts >= 0)`.
- Corrected the corruption fixture in commit `5a487110cdbe5bd16f04347a61f13a52d79c81ce` (test blob `2eb63cca4335b3cd97d73349a14ef6a8562af8e6`): enable SQLite `PRAGMA ignore_check_constraints` only around the deliberate corrupt-row UPDATE, then immediately restore constraint enforcement. This tests fail-closed read validation without weakening the production schema.
- Exact-head CI for the correction commit is not yet available; no pass claimed. Next: inspect new Push/PR workflows, then add transactional outbox enqueue to the existing PaperBroker+Guardian lifecycle only after reconciling the current PR #118 dependency graph. Keep all work paper-only; no credentials, live orders, deployment, policy changes or merge.


## Outbox connection identity integration seam — 2026-12-30 07:46 IST
- Added read-only `SqliteAuditOutbox.connection` property so consumers can verify that the outbox borrows the exact PaperBroker/Guardian SqliteStore connection before relying on atomicity.
- Source commit: `b604b1c51bcdc443ca7ce9975fb4b10355962780`; blob `1ee25eb42a46cf825fb38150258c1b9c3ea89ef8`.
- Regression commit: `5991eec71ceb82524bcbab085d95ad9b6ae1cfa5`; blob `eb79089352d289972b491ad4358b0f08998425ee`. Test asserts object identity, not merely database path equality.
- Prior CI failure root cause: the negative attempts corruption test violated the production CHECK constraint before it could exercise pending() validation. Corrected fixture commit `5a487110cdbe5bd16f04347a61f13a52d79c81ce`; ledger commit `d55b293e01f8f3df1169f33b42e2351f6a92f317`. Exact-head workflows for that correction were queued/in progress at last lookup.
- This connection property is an integration seam only; PaperBroker has not yet been wired to enqueue outbox intent. Next: verify CI on the newest head and then add a narrowly scoped PaperBroker integration using the exact shared connection, with rollback tests for enqueue failure.
- Paper-only; no credentials, live orders, deployment, risk-policy change or merge.

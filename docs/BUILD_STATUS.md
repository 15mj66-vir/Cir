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


## Guardian nonce schema integrity — 2026-12-27

- Fresh main-based branch: `chatgpt/guardian-nonce-schema-integrity-2026-12-27`, based on `c3be25191128c9ba0010236bf3401f06fdd0c7f2`.
- Commit `e522a637746941f6f4ef215aa5c5325f6e61e5a4` strengthens existing-ledger validation: exact TEXT types, NOT NULL constraints, and composite primary-key order `(guardian_id, nonce)` are required, not merely matching column names.
- Commit `aa337666825a044610f1e334f69f506decc15dae` adds a regression test for a schema-version-1 database whose columns match but whose primary key is incorrectly only `nonce`.
- Source blob: `679ac4d33a2b51b1e28c70f2e84f44bb65737f14`; test blob: `8303890e33a81c47f58a99193dd6ff3cc4b7f18c`.
- This closes a fail-open schema-validation gap: the old validator checked names only and could accept a table that did not enforce Guardian-scoped nonce uniqueness.
- CI has not yet been observed for the final head; no test pass is claimed.
- Paper/research only. No credentials, broker orders, production deployment, risk-policy changes or merges.
- Next: inspect exact-head CI; then add concurrency/restart tests against a deliberately malformed or altered schema and reconcile the Guardian/PaperBroker integration with current main.


- Follow-up commit `42b20c0dc751eedfaa0b9b10ba78947cf95dfbe6` makes SQLite declared-type inspection robust when a malformed column has no declared type; invalid declarations normalize to a mismatch and fail with the ledger's controlled schema error.
- Follow-up regression commit `9680b0f9afe6ba63d2ffd7e4ce6fb6c2c8dc8ff6` covers a version-1 table with a missing declared type.
- Latest source blob: `d55aec51fe7e1c7c11b6103b100fd6d7c893a3d4`; latest test blob: `48a926c2d4d407cd5fa606e5df6d50b0da6257fb`.
- Latest head CI must be checked for this exact commit; earlier queued workflow does not certify subsequent commits.

- Final run checkpoint commit: `c9d635355ab9213427d7d29e21db410f7309cb43`. Exact latest branch head must be verified from PR #170 metadata before the next CI decision.


## Guardian nonce runtime input validation — 2026-12-27

- Extended fail-closed validation on the consume_in_transaction path: non-string Guardian IDs/nonces and non-datetime explicit timestamps now raise GuardianNonceLedgerError rather than leaking AttributeError/TypeError.
- Added parameterized regression cases proving invalid runtime types leave the caller-owned transaction active and insert no nonce row; the caller retains transaction ownership and rolls back.
- Source and test changes are committed on the existing PR #170 branch; exact commit/blob IDs and exact-head CI must be recorded after GitHub confirms the writes.
- Next: inspect PR #170 CI for the preceding head, then verify the new head; continue PaperBroker lifecycle failure-recovery review. No live broker or credential use.


## Guardian nonce schema regression expansion — 2026-12-27

- Added tests proving schema validation rejects nullable `proposal_hash` and `consumed_at` columns even when the column names/types and composite key otherwise appear valid.
- Added a regression for reversed composite primary-key order; Guardian-scoped uniqueness must be exactly `(guardian_id, nonce)`.
- Test commit: `e83364730edf5cdd6bb09cbb9189ef45daf014d2`; test blob: `24cd630badbe8c3ae7168477d60056fb97e0c25e`.
- Exact-head CI for the new test commit is pending verification; previous successful CI does not certify this commit.
- Next: fetch exact-head Push and PR workflow results, inspect any failures, then continue lifecycle failure-recovery work without merging.


## Caller-owned nonce replay rollback contract — 2026-12-29 15:45 IST

- Added `test_shared_transaction_duplicate_replay_does_not_rollback_callers_work` to the Guardian nonce ledger suite.
- The test begins a caller-owned SQLite transaction, consumes a nonce, attempts a duplicate, asserts the replay is rejected while the transaction remains active and the first write remains visible, then explicitly rolls back and verifies the nonce is absent.
- This protects the ownership boundary required by PaperBroker: `consume_in_transaction` must not commit or roll back the caller's transaction when rejecting replay.
- Test commit: `22b4a77a6ace1393410dec303bf0625a31bf6e10`; test blob: `b272780a125d97aa35072491e8695ae0aa3ae58b`.
- Prior PR #170 head `481955751c90912b585e9225303db695605701df` had Push run `52043089588` and PR run `52043093801` successful across Python 3.11, Python 3.13 and CrewAI. This new test commit requires fresh exact-head CI; no pass is claimed.
- Next: verify the new exact-head workflows, then reconcile this schema-validation change with PR #181's shared-connection PaperBroker integration without creating a duplicate branch or weakening BaseException rollback.
- Paper-only; no credentials, live orders, deployment, risk-policy change or merge. Preserve mandatory human YES/NO, independent Guardian veto, kill switch, ₹20,00,000 paper capital and 0.5% planned per-trade risk including estimated costs.


## Caller-owned SQLite transaction preservation — 2026-12-29 19:49 IST

- Found a transaction-ownership defect in `GuardianNonceLedger.consume()`: when called on a shared connection already inside a caller transaction, `BEGIN IMMEDIATE` raises, and the generic exception handler could roll back the caller's transaction.
- The same ownership hazard existed during ledger initialization on an already-active shared connection.
- Source commit: `af94b4817f7f9fcaead1d4431333363352d10bef`; test commit: `b903f3ccfa0ff72275d6c8f6a9bddb4339ab7283`.
- Added regressions proving standalone consume and initialization reject an active caller transaction without rolling back caller-owned work.
- Exact-head CI is pending; no test-pass claim. Next: inspect both Push and pull_request workflows on the exact PR #170 head, repair any failures, then add concurrent PaperBroker submission/replay coverage across independent connections.
- Paper-only; no live orders, credentials, deployment, risk-policy changes or merges.


## Nonce ledger interruption rollback — 2026-12-29 19:49 IST

- Extended transaction cleanup in the nonce ledger's owned initialization and standalone-consume scopes from `Exception` to `BaseException`, ensuring interruption after a nonce insert rolls back the owned transaction.
- Source commit: `63a668dc6c6fbcedd6bfb372499befd6b8dd814e`; regression commit: `c5168a744edbaddb1e88302a7b18e92676305ad4`.
- The regression injects a custom `BaseException` after the nonce insert and verifies the connection is no longer in a transaction and the nonce is absent.
- Combined with the preceding active-transaction ownership guards, standalone APIs reject caller-owned transactions before entering their rollback handlers.
- Latest CI must be inspected on the final PR head; no pass claim until both Push and pull_request workflows complete.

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


## Trailing-stop persistence rollback — 2026-12-27

- Fresh main-based branch: `chatgpt/paper-trail-stop-save-rollback-2026-12-27`.
- `PaperBroker.trail_stop` previously changed the in-memory protective stop before calling `_save()`; if persistence failed, the method raised while leaving memory at a stop that was not durable.
- The mutation now restores the previous stop on any save exception and re-raises. A regression test injects a failed save and asserts the previous stop remains active in memory.
- Source commit: `97605db74860f718f8d8a82c24e462ae5f6d516a`; blob: `3b434663ca070e6182e6d13fdb8997183d328531`.
- Test commit: `4c707b0e1b2b111bd9d9a479bef84ffba76b2319`; blob: `a0cc2927e41a427ad70819792b2c6ba8bc03c83f`.
- Exact-head CI pending; no local test execution or pass is claimed.
- Next: inspect kill-latch durable restart implementation in PR #118 and selectively port only after complete dependency and ancestry review.


## Trailing-stop audit consistency — 2026-12-27

- Follow-up on PR #172: PaperBroker.trail_stop previously appended a stop_moved audit event before the durable snapshot write. When _save() failed, the stop was restored but the append-only audit still falsely recorded a move.
- Moved the audit append after successful persistence. A failed save now restores the prior stop and emits no stop-moved event.
- Added a regression assertion that the audit entry count and stop-move events remain unchanged after simulated persistence failure.
- Source commit: 76e7531db72ec94061eec76b4c74f3d921a5be2c; source blob: c03aa367b499a04b4694a96082eacb7a2568ba2f.
- Test commit: 2e64eeb1094548dd97bdb2880b6a2d376f493b60; test blob: 49778979c732772b981023fcf0ae900ea47d5fe0.
- CI for the updated head is pending; do not claim pass until both Push and PR workflows finish on the exact latest head.
- Next: inspect durable kill-latch implementation and dependency graph before any selective main-based port.


## Run 11 CI recheck — 2026-12-27

- On head 535e63e94f10363343cb244b471ad35e8f2d162a, Push workflow 52062096194 completed successfully.
- PR-event workflow 52062097778 remained in progress at the recheck; no PR-event success is claimed.
- The follow-up change ensures stop_moved audit events are appended only after a successful durable state save. Source/test/ledger blobs at that head were fetched and verified.
- PR #113 exact head fa0937c5b92356c4e5bd8eb8237657d4fb03e715 has successful Push 51959747349 and PR 51959749380 workflows.
- PR #118 remains 113 commits ahead and 17 behind main; PR #125 is stacked on PR #118. Both include overlapping emergency-latch work, so do not create a duplicate latch port until those dependencies are reconciled.
- Current PR #172 follow-up next step: verify PR-event CI on the new documentation head, then review PR #125's exact diff and determine the smallest safe integration unit.


## Trailing-stop audit success-path regression — 2026-12-27

- Added an explicit assertion to the existing successful trailing-stop path: after a successful durable stop update, the hash-chained audit contains a stop_moved event for the position.
- This complements the failure-path assertion that failed persistence emits no stop_moved event.
- Test commit: 5e3cbc0de3c4d0721223b1ba9d038ad04203e7e9; test blob: 52aa3d4826f501b885f84b96ce2978f30c14db19.
- New exact-head CI is pending; prior-head success does not certify this commit.


## Cancel persistence rollback — 2026-12-27
- Found a second PaperBroker snapshot consistency gap in `cancel()`: it changed an OPEN/PARTIAL order to CANCELLED before `_save()`; a failed save left in-memory order state different from the durable snapshot.
- Restored the prior order state on any save exception and re-raised. The cancellation audit event is emitted only after persistence succeeds.
- Source commit: `6eda465942508553e32bd81cfb29244824502e9b`; source blob: `785e083a980728c0ca0962b051c4f9657a6c5bf5`.
- Regression test commit: `fc9a9c2dccc5d7a015e55c41797862e0eac0b2e2`; test blob: `f41b0b2cd09226537b9eb384f7b59dca8a0b1c26`.
- Test injects a failed snapshot save and asserts the order remains OPEN, no position is created, and no false cancelled audit event is appended.
- Exact-head CI is pending; no local test or pass is claimed.
- Remaining boundary: snapshot persistence and JSONL audit append are not one atomic transaction. Durable lifecycle outbox integration remains required.
- Next: inspect exact-head Push/PR CI; then extend rollback coverage to other non-outbox lifecycle mutations without duplicating the existing PR #118 implementation.


## Resume fail-closed persistence — 2026-12-27

- Found that PaperBroker.resume cleared the in-memory kill flag before saving; a failed durable write could leave the running process accepting new entries despite the prior kill state.
- Changed resume to restore the previous kill flag and re-raise on persistence failure. The resume audit event is emitted only after successful save.
- Added regression test `test_resume_persistence_failure_keeps_kill_switch_active`, asserting the switch remains active and no resume audit entry is appended when persistence fails.
- Branch: `chatgpt/paper-trail-stop-save-rollback-2026-12-27`; base: main. Existing Draft PR #172 reused; no duplicate PR created.
- Exact parent: `e1ab501662fed91705242b0f3994f65a9ec6b770`. New exact-head CI must be checked after commit; no test pass is claimed from local execution.
- Next: verify exact-head CI, then test durable emergency-latch resume and restart recovery on a dependency-complete main-based branch.


## Close-failure recovery invariant — 2026-12-27

- Added assertions to `test_close_persistence_failure_preserves_in_memory_position_and_pnl`.
- If the close snapshot fails after the partial entry cancellation has been durably saved, the position remains open, realised P&L is unchanged, and the entry order remains CANCELLED.
- A subsequent quote is exercised to prove the cancelled entry cannot refill while the position remains open; no false `closed` audit event is accepted.
- Test commit: `71edfb627b4eed76f0424f5c5b15ffcd62d11c25`; test blob: `f97bbb746ceafa4d49cc2c30d360fb434dd402ee`.
- Exact-head CI for this new commit is pending; no pass is claimed.
- Next: verify current-head Push and PR workflows, then inspect the durable emergency-latch startup wiring before any integration.


## Exact-head CI failure repair — 2026-12-27 14:47 IST

- PR #172 head `966fb08908c90dd66a4a949a08f764db807c4ca4` Push run `52080391990` and PR run `52080398620` both failed in Python 3.11/3.13 pytest; Ruff and CrewAI jobs passed.
- Logs identify one incorrect test setup, not a production-code failure: `test_close_persistence_failure_preserves_in_memory_position_and_pnl` supplied the entire order quantity to the initial quote, so the order became FILLED before the close attempt. The assertion expecting CANCELLED was therefore invalid.
- Corrected the fixture to supply one lot and explicitly assert PARTIAL before close, then retain the intended invariant: cancellation persists, failed close preserves the position/P&L, and a later quote cannot refill the cancelled entry.
- This is a regression-test setup correction only; no PaperBroker runtime behavior changed.
- New exact-head CI must be checked after commit. No pass is claimed until Push and PR workflows complete.
- Next: inspect PR #118 outbox/nonce integration dependency and determine a small fresh-main port only if all required shared-connection APIs can be moved cohesively.


## Close-failure regression correction — 2026-12-27 15:43 IST

- Latest preceding head `a6537bc01073a05633d3b7cb51f6d83da566f477` still failed exact-head Push `52086989857` and PR `52086992140`: both Python pytest jobs reported the entry order remained PARTIAL, not CANCELLED.
- Root cause: the test monkeypatched every `_store.save` call to fail. `close()` first calls `cancel()`; that first persistence failure correctly rolls cancellation back to PARTIAL, so the test never reached the intended close-snapshot failure state.
- Corrected test commit `0227c01e79763a17d9af8718122fede35dd84d0f` wraps the original save: first save persists partial-entry cancellation; second save (close snapshot) raises. It asserts exactly two save calls and retains checks for open position, unchanged P&L, CANCELLED entry, no false close audit, and no later refill.
- Test blob verified from GitHub: `49f11bf117f5e7673a1e34502b31602df7798c27`.
- This correction changes test failure injection only; no runtime code changed. Fresh exact-head Push and PR CI required; no pass claimed.
- Next: verify this head's CI, then continue independent nonce/outbox integration inspection. Do not merge or enable live execution.

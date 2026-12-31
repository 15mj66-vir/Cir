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


## SQLite transaction interruption rollback — 2026-12-29

- Fresh-main branch: `chatgpt/sqlite-baseexception-rollback-2026-12-29`, created from `main` at `c3be25191128c9ba0010236bf3401f06fdd0c7f2`.
- Finding: `SqliteStore.transaction()` rolled back only on `Exception`. `KeyboardInterrupt`, `SystemExit`, and other `BaseException` interruptions could escape while leaving the connection inside an open transaction.
- Change: rollback now runs for `BaseException` and the original interruption is re-raised. This is transaction cleanup only; it does not suppress cancellation or claim process-crash recovery beyond SQLite's durability semantics.
- Regression: inject `KeyboardInterrupt` after a transactional paper-state update; assert the original state remains and `connection.in_transaction` is false.
- Files: `src/akhand_arth/store.py`, `tests/test_paper.py`, `docs/BUILD_STATUS.md`.
- Validation: pending exact-head CI; no test-pass claim until CI completes.
- Next: extend interruption tests to Guardian nonce + order-state atomic rollback, then reconcile PR #118 lifecycle outbox against main.

- Follow-up regression: `test_guardian_nonce_and_paper_state_roll_back_on_base_exception` injects KeyboardInterrupt after nonce insertion and paper-state write inside the shared transaction; both are absent after rollback. Exact-head CI remains pending.

- Follow-up nonce-ledger hardening: both ledger-owned transaction scopes (`_initialize_or_validate` and `consume`) now roll back on `BaseException`; a regression injects KeyboardInterrupt after nonce insertion and verifies no replay record remains and the connection is out of transaction. Latest CI must be re-triggered and verified at the new head.

## Kill-switch resume interruption hardening — 2026-12-29

- Finding: PaperBroker.resume cleared the in-memory kill latch before persisting resumed state. If persistence raised or was interrupted, the running process could appear un-killed while durable state still recorded killed.
- Change: preserve the prior latch state and restore it on any BaseException from the durable save. Re-raise the interruption; emit the resume audit event only after save succeeds.
- Regression: test_resume_persistence_interruption_keeps_kill_switch_latched verifies KeyboardInterrupt leaves both in-memory and persisted kill state enabled and no SQLite transaction open.
- Latest branch commits: source 199aa0e09c9f8df2da149638b524fd27cfab44c9; test b152ab1112272e8d4b85163f219d42ce8b68a2f7. Exact-head CI must be checked; no test-pass claim until CI completes.
- Next: verify exact-head CI, then add failure-injection coverage for kill persistence and reconcile PR #118 lifecycle outbox selectively against current main.


## Exact-head CI recheck — 2026-12-29 03:46 IST

- GitHub PR search currently reports PR #181 head `3d7e58b4af1bbd550d9d07f10b1b25a1c605cd6e` on branch `chatgpt/sqlite-baseexception-rollback-2026-12-29`.
- Exact-head Push workflow run `52366925928` completed successfully; exact-head Pull Request workflow run `52366956014` completed successfully. Both are Python CI workflow runs with successful conclusion.
- The branch's current `guardian_nonce_ledger.py` blob is `b243c527bd1a0a65320f8ed9f80338f78b5338e3`; re-fetch confirms both ledger-owned transaction scopes use `except BaseException` with rollback and re-raise. A stale SHA fetch of this file returned an older blob and a contents-API update correctly conflicted; no stale write was forced.
- Next: inspect the exact PR #118 current branch and port only missing lifecycle/recovery semantics to a fresh-main branch. Preserve the distinction between atomic SQLite event intent and at-least-once JSONL delivery.


## PaperBroker fill/close interruption compensation — 2026-12-29 04:49 IST

- Finding: `PaperBroker.on_quote` and `_close` restored in-memory mutations only for `Exception`; a `KeyboardInterrupt` could bypass compensation after a failed persistence call.
- Change: both mutation guards now catch `BaseException`, restore the pre-mutation order/position/P&L state, and re-raise the original interruption. No interruption is suppressed.
- Source commit: `e20585ffcb1276edda37610e26b22c9c692434b9`; source blob: `963faa879aba4fe39f258efc47e12b7aa7425a16`.
- Regression commit: `70f351669961ec875055a7f75d795612899a04b5`; test blob: `5e7743bb8edc1ed220bba6ea7fe8ade4627da65d`.
- Tests inject `KeyboardInterrupt` during fill and close persistence and assert order/position/realised-P&L state is restored in memory.
- Exact-head CI has not yet been checked for these commits; no test-pass claim is made.
- Next: inspect exact branch head and CI, then add transaction-bound lifecycle audit intent; keep JSONL delivery at-least-once and fail closed on partial records.


## PaperBroker cancel/stop interruption compensation — 2026-12-29 05:47 IST

- Rechecked PR #181 exact-head CI: Push run 52407158100 and Pull Request run 52407167451 both completed successfully; each passed Python 3.11, Python 3.13 and CrewAI jobs.
- Additional review found two remaining in-memory mutation gaps on the same branch: cancel changed order state before persistence without compensation; trail_stop changed the position stop and wrote its audit record before persistence.
- Corrected cancel to restore the previous working state on any BaseException and re-raise. Corrected trail_stop to persist the new stop before audit append, restoring the prior stop if persistence fails or is interrupted.
- Added KeyboardInterrupt failure-injection tests for cancel and trailing-stop persistence; each asserts in-memory state restoration and no open SQLite transaction.
- This change is committed after the previously CI-verified head; its exact-head CI is pending and no pass is claimed.
- Next: verify exact-head CI; then inspect PR #118 lifecycle outbox recovery and selectively port only missing functionality to a fresh-main branch. JSONL delivery remains at-least-once, not a distributed transaction.


## Paper kill interruption regression — 2026-12-29 11:51 IST

- Added a focused test that injects KeyboardInterrupt during the initial durable save in PaperBroker.kill().
- The regression asserts the in-memory kill gate remains closed, the interrupted working order is not filled by a subsequent quote, no position is created, and the SQLite connection is not left in a transaction.
- Test commit: aad713b0f7d977f3a8c6cb564f3e04e41130519b; verified test blob: 6342a2f44d94ba8dde62b18af4a7ba393ef34956.
- This test covers in-process fail-closed behavior only. Because the simulated save is interrupted, it does not prove kill persistence across process restart; independent EmergencyKillLatch durability remains a separate integration requirement and must be validated on its own PR/branch.
- New exact-head Push and PR CI are pending; do not claim test success until both are checked.
- Paper only; no live order, credentials, deployment, risk-policy change or merge. Preserve human YES/NO, independent Risk Guardian veto, kill switch, ₹20,00,000 paper capital and 0.5% planned per-trade risk including estimated costs.


## Kill regression CI repair — 2026-12-29 12:47 IST

- Exact-head Push run 52463747652 and Pull Request run 52463753180 failed on the new kill-persistence interruption test. Ruff passed in Python 3.11/3.13; pytest aborted after reporting a simulated KeyboardInterrupt (220 passed, 1 skipped before abort). CrewAI passed in both workflows.
- Root cause was test-harness interaction: pytest treats KeyboardInterrupt as a session-level interrupt even when raised inside the test's expected-exception context. This did not indicate a production rollback assertion failure.
- Corrected the regression to raise a dedicated custom BaseException subclass, preserving coverage of the BaseException rollback path without triggering pytest's global KeyboardInterrupt handler.
- Test commit: d3c497f8c027034e1d5f781898d471f57bb2cd59; test blob: 7facb2d423da5a2e65702cea82d0c2a89b69f69c.
- Exact-head CI for the corrected commit is pending. No test-pass claim.
- Next: verify corrected PR #181 CI; then continue durable emergency kill-latch restart coverage and selective outbox integration. Paper-only; no live orders, credentials, deployment, risk-policy change or merge.


- Follow-up test hygiene: the kill-interruption regression now closes its owned SqliteStore after assertions, addressing the Python 3.13 unclosed-database ResourceWarning observed in the failed CI log. Commit: d6c43d429c56cb541faa0b03058f71cb898bf13f; test blob: 6f4497e7a71e237b67e472fb2cd553a4466e0b4f. CI remains pending for the latest branch head.


## Controlled interruption regression coverage — 2026-12-29 13:50 IST

- Re-inspected current main and open PRs. PR #113 remains green at exact head `a6616de998a49c3d6faa2320effe64da492aa1d6`: Push run `52006740933` and PR run `52006675748`, both successful.
- PR #181 branch already contained the kill-specific custom BaseException regression and explicit store close, but three earlier store/Guardian/trailing-stop interruption regressions still raised raw KeyboardInterrupt. Pytest treats that exception as a session interrupt, so those tests were not safe to execute in the same coverage-gated suite.
- Commit `6ae8c4a41dd5b4925b929f08a29454284e3b0f33` replaces the eight targeted raise/expectation occurrences across those three regressions with a dedicated `SimulatedStoreInterruption(BaseException)`, preserving BaseException rollback coverage without invoking pytest's global interrupt handler.
- Test file old blob `6f4497e7a71e237b67e472fb2cd553a4466e0b4f`; new blob `aee933cb5ca1bf2df024b01fd9f96cd61fd73ba9` (write response; re-fetch required below).
- This is test-harness hardening only; no production exception semantics changed. Exact-head CI is pending and no test-pass claim is made.
- Next: verify branch head and fetched blob; inspect exact-head Push/PR CI. Then add/verify restart-persistent emergency latch semantics only if the current main-based implementation and storage ownership contract support a safe, independently tested change. Keep PR Draft/open; paper only; no credentials, live orders, deployment, risk-policy change or merge.


## Follow-up formatting and exact-head checkpoint — 2026-12-29 13:50 IST

- The first controlled-interruption test commit `6ae8c4a41dd5b4925b929f08a29454284e3b0f33` left excess blank lines after the shared exception class. Corrected in `cec57c91da77d43f14722d0a9e07be67e148143d`; no test logic changed.
- The test branch now uses a single `SimulatedStoreInterruption(BaseException)` for all store, nonce, resume, fill, close, cancel, stop and kill failure-injection regressions. This avoids raw KeyboardInterrupt aborting pytest while still exercising BaseException handlers.
- Latest test blob returned by GitHub: `2162811e298b68eadd9f667077b6ed6d5169ed7e`; fetch again at the latest branch head before treating it as final.
- Exact-head Push run `52480707680` and PR run `52480714888` were in progress for the preceding test commit; the formatting correction has triggered a newer head and requires fresh run lookup.
- Current branch comparison against main at last check: 26 commits ahead, 0 behind; merge base `c3be25191128c9ba0010236bf3401f06fdd0c7f2`. No branch reconciliation needed for this focused test correction.
- Next: verify the latest branch head and both CI events; inspect any failure logs. Then continue a separate, independent review of emergency-latch restart behavior and the lifecycle-outbox recovery boundary. Paper-only; no live orders, credentials, deployment, risk-policy change or merge.


## Kill interruption test failure diagnosis and correction — 2026-12-29 13:50 IST

- Exact-head runs `52480707680` (Push) and `52480714888` (Pull Request) failed on the earlier test head. Ruff passed on Python 3.11/3.13; CrewAI passed. Coverage-gated pytest reached 90.20% (320 passed, 1 skipped) but one kill regression failed.
- Job log showed the kill test still declared a local `SimulatedKillInterruption(BaseException)`; the assertion correctly expected that local class, but `on_quote` invoked the same monkeypatched save again during fill, raising it outside the expected context. The in-memory kill gate was closed, but the test was asserting a non-fill using a save stub that always interrupts.
- Correction commit `0933dbf4454b23491d6d195a9658cae3f6c7e379` removes the local class and uses the shared controlled interruption exception consistently. A second refinement is still required: after the initial kill-save failure, restore the store save method before the quote assertion, so the test checks the killed gate itself rather than a second injected persistence interruption.
- Exact-head CI for the corrected commit has not yet been returned. No pass claim.
- Next exact task: update the kill regression to restore the original save method after asserting the kill interruption, then verify that a subsequent quote does not fill the working order; rerun exact-head CI. Paper-only; no live orders, credentials, deployment, risk-policy change or merge.


## Kill failure-injection isolation follow-up — 2026-12-29 13:50 IST

- Test commit `c3392259375f53bdfb550095b7e1cd0d0cecae86` captures the original `SqliteStore.save` method, injects the controlled BaseException only for the kill persistence call, then restores the original method before the subsequent quote assertion. This prevents the failure injector from firing a second time while testing the kill gate.
- This test now verifies the intended behavior: the in-memory kill gate remains closed and the working order does not fill after a later quote, without conflating the result with a second artificial storage failure.
- Exact-head CI for this correction is pending; no pass claim.
- Next: verify current branch head, test and ledger blobs, then inspect exact-head Push/PR workflows and repair any remaining failures.


## Exact-head kill-gate correction — 2026-12-29 14:46 IST
- Prior head `56265fdb4eaa7bcf6c8f0c51ee6c5078072d873f` failed both Push run `52480973450` and PR run `52480981281`.
- Failure evidence from both Python jobs: `test_kill_persistence_interruption_keeps_in_memory_gate_closed` observed a working entry fill (500 units) after `PaperBroker.kill()` persistence raised `SimulatedStoreInterruption`; the in-memory `_killed` flag remained true but `on_quote()` did not gate its entry-fill loop.
- Source correction commit: `17b9bad893b36ea74868228effbf165ad38806dd`; blob `069805adf11517b75a6bf551708b0e8d21864487`. `on_quote()` still evaluates protective stops first, then returns before processing working entry orders while `_killed` is true.
- This is a paper-broker in-process fail-closed gate. Durable restart protection still requires the separate EmergencyKillLatch/outbox integration; no restart guarantee is inferred from this change.
- Next: add a regression proving protective stops remain active while killed, then verify exact-head Push and PR workflows.


## Kill-latch protective-stop regression — 2026-12-29 14:46 IST
- Test commit: `39d37c657aa5c6841cf0fded742602703c9b04a9`; test blob `0ea07f6a86e9a5729b5651d9745fdb63f62c69b5`.
- Added `test_killed_broker_still_executes_protective_stop`: creates a paper position, activates the kill switch, supplies a quote through the protective stop, and asserts the position is closed while the kill latch remains active and SQLite is not left in a transaction.
- This specifically protects the ordering contract in `on_quote()`: evaluate risk-reducing stops first, then block all working entry fills when killed.
- Exact-head CI for this additional test is pending; no pass claim.


## Interrupted-resume test resource cleanup — 2026-12-29 15:45 IST

- Added explicit `SqliteStore.close()` after assertions in `test_resume_persistence_interruption_keeps_kill_switch_latched`. The test owns the store it creates; closing it prevents a leaked SQLite handle on successful and assertion-failure-free execution paths.
- Test commit: `3efab380595e971f5187d2b8575334bfee07fd45`; new test blob: `6965f3579a2a8fa83011c094a97cc72a5bed49e3`.
- PR #181 prior head `0060454c0ff9d47e678fe1265044e9cffb16c39a` had exact-head Push run `52489542572` and PR run `52489551819`; both completed successfully with Python 3.11, Python 3.13 and CrewAI jobs successful. This resource-cleanup commit is newer and requires fresh exact-head CI; no pass is claimed for it.
- Next: inspect current PR #114 Dhan branch and exact-head CI, then selectively add only a missing, testable read-only contract if not already covered. Preserve provider identity, entitlement and freshness as separate fields; never infer provider sequence continuity from local receive order.
- Paper only. No live orders, credentials, deployment, risk-policy change or merge. Preserve mandatory human YES/NO, independent Guardian veto, kill switch, ₹20,00,000 simulated capital and 0.5% planned per-trade risk including estimated costs.

## Guardian nonce owned-transaction interruption hardening — 2026-12-29 18:43 IST

- Reconciled the current branch before editing: the nonce ledger source had already been updated on this branch to catch `BaseException` in its owned schema-initialization and `consume()` transaction scopes. The prior stale blob was not overwritten.
- Added `test_owned_nonce_transaction_rolls_back_on_base_exception`: injects a custom `BaseException` after the nonce INSERT, then asserts the nonce is absent and the owned SQLite connection is no longer in a transaction.
- Test commit: `63b159b3a96ba438df44c2d000288d72d7d178c1`; test blob: `480a39eeccf5b92cf0788d45612c7d1c0e5d684d`.
- Source currently observed on branch: `src/akhand_arth/guardian_nonce_ledger.py` blob `b243c527bd1a0a65320f8ed9f80338f78b5338e3`, with both owned transaction handlers catching `BaseException`.
- Exact-head CI for the new test commit is pending/not yet queried. No test-pass claim.
- Next: run exact-head Push and PR CI; then selectively reconcile schema-validation tests from PR #170 and lifecycle audit-outbox dependencies from stacked PR #118 without transplanting divergent history.


## Concurrent cross-connection Guardian/PaperBroker replay — 2026-12-29 19:49 IST

- Added an integration regression using two independent PaperBroker instances and separate SQLite connections to the same database file.
- Both submit different proposals carrying the same Guardian nonce concurrently. The acceptance condition is exactly one accepted order, one replay rejection, one durable order after restart, and no leaked SQLite transaction on either connection.
- Test commit: `e3f3792bf9f6ac21869070215af4af02bcb8b229`; test blob: `642376d68792dee92670f835926abd3a502c867d`.
- This tests SQLite uniqueness/BEGIN IMMEDIATE serialization at the PaperBroker boundary; it does not establish multi-host or network-filesystem guarantees.
- Exact-head CI is pending; no test-pass claim. Next: inspect Push and pull_request jobs for the final PR #181 head and repair any failure.


## Deferred SQLite commit-failure regression — 2026-12-29 20:44 IST

- Added test_commit_time_constraint_failure_rolls_back_guardian_nonce_and_paper_state to PR #181.
- The test enables SQLite foreign-key enforcement, creates a DEFERRABLE INITIALLY DEFERRED constraint, then writes the Guardian nonce and paper snapshot inside the shared SqliteStore.transaction() before inserting an invalid reference.
- The constraint is evaluated at COMMIT, not at INSERT. The test requires the commit failure to trigger rollback, leave no nonce row, leave no paper snapshot, and close the transaction.
- Test-file update commits: 813ce63e06e84453d32a76fda74a26c0c1fc9734 (initial regression) and 87881cd31d47a585b6cf8506c1b1fa13322aa37f (deferred constraint corrected).
- Latest test blob: 57c66a5c0023e4bf26966d8bf99a82a9c329dd8f.
- This is a new exact-head change; CI has not yet been observed. No test pass is claimed.
- Prior PR #181 head 3d7e58b4af1bbd550d9d07f10b1b25a1c605cd6e had Push run 52366925928 and PR run 52366956014 successful. Those results do not certify the new test.
- Next: verify this exact head's Python 3.11/3.13 + Ruff/coverage and CrewAI workflows. Then inspect the actual PR #118 dependency closure before selective integration; do not transplant its stacked history wholesale.
- Paper only. No credentials, live orders, production deployment, risk-policy change or merge.

- Follow-up test precision commit: 0df5a46d95d96bb52a431024593043bc0e051f4c; latest test blob: 8ae7dc7289c7335406349567be252422064130a9. The regression now asserts sqlite3.IntegrityError specifically rather than a broad Exception.


## Nonce ledger caller-transaction ownership — 2026-12-29 21:44 IST

- Reconciled PR #170 schema-hardening against PR #181 fresh-main BaseException branch. The PR #181 copy was missing two transaction-ownership guards present in #170.
- Finding: GuardianNonceLedger.consume() could execute BEGIN IMMEDIATE on a shared connection already inside a PaperBroker transaction; its BaseException handler could then roll back caller-owned work. _initialize_or_validate() had the same ownership hazard when constructing a second ledger on an active shared connection.
- Source correction: reject an active connection before either standalone transaction begins. consume() directs callers to consume_in_transaction(); initialization requires an idle connection. Existing owned-transaction rollback behavior remains.
- Source commit: 8e298d4df0db408a41478e35ea020b33dfd7da03; source blob: 3663f294b3d62882082b34ce3750b4d3406df766.
- Regression commit: ba9b866d447b1d46907a811ef46d4d63d6b71e4a; test blob: 285cfa0a04c15616a4e3862834a2cdc6155c7b73.
- Tests prove standalone consume and shared-ledger initialization reject nested use while preserving a caller's uncommitted row and leaving the caller transaction active for its own COMMIT.
- Exact-head CI has not yet been triggered/observed for this update. No test-pass claim.
- Next: inspect latest PR #181 head and exact-head Push/PR CI; fix any failures. Then selectively reconcile PR #118 transactional lifecycle outbox against this guarded shared-connection API. Keep JSONL delivery explicitly at-least-once.
- Paper-only. Preserve human YES/NO, independent Risk Guardian veto, kill switch, ₹20,00,000 paper capital and 0.5% planned per-trade risk inclusive of estimated costs. No live orders, credentials, deployment, risk-policy change or merge.


## Nonce replay rejection preserves caller transaction — 2026-12-29 21:44 IST

- Added a focused shared-connection regression: pre-consume a nonce, begin a caller-owned SQLite transaction with independent work, then attempt the same nonce through consume_in_transaction().
- Expected: GuardianNonceReplayError is raised, caller transaction remains active, caller's row remains visible, and caller can commit its own transaction; the original nonce remains consumed.
- Test commit: 4204f2b20c2d5d4df60c37dce62b16ace1c0f019; test blob: c51c679978c8874ec503573fe20687409d026863.
- Exact-head CI is pending for this additional test. No pass claim.
- Next: inspect latest Push and pull_request CI for the updated PR #181 head; then selectively port only the EmergencyKillLatch recovery contract from PR #118 after verifying the startup and kill/resume call paths. PR #118 remains divergent from main (122 ahead, 17 behind), so do not transplant its branch history.


## PaperBroker + Guardian + SQLite Audit Outbox atomic enqueue — 2026-12-30 07:46 IST
- Added the strict current `SqliteAuditOutbox` primitive to this main-based PaperBroker branch; it uses the same caller-owned SQLite connection and exposes a read-only `.connection` identity property.
- Source module was added in commit `df126f0d4ddbb8efe683a4c3ffe406eff61ede6e` and confirmed at blob `1ee25eb42a46cf825fb38150258c1b9c3ea89ef8`.
- PaperBroker source commit `41daf88ea9f22d1fcf859a5b209edb37b4169e90` added an optional outbox, rejects a different connection, and enqueues the paper-order-submitted intent inside the existing transaction after nonce consumption and state persistence. Follow-up API alignment commit `f6281f3f49b6aff383faddde37c834ce76d637d7` uses the current `enqueue_in_transaction(event_id, payload, ...)` signature.
- Test commits: `fd4be3580a7c3faf1fab78173d8a8f923995228e` and `7c70a097946c1f756215958aed3ad9c93a8ac5ef`. Added coverage for durable submitted event, rollback of nonce/order/outbox when enqueue raises, retry with same nonce after rollback, and rejection of an outbox on a different SQLite connection.
- Exact-head CI has not yet been checked for these commits. No test-pass claim. Next: inspect source/test diff and exact-head CI; fix any failure before treating atomic integration as accepted.
- JSONL delivery remains at-least-once; downstream delivery deduplicates by stable event_id. This transaction only makes nonce, paper-state and SQLite audit intent atomic.
- Paper-only; no credentials, live orders, deployment, risk-policy changes or merge.


## Audit Outbox CI coverage repair — 2026-12-30 08:43 IST
- Inspected exact-head Push run 52661671565 and PR run 52661677944 for PaperBroker/Guardian/Audit Outbox head 458d9636222f7507a2cced5d11fa9a5efe1932d9.
- Both runs failed only at the required 90% total coverage gate: 331 passed, 1 skipped; total coverage 89.31%. Ruff passed and CrewAI passed in both workflows. The coverage report showed audit_outbox.py at 61% (44 missed statements).
- Added tests/test_audit_outbox.py to cover caller-owned transaction enforcement, invalid enqueue inputs and timestamps, non-finite/non-serializable payload rejection, borrowed connection ownership, incompatible schema rejection, idempotent event IDs with payload binding, invalid pending limits, corrupt persisted JSON (malformed, non-object, NaN, exponent overflow, duplicate keys), delivery-attempt recording and acknowledgement lifecycle.
- Test commit: 11c505347e66573e5d35e64aeaf494f924afd10d; verified file blob: 62f84557ac87a1ace31bd7000d851821f0ea6887.
- Exact-head CI for this new test commit is pending/not yet returned. No test-pass claim.
- Next: inspect latest PR #181 branch head and Push/PR runs; if coverage remains below 90%, add focused tests for remaining uncovered outbox branches without weakening the threshold. Then proceed to lifecycle fill/cancel/close audit intents.
- Paper-only; no broker credentials, live orders, deployment, risk-policy change or merge.


## Coverage test expansion and lifecycle branch reconciliation — 2026-12-30 08:43 IST
- Added tests/test_audit_outbox.py in commit 11c505347e66573e5d35e64aeaf494f924afd10d; verified blob 62f84557ac87a1ace31bd7000d851821f0ea6887.
- Added coverage for constructor/schema rejection, borrowed connection semantics, caller transaction requirement, enqueue validation, duplicate event/payload binding, pending limits, malformed/non-object/non-finite/overflow/duplicate-key persisted JSON, delivery attempts and acknowledgement.
- Updated this ledger in commit 51e1a2ad6a24e16e43dd77b8f41c9395b5442200; verified ledger blob 2b0bc9410e6698602809aa23452c298202dfa623.
- Re-fetched both files from exact commit 51e1a2ad6a24e16e43dd77b8f41c9395b5442200; both blob SHAs matched.
- New exact-head Push run 52669286450 and PR run 52669295010 are in progress. No pass claim.
- Independent lifecycle review: PR #118 head 7793620819227f27a50b36d7efcae431d9aa72e2 contains fill/partial-fill/cancel/close and kill/resume/reconciliation audit intents, but comparison with main c3be25191128c9ba0010236bf3401f06fdd0c7f2 is diverged (47 ahead, 17 behind; merge base ba649b9df7b6ab7612a4c4b7c6557fc9f5ce05da). Its Push run 51938459634 passed; no PR-event run was returned for that SHA. Do not transplant the branch wholesale; selectively port lifecycle methods/tests onto the main-based #181 branch after inspecting dependencies.
- PR #114 Dhan adapter remains diverged from current main (13 ahead, 50 behind; merge base 834c564aa7eb2eef394357f808e52e5f7d4abe38). Existing exact-head Push and PR runs on 96e9a8d08dea8beccdbafaa3b22f952f8f7e9fd3 passed, but this does not remove the need for fresh-main reconciliation.
- Next: finalize exact-head CI for the #181 branch; then port one lifecycle event (fill/partial-fill) with rollback and restart tests, preserving shared-connection transaction semantics. Paper-only; no credentials, live orders, deployment, risk-policy change or merge.


## Paper fill audit-intent integration — 2026-12-30 10:47 IST

- Added `PaperBroker._save_lifecycle_event()` so a fill snapshot and its durable audit intent use one shared SQLite transaction when the outbox is configured; without an outbox, the existing save path is preserved.
- Fill event IDs are deterministic per order and cumulative filled quantity: `paper-order-fill:{order_key}:{cumulative_filled:.17g}`. Payload includes proposal hash, incremental units, cumulative units, average price and order state.
- Source commit: `b26a7462309667b243891175ab8cdf99a75000f9`; source blob `f8679ad082463570a671fe171649c502546f42a2`.
- Test commit: `9f4edda42578d8180150873bb67777407312174c`; test blob `eb9b032e4559d1692ed04221c5a66d4632e4b8c6`.
- Added successful fill/outbox persistence coverage and failure-injection coverage proving outbox enqueue failure rolls back persisted and in-memory fill state; retry can then succeed.
- Exact-head CI has not yet been observed for this source/test head. No test-pass claim. Ruff formatting and Python 3.11/3.13 coverage-gated CI must be checked.
- Scope remains fill events only. Cancel, close and partial-fill distinct event semantics remain to be implemented. JSONL delivery remains at-least-once with consumer event-ID deduplication; no cross-store exactly-once claim.
- Paper-only. No live orders, credentials, deployment, risk-policy changes or merge.


## Paper cancel audit-intent integration — 2026-12-30 10:47 IST

- Extended the shared `_save_lifecycle_event()` path to `PaperBroker.cancel()` so cancelled order state and `paper_order_cancelled` intent commit or roll back together when the outbox is configured.
- Deterministic event ID: `paper-order-cancelled:{order_key}:{filled_units:.17g}`; payload includes proposal hash, filled units and terminal order state.
- Source commit `2256e6c49431352b5eff876de475827823379143`; source blob `5afbff359f23a051697c534dd2e4711c827cd55a`.
- Regression commit `09d5e741e18b00bedcc7cf19dc4751ac759eb8ae`; test blob `cbe8fa4dce21783a0ff330d9236970a0d4f6d7c3`.
- Tests cover successful cancellation intent and injected outbox failure restoring both persisted and in-memory order state; retry succeeds.
- Exact-head CI is not yet available for the current head. No test-pass claim.
- Remaining: close/stop lifecycle intent, multi-fill event replay semantics, and restart recovery. JSONL delivery remains at-least-once with event-ID deduplication; no distributed exactly-once claim.
- Paper-only; no live orders, credentials, deployment, risk-policy changes or merge.


## CI lint repair — 2026-12-30 11:43 IST
- Inspected failed exact-head Push run 52685738236 and Pull Request run 52685741504 for the lifecycle integration checkpoint.
- Both failed before pytest because Ruff E501 found three overlong assertions/comprehensions in tests/test_paper.py at lines 945, 967 and 1007. Python 3.11 and 3.13 test steps were skipped; CrewAI passed.
- Reformatted those three expressions without changing test behavior.
- Fix commit: 3502641219e58194ffd91c6aa6d0f744cf6f3cdd; test blob: 3fe49b8fe15b08adde1371571102191e57235030. Re-fetched from the feature branch and verified the blob SHA.
- New exact-head CI must be checked for this commit. No tests claimed passed yet.
- Next: inspect exact-head CI; then implement close/stop lifecycle persistence as one atomic PaperBroker snapshot + Audit Outbox intent, including rollback/retry and restart assertions. Keep paper-only, Draft/open, no merge.

## Atomic close lifecycle checkpoint — 2026-12-30 11:43 IST
- PaperBroker._close() now persists the closed position snapshot and paper_order_closed audit intent through the shared _save_lifecycle_event() transaction.
- A partially filled working entry is marked cancelled in the same persisted snapshot, avoiding a separate cancellation write before close.
- Close event records proposal hash, reason, closed units, average entry price, slippage-adjusted exit price, net P&L and resulting order state. Deterministic event ID includes order key, closed units and exit price.
- Source commit 2ac639461ca864a624ab95c0ffdc5403d7b1b902; verified source blob 2d0081a8efdaf20c9705c68f6099924f4e45caba.
- Regression commit f7dfd2846bcfeb0a443d16960401adcefe4d41c2; verified test blob c2ed179a8459a65de2b987fe7c07656c89a83508. Tests cover successful close intent and injected enqueue failure restoring in-memory/persisted position and P&L, then successful retry.
- Prior Ruff E501 failure was corrected in commit 3502641219e58194ffd91c6aa6d0f744cf6f3cdd; verified test blob 3fe49b8fe15b08adde1371571102191e57235030.
- New close implementation requires exact-head Ruff and pytest/coverage CI. No test-pass claim until both workflows pass on the final head.
- JSONL delivery remains at-least-once with consumer event-ID deduplication; no distributed exactly-once guarantee. Paper-only; no credentials, live orders, deployment, risk-policy changes or merge.
## Close audit restart regression — 2026-12-30 11:43 IST
- Added `test_closed_audit_intent_survives_sqlite_reopen`: closes a paper position with the outbox configured, closes the SQLite connection, reopens the database, and verifies the pending close event and empty persisted positions.
- Test commit: 595c8c332b87ea7650c3e7d1c66921bf7ab1f182; verified test blob: 8000a6147fd0b61b799b976d5acb9a58fbc13380.
- This is a synthetic/local SQLite restart test; it does not establish multi-host durability or JSONL exactly-once delivery.
- Final head requires exact-head Push and Pull Request CI; no pass claim.

## Atomic trailing-stop audit intent — 2026-12-30 12:50 IST

- Extended `PaperBroker.trail_stop()` to persist the updated stop snapshot and a `paper_order_stop_moved` Audit Outbox intent through the shared SQLite transaction when the outbox is configured.
- Deterministic event ID: `paper-order-stop-moved:{order_key}:{new_stop:.17g}`; payload records proposal ID/hash and previous/new stop.
- Source commit: `ad274d752327e745eb5b7ca76288eb1ab44b233b`; source blob: `c1f5ca90a4c1d909db7f25ae7738b1ff93e3531e`.
- Regression commit: `259396653f08e8636dd2f7b1c1ed28ab36b326cc`; test blob: `e946fa05d3c0de4c5bf02e2502a3e0e9e2098379`.
- Test injects outbox enqueue failure and verifies the in-memory and persisted stop remain unchanged, no stop event is pending, and the transaction is closed; retry succeeds and emits exactly one matching event.
- Exact-head CI for the new source/test head is pending; no pass claim. Next: verify Push and Pull Request CI, repair any lint/coverage failures, then continue restart replay and EmergencyKillLatch durability review.
- Prior head `e17a422f52223a416a6800f252fbdecbeb42ee98` had Push run `52693168525` and PR run `52693173994` both completed successfully with Python 3.11, Python 3.13 and CrewAI jobs passing. Those runs do not certify this new trailing-stop change.
- Paper-only. No credentials, live orders, production deployment, risk-policy change or merge. Preserve mandatory human YES/NO, independent Risk Guardian veto, kill switch, ₹20,00,000 paper capital and 0.5% planned per-trade risk including estimated costs. Planned risk is not a guaranteed maximum realized loss.


## Trailing-stop audit restart regression — 2026-12-30 12:50 IST

- Added `test_trailing_stop_audit_intent_survives_sqlite_reopen`: after an accepted paper stop move, closes and reopens the SQLite database, then verifies both the pending `paper_order_stop_moved` intent and persisted position stop.
- Test commit: `41f35043b2c8c9c72535fc5184d33455f11cc279`; test blob: `1683e370b37357219ce3afa046e501e7de9f9c37`.
- This is local SQLite restart/reopen evidence only; it does not prove JSONL exactly-once delivery or multi-host storage guarantees.
- Exact-head CI for this new test commit and subsequent ledger commit must be checked; no pass claim.


## Atomic durable PaperBroker kill switch — 2026-12-30 13:47 IST

- Reworked `PaperBroker.kill()` so the kill latch, cancellation of every working order, and `paper_kill_switch_activated` Audit Outbox intent are persisted through `_save_lifecycle_event()` in one shared SQLite transaction when the outbox is configured.
- On any `BaseException` during persistence, the previous in-memory kill state and each order state are restored and the original exception is re-raised. AuditLog cancellation/kill records are emitted only after durable persistence succeeds.
- Stable event ID uses the kill event timestamp; payload records actor, reason, cancelled order IDs, and preserved open position IDs.
- Source commit: `3d344324721a1a56db076fb65cba0926d5816daa`; source blob: `1a1bce62d726c04072b88eeb28bdbb7521327fa2`.
- Regression commit: `9683f8f47eca10d0c75b72a761e91adcdc0a761c`; test blob: `abd9b24b41bf1564bab4029d9844dd78df379052`.
- Test injects outbox enqueue failure and verifies rollback of in-memory and persisted kill/order state, then retries, closes/reopens SQLite, and verifies the kill latch, cancelled order and pending audit intent survive.
- Latest head requires exact-head Push and Pull Request CI; no test-pass claim until both complete. This is a local SQLite reopen test, not a multi-host guarantee.
- Paper-only; preserve mandatory human YES/NO approval, independent Risk Guardian veto, kill switch, ₹20,00,000 simulated capital and 0.5% planned per-trade risk including estimated costs. No live orders, credentials, production deployment, risk-policy change or merge.


- Follow-up test hardening: kill outbox failure now raises the dedicated `SimulatedStoreInterruption(BaseException)`, proving rollback covers BaseException rather than only ordinary RuntimeError. Test commit `04dcae1e352e1de609079eb60cfae8ec9ebab3cb`; test blob `97802d4f5b3942b9f3f312f439d3e2bf88d3104c`. Exact-head CI required.


- Safety correction after reviewing the failure semantics: when the kill transaction/outbox enqueue fails, `PaperBroker.kill()` now deliberately leaves the in-process `_killed=True` latch set while restoring working-order memory to match the rolled-back SQLite snapshot. This prevents a quote from filling a restored working order in the current process. It does **not** persist a durable latch if the SQLite transaction itself failed; independent `EmergencyKillLatch` provisioning/restart integration remains required.
- Source correction commit `064d0c38e14824d161bbdd6e2829c3438f259e72`, blob `3f5659a77d583dd1417590a1ef234cf9a99e3d72`.
- Regression correction commit `7d3e29b088f2cf519bdea927bd9eb78b3a1effbe`, blob `df80ef7090d30b88101a50ba21a28d6fc928845e`. Test asserts failed kill remains latched in-process, order snapshot rolls back, and a subsequent quote cannot fill the working order; a retry can then durably cancel it and persist the audit intent.
- Latest exact-head CI is required; earlier queued workflows do not certify these corrections.


## Kill-switch CI repair — 2026-12-30 14:43 IST

- Rechecked PR #181 exact-head workflows for branch head `781832cc3116d76b1dc38f5dc96b2e724d7a1b35`: Push run `52710499533` and Pull Request run `52710505124` both failed in Python 3.11/3.13 pytest; Ruff and CrewAI passed.
- Logs identify two test defects (not production failures): `test_kill_persistence_interruption_keeps_in_memory_gate_closed` monkeypatched `SqliteStore.save`, but the integrated kill path now uses `_save_lifecycle_event` / `save_in_transaction`, so the intended interruption was never injected; `test_kill_switch_and_working_order_cancellation_are_atomic_with_audit` incorrectly expected an empty outbox even though the earlier `paper_order_submitted` intent correctly remains pending after the failed kill transaction.
- Corrected both assertions/test seams in commit `c6856becc6d09627a819a719d45ebd4e440024bd`; verified `tests/test_paper.py` blob `82a2030a3004a9b27fa7e38f0c8906aa661ca1a6` by fetching it from this branch.
- Exact-head Push/PR CI for `c6856becc6d09627a819a719d45ebd4e440024bd` has not yet appeared at checkpoint. No test-pass claim.
- Next: inspect both exact-head workflows; if they pass, continue selective EmergencyKillLatch recovery review from PR #118. If they fail, inspect logs and repair. Paper-only; no credentials, live orders, deployment, risk-policy changes or merge.


## Concurrent Guardian nonce acceptance regression — 2027-01-01 04:42 IST

- Added a two-broker/two-SQLite-connection race test against one shared database and one signed Guardian nonce bound to two different proposals.
- The test synchronizes submissions with a barrier and requires exactly one accepted submission, one replay rejection, one persisted order, and no connection left in a transaction.
- Test commit: `ea16cf5fc96687dc952c52b2fa1eb6581fbfc5aa`; returned test blob: `4650fe58dcb1439e95e3456ac8a640a8a713582f`.
- Exact-head CI is pending; this test is not yet claimed passed. The existing single-connection atomicity and ledger-level concurrent-consumption tests remain in place.
- Next: inspect exact-head CI; if the concurrency test exposes a race, repair transaction ownership/locking rather than weakening the assertion. Then continue fresh-main Dhan WebSocket adapter separation and outbox recovery.


- Follow-up test readability correction: derive the winning persisted proposal ID first, then assert the shared nonce is bound to that proposal's digest. No acceptance condition weakened. Commit: `b7f50180489c5595a1414ae8ff252f99f01c7f2d`; returned test blob: `412e1fbf1aa4fc210357cf73f3dc4544021863c6`. Exact-head CI pending.

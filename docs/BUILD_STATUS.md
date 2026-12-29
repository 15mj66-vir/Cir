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


## Market-data signal eligibility gate — 2026-12-28

- Added EventMetadata.assert_signal_eligible(now, max_age): reject synthetic provenance, unverified entitlement, future timestamps, stale event timestamps, naive clocks and non-positive freshness windows.
- Added regression cases for eligible vendor data and each fail-closed rejection.
- This is a deterministic input gate only. It does not prove provider identity, upstream sequence continuity, licensing terms or live connectivity; adapters must still establish those separately.
- Branch: chatgpt/market-data-signal-eligibility, based on main c3be25191128c9ba0010236bf3401f06fdd0c7f2.
- Exact-head CI pending; no local or CI test-pass claim.
- Paper/research only; no broker calls, live orders, credentials, deployment, risk-policy change or merge.


## Market-data signal eligibility CI repair — 2026-12-29 09:44 IST

- Exact-head Push run 52223305683 and Pull Request run 52223316439 on prior head a42b5b0117a12e0808c2dcff86bb5d0d05b3aa34 failed Ruff in both Python 3.11 and 3.13; CrewAI passed and pytest was skipped.
- Logs identified two E501 lines in tests/test_market_data.py (stale/future eligibility parameter cases, lines 114–115).
- Wrapped both parameter tuples without changing test semantics.
- Correction commit: 7956969e9345954b19ad3da4622f10272a87cbf3; test blob: 4fbc8808b4ec47a026030d75c3802b124a4a0d2c.
- Exact-head CI for the corrected commit is pending; no test-pass claim. Next: verify Push and PR workflows, inspect any remaining failures, then add provider identity/sequence semantics tests only where supported by adapter contract.
- Paper/research only; no broker order actions, credentials, deployment, risk-policy changes or merge. Preserve mandatory human YES/NO, independent Risk Guardian veto, kill switch, ₹20,00,000 paper capital and 0.5% planned per-trade risk including estimated costs.


## Market-data eligibility parametrization correction — 2026-12-29 10:43 IST

- Exact-head Push run 52447212485 and Pull Request run 52447218185 on commit 69db0c95ffc8ce15ca21fffea510a58024cd1dc4 failed during pytest collection on Python 3.11 and 3.13; Ruff passed and CrewAI passed.
- Logs identify malformed nested tuple structure in tests/test_market_data.py::test_signal_eligibility_rejects_untrusted_or_stale_events: the parametrized row had five values for four parameter names.
- Corrected the stale and future cases to two independent four-value tuples without weakening assertions or changing production code.
- Fix commit: 75972f6ad4638b1d39ea293b6a4749ee24c792b0; test blob verified after write: ec7a76bf6ba3a545b56f4f379be2f6cbf71cb26f.
- Exact-head CI for the correction has not yet been observed; no test-pass claim. Next: inspect fresh Push and PR workflows, repair any remaining failures, then proceed to provider identity and sequence limitations.
- Paper/research only. Preserve human YES/NO, independent Risk Guardian veto, kill switch, ₹20,00,000 paper capital and 0.5% planned per-trade risk inclusive of estimated costs. No live orders, credentials, deployment, policy change or merge.


## Market-data eligibility exact-head CI and receive-time regression — 2026-12-29 11:51 IST

- Exact-head Push run 52454761030 and Pull Request run 52454767501 on head 7de1e048eb3bcef21162611fa6712b5c35f32f8a both completed successfully.
- Both workflows passed Python 3.11 and Python 3.13 Ruff + coverage-gated pytest jobs and the CrewAI adapter job (6/6 jobs total across the two workflows).
- Added a separate regression proving that a future received_at is rejected even when event_time is in the past; this closes a distinct clock/provenance edge case in assert_signal_eligible.
- Test commit: 05f77974bf2a1c384a7744c406068814713c22cc; verified test blob: b754cad3251bcb92a496aae00dd7b53f2a1acd5e.
- The new regression is not yet validated by CI. Exact new-head Push and PR workflows must be checked; do not infer pass from the preceding head.
- Provider identity, licence contract and provider-issued sequence continuity remain unproven. Local receive ordering is not upstream continuity proof.
- Paper/research only. No broker calls, credentials, live orders, deployment, risk-policy change or merge. Preserve human YES/NO, independent Risk Guardian veto, kill switch, ₹20,00,000 paper capital and 0.5% planned per-trade risk including estimated costs.


## Market-data eligibility regression CI confirmation — 2026-12-29 11:56 IST

- The exact head containing the future-receive-time regression and ledger checkpoint, `9e800912511be6d9f988d411a769ccb7ee268e9c`, passed both workflows: Push run 52463683583 and Pull Request run 52463691399.
- Both runs completed successfully. Python 3.11, Python 3.13 and CrewAI jobs are all green (6/6 jobs across the two workflows).
- Verified current ledger blob before this note: de5aad6fb0be2eaadd797cff5520c0a7277e8c57. The test blob remains b754cad3251bcb92a496aae00dd7b53f2a1acd5e.
- This confirms the market-data eligibility tests on that exact head only; it does not establish Dhan live entitlement, provider identity or upstream sequence continuity.

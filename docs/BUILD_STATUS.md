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


## Scheduled engineering checkpoint — 2026-12-27 03:45 IST

- Rechecked PR #113 recorded head `a6616de998a49c3d6faa2320effe64da492aa1d6`: Push runs `52006471187`, `52006671275`, `52006740933` and PR run `52006675748` are successful. Earlier Ruff failure was on superseded head `eb87cf5...`. PR remains Draft/open; dependency reconciliation is still required.
- Rechecked PR #156 recorded head `f71b915d4886c40236f5cfdc9418bc41188966e4`: Push run `52010692121` completed successfully. Retrieved job details show Python 3.11, Python 3.13 and CrewAI all successful. No PR-event success is claimed.
- PR #118 metadata still reports head `d239f5e4a0c656561d22745955f4c68fab94870f` based on `chatgpt/paperbroker-audit-failure-state-recovery`, not main. Push run `51999371073` passed. Do not transplant its stacked branch wholesale; JSONL delivery remains at-least-once, not a distributed transaction.
- Current open historical-certification work includes PRs #157–#168. PR #167 composes authorized download, immutable artifact storage, canonical OHLCV parsing and signed-calendar gates; PR #168 adds a hash-chained certification evidence ledger. Their claims remain research/audit-layer claims, not proof of market-data authenticity, licensing, completeness, alpha or production readiness.
- GitHub comments added to PRs #113, #118 and #156 with current CI and integration-boundary evidence (comment IDs 8104606965, 8104607528, 8104606470 respectively).
- Current run could not safely make a new source-code change to the newer PR #168 workstream: the connected GitHub surface did not expose PR head branch/SHA or changed-file listing, and guessing a branch/path would risk editing the wrong dependency chain. No source-code change is claimed in this checkpoint.
- Next exact task: obtain PR #168 head branch/SHA and changed-file list through repository PR metadata; inspect the certification ledger implementation and exact-head CI; add targeted tamper/replay/transaction rollback tests only on its existing branch, or port a cohesive fix to a fresh main-based branch after merge-base review.
- Safety: research/paper-only; no broker credentials or orders; no deployment or PR merge. Preserve ₹20,00,000 simulated capital, 0.5% planned per-trade risk ceiling inclusive of estimated costs, human YES/NO approval, independent Risk Guardian veto and kill switch.


## Scheduled engineering checkpoint — 2026-12-27 04:45 IST

- Rechecked PR #113 head `a6616de998a49c3d6faa2320effe64da492aa1d6`: Push runs `52006740933`, `52006671275`, `52006471187` and PR run `52006675748` completed successfully. The current PR metadata body still contains some older superseded-head wording; use the actual current head and runs above.
- Rechecked PR #156 head `f71b915d4886c40236f5cfdc9418bc41188966e4`: Push run `52021770473` completed successfully. No PR-event run returned for this head.
- PR #169 head `82c72b8bc869cbf0e0e949608f3a2c4dc6ef8288`: Push run `52016847151` and PR run `52016855665` both completed successfully.
- PR #168 current head advanced to `3c43b92ab476934d2917e8fd1cc7ca5ea177829e`. Commits `e4db70ca771cf2ad7b41b0cd544ab0d098210444` and `3c43b92ab476934d2917e8fd1cc7ca5ea177829e` close all SQLite registry connections deterministically and add a tracked-connection regression test. Verified source blob `f2473b756d1d0a214c6c333e94d8194c7fb29f30` and test blob `9e5a857f24ec2f95f3c6692d66f94481043f9397` by fetching after writes. No exact-head CI run has appeared yet.
- PR #168 is stacked on PR #167 and compares 270 commits ahead / 50 behind main. Keep focused changes on its existing branch; do not transplant the whole stack.
- PR #114 Dhan read-only branch remains main-based at recorded base SHA `834c564aa7eb2eef394357f808e52e5f7d4abe38`; head `96e9a8d08dea8beccdbafaa3b22f952f8f7e9fd3`. Exact-head Push runs `51947349554`, `51946010026`, `51805360157`, `51784494247` and PR run `51784498954` completed successfully. Public Dhan Support currently says WebSocket is second-by-second event snapshots, not tick-by-tick; account entitlement remains unverified and provider-issued sequence continuity is not established. PR #114 received a dated public-contract recheck comment.
- Issue #107 remains open. PR #108 nonce store primitive is not end-to-end until nonce consumption is wired into executor order-state transaction; PR #118 has a separate stacked lifecycle/outbox implementation and still needs ancestry-aware integration review.
- Next exact task: check PR #168 exact-head CI for `3c43b92...`; inspect/fix any failure. Then inspect PR #108 and #118 dependency ancestry and selectively port nonce+PaperBroker transaction integration onto a fresh main-based branch. Preserve all paper/human approval/risk controls.
- Safety: no credentials, live broker orders, production deployment, risk-policy change or merge. ₹20,00,000 paper capital, 0.5% planned per-trade risk inclusive of estimated costs, human YES/NO, independent Guardian veto and kill switch remain mandatory.

## CI follow-up — 2026-12-27 04:47 IST

- PR #168 exact head `3c43b92ab476934d2917e8fd1cc7ca5ea177829e`: Push run `52023615065` completed successfully. Retrieved job results confirm Python 3.11, Python 3.13 and CrewAI all successful.
- PR #169 current head `4a0873a6e7e9ce268e1fb7b49390e2157c837508`: Push run `52023647049` and PR run `52023651639` are still in progress; all three jobs were running in each at the latest check. No pass claim.
- PR #108 exact head `48fe60e11f16334851090bee35804cd11392f5cc`: Push `51933415969` and PR `51933420256` successful, but the primitive remains stacked and not executor-integrated.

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


## Dhan REST local sequence contract — 2026-12-31 22:49 IST

- Created fresh-main branch `chatgpt/dhan-local-sequence-contract-2026-12-31` from main `c3be25191128c9ba0010236bf3401f06fdd0c7f2`; no duplicate open PR/branch existed for this focused contract change.
- Clarified that `DhanRestQuoteFeed.sequence_id` is a local receive ordinal for accepted REST snapshots, not a Dhan/exchange sequence number and not proof of upstream continuity.
- Added regression coverage that a snapshot filtered by the caller's `since` boundary does not consume a local ordinal; the next accepted snapshot starts at sequence 1.
- Source commit `3b12104981e14971e330f9a77d1d472c5d21d5b8`; source blob `a86bb1d200c518e70e962c2218280155a9e5616d`.
- Test commit `17aab95c90b20c5d6b9d6ad6b9259065f59201e2`; test blob `4c943fc2f291c5cca0be57985bbc060ce28b74c4`.
- No credentials or network requests were used; this is REST snapshot semantics only, not a WebSocket integration or entitlement proof. Exact-head CI is required before any pass claim.
- Next: open/update a Draft PR, verify exact-head CI, then port only cohesive WebSocket identity/freshness/sequence continuity work with synthetic tests.


## Dhan depth numeric hardening — 2026-12-31 22:49 IST

- Extended the same fresh-main Dhan contract PR #185; no duplicate branch/PR.
- `DhanRestQuoteFeed._levels` now rejects boolean and non-finite price/quantity values before constructing `DepthLevel`. This prevents Python's bool-as-int coercion and infinities/NaN from entering market-depth calculations.
- Added parameterized regression cases for boolean price, boolean quantity, positive infinity, and NaN in either field.
- Source commit: `9ae5cfbcc4396f9d901ceccc98b60d5f6c7bca2b`; source blob: `ad360d7bdce3f06b6d558b3cea5df2ce812cbe7d`.
- Test commit: `f3f22a8d44459f2a283d43678de61d99db2fb33e`; test blob: `3190e18be4d5a5b9fba0ec18b2a0f0135809d016`.
- Exact-head CI must be rechecked after these commits; no pass claim.


## Dhan REST CI repair — 2026-12-31 23:45 IST

- Exact-head Push run 53007412195 and Pull Request run 53007418805 failed on head 73392a4581d66f596ff10295396974eff89d4f7d because Ruff I001 reported an unsorted import block in src/akhand_arth/dhan_feed.py. Both Python jobs failed at lint; pytest was skipped. CrewAI passed.
- Corrected import ordering only; no runtime behavior changed.
- Source correction commit: d5f81eba23e1647a1910295fee65fd12840157f0; new source blob: e286bd9c474be46704ee3b1e10f561f6615ec02d.
- Re-fetch source and ledger at final branch head, then inspect exact-head Push and PR workflows. No CI pass is claimed for the corrected head until both complete successfully.
- Next independent task: inspect fresh-main PaperBroker emergency-latch branch and add concurrency regression only after reviewing its current source and exact-head CI. Keep paper-only; no live orders, credentials, deployment or merge.


## Dhan REST interval validation — 2027-01-01

- Inspected exact-head Push run 53007412195 and PR run 53007418805 for head 73392a4581d66f596ff10295396974eff89d4f7d. Both failed at Ruff I001 in `src/akhand_arth/dhan_feed.py`; pytest was skipped. CrewAI passed.
- Branch source had since been updated with the sorted import block (blob e286bd9c474be46704ee3b1e10f561f6615ec02d); re-fetched before further writes.
- Added fail-closed validation rejecting boolean, non-numeric, NaN and infinite `min_request_interval_seconds` values, and parameterized regression tests for NaN and ±Infinity.
- Test commit: 1078f41730826342fe473e64bf45b5c2a2558b29; test blob e7a83eb21c6099eaf480667ef836a122031af9ef.
- Source commit: 3898823ecf254a20a4b0cfcbe843c0978f4ede17; source blob 7a61eaac45166660a0c8be64d6054cecdfa685b1.
- Exact-head CI for the new head must be checked; no pass is claimed until both Push and Pull Request workflows complete.
- REST-only adapter; no provider sequence guarantee, live WebSocket integration, live entitlement check or broker execution.


## Dhan REST timeout validation — 2027-01-01 01:48 IST
- Hardened `DhanRestQuoteFeed` timeout validation to reject booleans, non-numeric values, NaN, positive/negative infinity, zero and values above 30 seconds.
- Added parameterized regression coverage for all seven invalid classes; no network or credential use.
- Source commit: `91ba0490a094e6f313483653d4e4367df328ba36`; source blob: `af13b0b3cdcd26a11c3656cd372f74013cbfa081`.
- Test commit: `ed8f127c9afd85ee0fbc3932e3c0a54fdd678939`; test blob: `85da25920345e0a54e0bffb0ea52a370868b7d74`.
- Exact-head CI must be checked after the final ledger commit; no test-pass claim is made for this change.
- Read-only REST adapter only. This does not implement WebSocket provider sequence continuity or establish live Dhan entitlement.


## Dhan REST receive-clock validation — 2027-01-02
- `DhanRestQuoteFeed.events()` now rejects boolean, non-numeric and non-finite local clock values and converts timestamp overflow/range failures into a sanitized `DhanFeedError`.
- Added parameterized regression cases for booleans, NaN, positive/negative infinity, a non-numeric string and an out-of-range finite timestamp.
- Source commit: 828bd2439c7485413fef168ffe0ea7c706e863ee; source blob: 1cadce42237da9459085b71cfb45160e0cc90dd2.
- Test commit: 2c10a6d05745ef71969459c2808d50fefe05f5fa; test blob: 091f1669f679ecf3f94f91eaf7296dcdf2e48099.
- Exact-head CI must be checked on the final branch head; no test-pass claim is made until Push and Pull Request workflows both complete.
- This remains a read-only REST snapshot adapter. The local receive ordinal is not an upstream sequence; WebSocket continuity and live entitlement are not implemented or inferred.
- No credentials were read, logged or changed; no broker operations or live orders.

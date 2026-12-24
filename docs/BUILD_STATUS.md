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


## Cost-aware sizing mainline port — 2026-12-24 22:48 IST

- Created draft PR #102 from current main (`834c564aa7eb2eef394357f808e52e5f7d4abe38`).
- Ported five paths from PR #76: `src/akhand_arth/costs.py`, `src/akhand_arth/position_sizing.py`, `tests/test_position_sizing.py`, `config/costs.example.json`, and `docs/COST_AWARE_POSITION_SIZING.md`.
- Canonical `src/akhand_arth/execution_state_snapshot.py` remains inherited from main; no duplicate was added.
- New PR #102 head before this ledger refresh: `d7782fc7a976113965a88ed9eb2b8e4abd744279`. This ledger update creates a new head and requires fresh exact-head CI.
- Prior PR #101 head `5de4605fd167137acae53ccb32a2a6e92db983b8` has successful Push run #2013 (51622603320) and Pull Request run #2014 (51622611415); all three jobs in each workflow passed, including Ruff and coverage-gated pytest on Python 3.11/3.13 and CrewAI adapter test.
- PR #76 remains Draft/open and unmerged; its standalone Push/PR workflow discrepancy is being superseded by this mainline-based port, not by duplicating the SQLite module.
- Port validation is pending. No paper validation, live execution, broker orders, deployment or compliance approval is claimed.

## Cost-aware sizing exact-head CI and SELL regression — 2026-12-24 23:47 IST

- On PR #102 head `60cbe51a902b6d7a59f91920be45e9e44c4eafb9`, Push run #2021 (ID `51633098167`) and Pull Request run #2022 (ID `51633103554`) both completed successfully.
- Each run had three successful jobs: Python 3.11, Python 3.13 and CrewAI.
- Both Python jobs completed dependency installation, `ruff check src tests`, and `pytest --cov=akhand_arth --cov-report=term-missing --cov-fail-under=90`. Job metadata confirms command success; it does not expose test counts or exact coverage percentage.
- CrewAI job completed `pytest tests/test_crewai_adapter.py -rs` successfully.
- Added `test_sell_request_uses_conservative_round_trip_costs` to `tests/test_position_sizing.py`, checking SELL-side stop geometry, conservative round-trip fee/spread/slippage calculation and the ₹10,000 planned-risk decision boundary.
- Follow-up commit: `809ff331f2aeb6b073f77fce5f1cfad9692960b2`. Its exact-head Push and PR workflows were not yet returned at this check; do not extend the prior green CI result to this commit.
- PR #102 remains Draft/open. No merge, paper validation, broker integration or live execution is claimed.


## Cost-aware sizing mirrored-side parity regression — 2026-12-25 00:47 IST

- Added `test_buy_and_sell_mirrored_prices_have_equal_conservative_costs` to `tests/test_position_sizing.py`.
- The test mirrors BUY entry/stop prices into a SELL entry/stop pair and asserts equal conservative per-unit costs, lot counts and planned-loss estimates, with both decisions at or below the ₹10,000 planned-risk ceiling.
- Source commit: `767a4af11266a4290eda263464865072432e3c53`.
- Exact-head CI for this new source commit is pending. Earlier successful runs #2027/#2028 validate parent head `c4f5f2156f8de064568110659662d3c6185da06c` only.
- PR #102 remains Draft/open and unmerged. No paper validation or broker execution is claimed.


## Cost-aware sizing mirrored-side parity exact-head CI — 2026-12-25 01:45 IST

- Current PR #102 head at verification: 8399a8eeefb7bdca3cf41b68dbd280175d0bcd41 (11 commits, 6 changed files, base main at 834c564aa7eb2eef394357f808e52e5f7d4abe38).
- Push run #2031 (ID 51651402206) and Pull Request run #2032 (ID 51651410200) both completed successfully on that exact head.
- Each workflow had three successful jobs: Python 3.11, Python 3.13 and CrewAI. Both Python jobs completed Ruff and the configured pytest command with the 90% coverage floor; CrewAI adapter pytest passed.
- The exact head includes the mirrored BUY/SELL parity regression committed as 767a4af11266a4290eda263464865072432e3c53 and subsequent ledger update. This closes the prior pending-CI status for that regression.
- PR #102 remains Draft/open, unmerged, and currently reports mergeable=true. No merge was performed.
- CI validates this cost-sizing branch only. SQLite full-host lifecycle integration, licensed broker charge calibration, paper execution and independent Risk Guardian end-to-end validation remain outstanding.

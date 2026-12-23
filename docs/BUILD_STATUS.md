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


## CI checkpoint reconciliation — 2026-12-23

This section records newly retrieved GitHub Actions evidence and does not imply that the PR branch has been merged into main.

- PR #96 remains open and draft. Its PR body identifies head branch `chatgpt/gm-isb-mainline-selective-port-2026-12-22`; the prior ledger entry in this main-branch file predates that work and must not be treated as the current repository-wide status.
- Commit `d9568ea814f242aec0612dc77819d7897bd03013` has a successful Push workflow #1925 (run ID 51196554637) and successful Pull Request workflow #1926 (run ID 51196569881).
- Both runs contain three successful jobs: Python 3.11, Python 3.13 and CrewAI adapter. Both Python jobs completed Ruff and the configured pytest command `pytest --cov=akhand_arth --cov-report=term-missing --cov-fail-under=90`. CrewAI adapter test completed successfully.
- Exact test counts and coverage percentages were not exposed in the retrieved job metadata for these runs; do not infer them from earlier commits.
- The PR #96 body still records earlier exact-head source evidence at `add07b3beeb05366da050aae026d51bb5a9406e4`: 307 passed, 1 skipped, 90.14% coverage on Python 3.11 and 3.13. This is a distinct checkpoint, not the count for `d9568ea...`.
- PR #91 remains open/draft and documents a proposed explicit SQLite connection-close correction. Current exact-head CI and warning-count reduction have not been retrieved in this run; no resolution claim is made.
- No PR was merged, no live broker route was used, and no paper validation was performed.

### Evidence links
- Push #1925: https://github.com/15mj66-vir/Cir/actions/runs/51196554637
- PR #1926: https://github.com/15mj66-vir/Cir/actions/runs/51196569881
- GM-ISB PR #96: https://github.com/15mj66-vir/Cir/pull/96
- SQLite PR #91: https://github.com/15mj66-vir/Cir/pull/91


## PR #97 exact-head CI reconciliation — 2026-12-23

- PR #97 head: `d5ea07bd98cbea705c5aab8b9890bee47b385f71`; base: `main`; state: open, Draft, mergeable, not merged.
- Push run #1928 (ID 51206378614) and Pull Request run #1929 (ID 51206385694) both completed successfully.
- Each run passed the Python 3.11, Python 3.13 and CrewAI jobs. Both Python jobs completed Ruff and `pytest --cov=akhand_arth --cov-report=term-missing --cov-fail-under=90`; CrewAI adapter test passed.
- Exact test counts and coverage percentages were not exposed by the retrieved job metadata; do not infer them.
- PR #97 description was updated with these exact-head results. This is documentation-branch validation only, not runtime integration or paper validation.
- Current main-branch BUILD_STATUS remains older than the open Draft ledger PR; do not treat PR-branch documentation as merged mainline state.

## Current repository reconciliation notes

- GitHub open-PR search confirms PR #97 (ledger), #96 (GM-ISB), #95 (older ledger), #93 (original GM-ISB), #91 (SQLite queue connection closure), #87 (directional Risk Guardian regression) and #78 (Research Guardian hardening) remain open/Draft in the retrieved results.
- PR #91's branch source `chatgpt/sqlite-task-queue-connection-close-r18` contains explicit `contextlib.closing` around SQLiteTaskQueue connections. Its current exact-head CI and quantitative warning reduction were not retrieved in this run; keep the warning fix unverified.
- The provider gateway source confirms provider results are advisory-only and provider health reports registration state, not live connectivity. The test suite's gateway tests use fake adapters; CrewAI adapter CI is not proof of external provider connectivity.
- No new runtime source was changed in this run. No PR was merged, no broker order was placed, and no paper trade was executed.

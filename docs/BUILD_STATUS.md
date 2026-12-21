# Akhand Arth Param AI — Engineering Build Status

Last updated: 2026-12-21

## Operating rule

ChatGPT/GitHub first. Floot is deferred until a requirement demonstrably needs its app runtime, UI, database, deployment or connected resources. Use Replit/Claude/Grok/Manus only for specific work that cannot be completed here or for independent review. Do not claim external review or execution without evidence.

## Current GitHub work

- Phase 1 foundation: draft PR #2; typed contracts, agent registry/orchestration boundary and deterministic planned-risk calculation.
- Phase 2 market microstructure: draft PR #5; market event contracts, deterministic replay and descriptive microstructure metrics.
- Phase 3 governed coordination: draft PR #6; independent-agent quorum, advisory-only findings, and explicit proposal approval state machine.
- Research Guardian follow-up: PR #87; clock propagation and complementary directional-veto regression, stacked on PR #78.
- Research API artifact-store injection: PR #89; shared artifact-store dependency and supervisor lifecycle integration test.

## Status by evidence level

| Capability | Status | Evidence / limitation |
|---|---|---|
| Typed agent/task/risk contracts | Implemented | PR #2 |
| Planned risk ceiling | Implemented | 0.5% max planned risk including estimated costs; not a realized-loss guarantee |
| Market event contracts | Implemented | PR #5 |
| Deterministic event replay | Implemented | PR #5 |
| Spread/depth/trade-intensity metrics | Implemented | PR #5; descriptive proxies only |
| Governed agent quorum | Implemented; CI pending on its stacked branch | PR #6 |
| Human YES/NO proposal lifecycle | Implemented; CI pending on its stacked branch | PR #6; approval does not place an order |
| External LLM provider integration | Not verified in this repository | Credentials and runtime connectivity not established |
| Live NSE/BSE/MCX feed entitlement | Not connected/verified | No live feed claim |
| Strategy runtime/backtest | Implemented | Walk-forward on real Nifty and Bank Nifty bars: no proven edge, see AUDIT_2026-12-19.md |
| Paper order lifecycle | Implemented | Approval hash, kill switch, SQLite state; paper only |
| 500 agents actively running | Not claimed | 500 is a staged logical-role target, not current runtime capacity |
| Research supervisor + shared artifact API store | Source implemented and CI-tested | PR #89; push run #1775, 428 passed, 1 skipped, 93.97% coverage on Python 3.11; Python 3.13 and CrewAI jobs passed |

## CI and validation

- PR #86 SQLite safety foundation previously passed its Python 3.11/3.13 Ruff, pytest/coverage and CrewAI checks. This is source CI evidence, not application-host or paper validation.
- PR #89 first source push run #1773 (run ID 50767698864) tested source commit 30a82f401ab328aed9e22068c9d4cadba814e777 before the follow-up test-injection commit. It failed the supervisor lifecycle test because the test still constructed the app without passing the pipeline's artifact store.
- PR #89 test commit ac49c916b63df06ddbd496f1c3abc47fe5bf7efb added the missing shared-store injection to the supervisor lifecycle test.
- PR #89 latest push run #1775 (run ID 50767709930) validated the later branch head including the source and test correction: Python 3.11 Ruff and pytest passed; 428 passed, 1 skipped, total coverage 93.97%; Python 3.13 Ruff and pytest passed; CrewAI adapter test passed.
- Run #1775 is a push workflow result for the PR head branch. It is not a merge-result test, deployment integration test, multi-host persistence test, or paper validation.
- No PR has been merged. No broker orders have been sent. No live trading is enabled.

## Next sequence

1. Confirm the latest PR #89 head and its corresponding run #1775 commit identity; retain separate head and merge-result evidence.
2. Add explicit regression coverage for the default artifact-store path and injected-store identity; a reopen/recreated-API persistence regression has now been added and awaits CI.
3. Resolve the non-blocking Starlette/httpx TestClient deprecation warning through a separately tested dependency compatibility decision; do not suppress it blindly.
4. Add provenance, freshness and conflict classification to agent findings and validate the directional veto tests.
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

## 2026-12-21 Research Guardian CI follow-up

- PR #87 adds the complementary bullish-evidence/SELL veto regression.
- Push workflow run #1765 (run ID 50733912071) exercised the stacked branch: Ruff passed on Python 3.11 and 3.13; CrewAI passed; pytest reported 426 passed, 1 skipped, and 2 failures.
- One failure exposed a real clock-injection defect: the pipeline did not pass its injected clock into the Risk Guardian handler, so delayed evidence could be evaluated against wall-clock time rather than the pipeline clock.
- Fixed in commit 48df73aa6859345cab19de6598c2a7f14ec54a7b by passing `clock=self._clock` into the Risk Guardian handler.
- The other failure was the injected supervisor health lifecycle assertion in `tests/test_research_api.py::test_worker_health_reports_injected_supervisor_lifecycle_and_rejects_mismatch`; PR #89 later corrected its artifact-store wiring.
- PR #87 is stacked on PR #78's base branch. The current main workflow's pull_request base filter does not include that target branch; push validation is available because the head branch matches `chatgpt/**`. PR #81 proposes the broader target filter and manual dispatch but remains unmerged.
- No live trading, broker execution, paper validation, or PR merge is implied by these checks.

## 2026-12-21 Research API completion-order regression

- PR #87 exact-head push run #1768 (`50741925490`) completed with Ruff passing on Python 3.11/3.13 and CrewAI passing; pytest failed on `test_worker_health_reports_injected_supervisor_lifecycle_and_rejects_mismatch`.
- Actual failure at `tests/test_research_api.py:763`: all three department queue counters reached succeeded, but `/v1/research/runs/{correlation_id}` returned `complete=false`.
- The first follow-up in PR #88 changed the completion predicate to compare the three expected department IDs without depending on result ordering. This alone did not fix the failure.
- Source inspection then confirmed the API and injected supervisor pipeline were using different `ResearchArtifactStore` instances. PR #89 added explicit optional store injection to `create_app` and passed the same store into the test app.
- PR #89's first source run #1773 ran before the follow-up test commit and still failed because the test had not yet injected the shared store. The later run #1775 includes the test correction and is green.
- No runtime deployment or paper validation is claimed.

## 2026-12-21 Research supervisor artifact-store wiring

- PR #89 source commit: `30a82f401ab328aed9e22068c9d4cadba814e777` (`src/akhand_arth/api.py`) adds optional `research_artifact_store` injection to `create_app`.
- PR #89 test commit: `ac49c916b63df06ddbd496f1c3abc47fe5bf7efb` (`tests/test_research_api.py`) passes the exact pipeline store into the API app in the supervisor lifecycle integration test.
- PR #89 ledger commit before this update: `14b2685b0c587cd71264cd3a5f03658f8f7039eb`.
- Run #1775 (ID `50767709930`) passed all three jobs: Python 3.11 (428 passed, 1 skipped, 93.97% coverage), Python 3.13, and CrewAI adapter.
- One Starlette/httpx TestClient deprecation warning remains non-blocking; dependency remediation is outstanding.
- The change validates an in-process supervisor/API shared-store integration test. It does not validate multi-host storage, production process orchestration, restart recovery, live data, or paper trading.


## 2026-12-21 exact-head verification and artifact reopen regression

- Verified PR #89 head `f80134aaa290716b259da174d00ee5530fff6b1e` against push workflow run #1776 (`50789216134`).
- Job logs explicitly show checkout of that exact SHA; Python 3.11 and Python 3.13 test jobs and CrewAI adapter job all succeeded.
- Python 3.11: 428 passed, 1 skipped, 93.97% coverage; Ruff passed. One StarletteDeprecationWarning remains: httpx with starlette.testclient is deprecated; warning is not suppressed.
- Added test commit `a7828f413cac93bb31974fac60e0c139fb697017` to `tests/test_research_api.py`: after supervisor shutdown, reopen the same SQLite artifact database, assert all three department artifacts persist, recreate the API app with the reopened store, and assert the correlation endpoint remains complete.
- The new reopen regression has not yet been run; a fresh push CI result is required.
- Evidence is in-process SQLite close/reopen persistence only. It does not establish multi-host WAL support, deployment lifecycle, external feed entitlement, paper execution, or live trading.


## 2026-12-21 exact-head artifact reopen validation

- PR #89 head: `20dcdb0f11f60625984860311f918f9cc16ffdf1` (branch `chatgpt/research-artifact-store-injection-r16`).
- Push workflow Run #1778 (ID `50799649682`) checked out this exact branch head, confirmed from the job log's `git log -1 --format=%H` output.
- All three jobs succeeded: Python 3.11, Python 3.13, and CrewAI adapter.
- Python 3.11: 428 passed, 1 skipped, 93.97% coverage; Python 3.13: 428 passed, 1 skipped, 93.97% coverage. Ruff passed in both matrix jobs. CrewAI adapter: 1 passed.
- The new close/reopen persistence regression in `tests/test_research_api.py` is included in the exact-head test run and passed as part of the suite. This validates local SQLite close/reopen within one test process, not multi-host deployment or crash/power-loss recovery.
- Python 3.13 emitted 621 warnings in the pytest run; the suite still passed. Python 3.11 emitted one warning. Warning inventory and dependency compatibility remain maintenance work; do not suppress warnings wholesale.
- The latest source/test/ledger head is CI-tested. No production deployment, multi-host persistence, external market-feed entitlement, paper trading, or live trading is validated.


## 2026-12-21 Starlette TestClient httpx2 migration

- PR #90 head branch: `chatgpt/starlette-httpx2-testclient-r17`, exact source commit `8af2a71e5779b91ebb4f81aced883960f5f57610`.
- Push workflow Run #1781 (ID `50809692977`) completed successfully. All three jobs passed: Python 3.11, Python 3.13, and CrewAI adapter.
- Python 3.11: Ruff passed; 428 passed, 1 skipped; total coverage 93.97%. Dependency installation log confirms `httpx2==2.18.1` and Starlette `1.11.2` were installed. No `StarletteDeprecationWarning` appeared in the Python 3.11 job log.
- Python 3.13: Ruff and pytest passed; 428 passed, 1 skipped; coverage 93.97%. The log still reports many ResourceWarnings, including unclosed SQLite database connections in task-queue tests. These warnings are not suppressed and remain a separate cleanup task.
- Added `tests/test_starlette_httpx2_compat.py` at commit `e59945da1f24d57369b20abb8da55fe366f16c6c`. It imports `starlette.testclient` in a fresh subprocess with `StarletteDeprecationWarning` promoted to an error, ensuring the deprecated httpx fallback cannot silently return.
- This regression test is newly committed and has not yet been run by CI. A fresh exact-head run is required before claiming the warning guard passes.
- PR #90 remains Draft/open. The dependency is in the development extra only; direct `httpx` remains installed for any existing code that imports it. No production transport behavior changed.
- This is test dependency compatibility validation only; it is not a deployment, market-feed, broker, paper-trading, or live-trading validation.


## 2026-12-21 SQLite task-queue connection lifecycle follow-up

- PR #90 latest head `fa0d36c0d1c4428ba6dfdde4c9222f54e2892f90` has exact-head push Run #1783 (`50819955762`) with all three jobs successful. Python 3.11 and 3.13 each report 429 passed, 1 skipped and 93.97% coverage; CrewAI adapter reports 1 passed. The new `tests/test_starlette_httpx2_compat.py` warning-as-error subprocess guard is included in the 429-test suite.
- Python 3.13 still reports 617 warnings, including repeated `ResourceWarning: unclosed database` messages.
- Source inspection identified a concrete lifecycle defect: `sqlite3.Connection` context-manager usage commits/rolls back but does not close the connection. `SQLiteTaskQueue` used `with self._connect() as db` throughout its methods despite already importing `contextlib.closing`; targeted tests also used `with queue._connect() as db`.
- A bounded follow-up branch replaces these usages with `with closing(... ) as db` in the queue implementation and tests. This explicitly closes each short-lived connection on success and exception paths. Exact-head CI is required before claiming warning reduction or full resolution.
- No warnings are suppressed. Remaining third-party CrewAI and runner deprecations are separate from the SQLite connection lifecycle.
- This is a source/test resource-lifecycle correction only; it does not establish multi-host storage, deployment, broker connectivity or paper validation.


## 2026-12-21 SQLite task-queue CI follow-up

- PR #91 exact-head push Run #1787 (ID 50831349668) checked out commit `cea191c6772445b67683685a31ca153d5f51eaad`.
- CrewAI adapter job passed. Both Python matrix jobs failed before pytest because Ruff reported I001 import ordering in `tests/test_sqlite_task_queue.py`; no runtime/test assertion failure was reached.
- Corrected only the import ordering in commit `6f70bcfb3a555812cee376add214b910411f42c4`; no assertions or source behavior were changed.
- A new exact-head CI run is required. SQLite connection-close correction and warning reduction remain unverified until that run completes.
- A separate open Draft PR #92 introduces a Money Making Intelligence department. Its claims and evidence require independent repository/data audit before adoption; it is not treated as merged or validated by this ledger.

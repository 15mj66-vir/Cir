# Akhand Arth Param AI — Engineering Build Status

Last updated: 2026-12-19

## Operating rule

ChatGPT/GitHub first. Floot is deferred until a requirement demonstrably needs its app runtime, UI, database, deployment or connected resources. Use Replit/Claude/Grok/Manus only for specific work that cannot be completed here or for independent review. Do not claim external review or execution without evidence.

## Current GitHub work

- Phase 1 foundation: draft PR #2; typed contracts, agent registry/orchestration boundary and deterministic planned-risk calculation.
- Phase 2 market microstructure: draft PR #5; market event contracts, deterministic replay and descriptive microstructure metrics.
- Phase 3 governed coordination: draft PR #6; independent-agent quorum, advisory-only findings, and explicit proposal approval state machine.

## Status by evidence level

| Capability | Status | Evidence / limitation |
|---|---|---|
| Typed agent/task/risk contracts | Implemented | PR #2 |
| Planned risk ceiling | Implemented | 0.5% max planned risk including estimated costs; not a realized-loss guarantee |
| Market event contracts | Implemented | PR #5 |
| Deterministic event replay | Implemented | PR #5 |
| Spread/depth/trade-intensity metrics | Implemented | PR #5; descriptive proxies only |
| Governed agent quorum | Implemented; CI pending | PR #6 |
| Human YES/NO proposal lifecycle | Implemented; CI pending | PR #6; approval does not place an order |
| External LLM provider integration | Not verified in this repository | Credentials and runtime connectivity not established |
| Live NSE/BSE/MCX feed entitlement | Not connected/verified | No live feed claim |
| Strategy runtime/backtest | Implemented | Walk-forward on real Nifty and Bank Nifty bars: no proven edge, see AUDIT_2026-12-19.md |
| Paper order lifecycle | Implemented | Approval hash, kill switch, SQLite state; paper only |
| 500 agents actively running | Not claimed | 500 is a staged logical-role target, not current runtime capacity |

## CI and validation

- Phase 2 CI run 50521964554 failed Ruff on two import-order findings in tests. Those two files were corrected in follow-up commits.
- The connector did not return a subsequent workflow run/status for the correction commits at the time of this update. Therefore Phase 2 is not marked CI-passing.
- Phase 3 CI has not yet returned a workflow run/status for the current branch. Therefore Phase 3 is not marked CI-passing.
- No PR has been merged. No broker orders have been sent. No live trading is enabled.

## Next sequence

1. Restore reliable CI feedback and obtain green Ruff + pytest for Phases 1–3.
2. Add provenance, freshness and conflict classification to agent findings.
3. Extend risk checks to market-data quality, instrument lot/tick, liquidity and execution-cost inputs.
4. Build setup/indicator contracts with completed-bar-only semantics and no look-ahead.
5. Add stop/target/time-exit calculations and cost-aware sizing.
6. Build deterministic historical replay/backtest, then walk-forward/OOS and robustness validation.
7. Build paper order/position/kill-switch lifecycle with human approval and audit.
8. Prepare an exact integration handoff list for Floot/Replit/other tools only after the ChatGPT/GitHub work is exhausted.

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
- The other failure is the injected supervisor health lifecycle assertion in `tests/test_research_api.py::test_worker_health_reports_injected_supervisor_lifecycle_and_rejects_mismatch`; it remains outstanding and must not be hidden or weakened.
- PR #87 is stacked on PR #78's base branch. The current main workflow's pull_request base filter does not include that target branch; push validation is available because the head branch matches `chatgpt/**`. PR #81 proposes the broader target filter and manual dispatch but remains unmerged.
- No live trading, broker execution, paper validation, or PR merge is implied by these checks.

## 2026-12-22 Research Guardian shared-artifact-store backport

- Exact-head Run #1769 on PR #87 failed the supervisor lifecycle assertion at tests/test_research_api.py:763: the injected supervisor pipeline wrote to its supplied ResearchArtifactStore, while create_app constructed a separate store for the correlation endpoint.
- Backport the already CI-validated PR #89 dependency-injection correction without changing the Research Guardian branch base: create_app accepts an optional research_artifact_store and the supervisor lifecycle test passes the same `artifacts` instance used by ResearchDepartmentPipeline.
- This is a narrow integration wiring correction. Exact-head Python 3.11/3.13 Ruff + pytest and CrewAI CI are required; do not claim resolution until green.
- PR #87 remains Draft/open. No merge, broker execution, paper validation, or live-data validation is implied.


## 2026-12-22 Research Guardian shared-store backport validation

- Push workflow run #1769 (run ID 50890111014) completed successfully on branch `chatgpt/research-guardian-bullish-sell-regression-r14` after the shared-store backport.
- Python 3.11: Ruff and pytest passed; 428 passed, 1 skipped; total coverage 93.97%.
- Python 3.13: Ruff and pytest passed; 428 passed, 1 skipped; total coverage 93.97%.
- CrewAI adapter: 1 passed. All three CI jobs completed successfully.
- The injected supervisor lifecycle/shared-artifact-store regression and both directional Risk Guardian conflict tests are included in the passing suite.
- Python 3.13 still reports 605 warnings; Python 3.11 reports 1 warning. The warning count is not considered resolved; classify and reduce remaining warnings in a separate bounded task.
- This validates the PR branch CI only. It does not establish mainline integration, licensed live-data validation, paper-trading validation, or live execution authorization.
- PR #87 remains Draft/open; no merge performed.


## 2026-12-22 SQLite warning source backport on Research Guardian branch

- Exact-head Run #1848 on commit 8dbda7133c1b4b4934081aebee3d6b621d0de28b passed Python 3.11 and 3.13 Ruff/pytest plus CrewAI. Python 3.13 emitted 605 ResourceWarnings.
- The downloaded Python 3.13 job log attributes the warnings to SQLite connections at sqlite_task_queue.py:177 and usage_budget.py:235; this is source evidence, not a generic warning count.
- Backported deterministic connection closure to this stacked Research Guardian branch: 11 queue connection contexts, 11 direct queue-test connection contexts, and the SQLiteUsageBudget schema-initialization connection.
- Changes use contextlib.closing; transaction commit/rollback behavior remains explicit in the existing methods. No warning suppression or assertion weakening.
- Exact-head CI is pending. Do not claim warning reduction or branch integration until the new workflow completes.
- PR #87 remains Draft/open; no merge, broker execution, live data, or paper validation.


## 2026-12-22 — SQLite warning backport follow-up

- Exact-head CI for the SQLite warning backport initially failed Ruff in both Python 3.11 and 3.13: `tests/test_sqlite_task_queue.py` used `closing` at 11 sites without importing it (Run #1851/#1852/#1853; latest failing run #1853).
- Corrected by adding the missing standard-library import; commit: `b2bde7d6a9e3d21eca21cd27c293d56d7181e51f`.
- The production connection-close correction in `src/akhand_arth/sqlite_task_queue.py` had a successful Python CI run at commit `2f9197b45336f2dbb689ecacdaf8cda716fa1269` (Run #1850). The later test and usage-budget commits were blocked by the missing test import before pytest ran; no warning-reduction claim is made for those later commits until exact-head CI completes.
- Next validation: Ruff + full pytest on Python 3.11/3.13, then inspect ResourceWarning count and remaining source locations. SQLite's connection context manager commits/rolls back but does not close; explicit closure remains required.
- Safety: research and paper-only; no broker orders, live trading, credentials, billing, or PR merges.


## 2026-12-22 — SQLite connection cleanup exact-head validation

- Push workflow Run #1856 (run ID 50922568707) completed successfully for the PR #87 head commit `540ae8aa18977f9361c85a89ccd0e5b3f92b4388`.
- Python 3.11: Ruff passed; pytest passed with 428 passed, 1 skipped, 93.97% coverage, and 1 warning.
- Python 3.13: Ruff passed; pytest passed with 428 passed, 1 skipped, 93.97% coverage, and 11 warnings. The warning summary includes the remaining Starlette/httpx deprecation and ten SQLite ResourceWarnings; cleanup is materially improved versus the earlier 605-warning run, but not complete.
- CrewAI adapter: 1 passed; 12 dependency deprecation warnings in that job. These are third-party CrewAI deprecations, not proof of provider connectivity.
- The test import correction for `contextlib.closing` is included in this exact-head run. No warning filters or weakened assertions were used.
- Remaining SQLite warnings include unclosed connections surfaced through Pydantic/AnyIO test paths and must be traced to the owning application/provider lifecycle before further changes.
- This is branch CI evidence only. PR #87 remains Draft/open and stacked on PR #78; mainline integration and paper validation remain outstanding. No PR merge, live data, or broker execution is implied.


## 2026-12-22 — repository status reconciliation

- Fresh GitHub PR inspection confirms PR #86 is CLOSED and MERGED into `main` at 2026-12-21T17:31:51Z; merge commit `f683dd58e4dd3c6046ecfd0959d8e958c8caf51b`. Earlier entries in this ledger describing PR #86 as draft/open are historical and superseded by this status.
- PR #91 remains Draft/open, based on `chatgpt/starlette-httpx2-testclient-r17`; it is not mainline-integrated.
- PR #93 remains Draft/open against `main` and GitHub currently reports `mergeable=false`; do not merge or retarget automatically. Inspect the exact merge conflict before any integration attempt.
- PR #87 remains Draft/open, stacked on `chatgpt/research-guardian-hardening`; its latest head is `68f876867822d17c40e809256d2ab69eb06b9433`. The preceding source/test head `540ae8aa18977f9361c85a89ccd0e5b3f92b4388` has successful push CI Run #1856, but this subsequent documentation-only commit has no workflow run returned yet.

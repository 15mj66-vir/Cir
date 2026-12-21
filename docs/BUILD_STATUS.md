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

## 2026-12-21 Research API completion-order regression

- PR #87 exact-head push run #1768 (`50741925490`) completed with Ruff passing on Python 3.11/3.13 and CrewAI passing; pytest failed on `test_worker_health_reports_injected_supervisor_lifecycle_and_rejects_mismatch`.
- Actual failure at `tests/test_research_api.py:763`: all three department queue counters reached succeeded, but `/v1/research/runs/{correlation_id}` returned `complete=false`.
- Added a narrow API correction on follow-up branch `chatgpt/research-artifact-completion-order-guard-r15`: completion now requires exactly the three expected department artifacts, independent of result ordering.
- Follow-up source commit: `b2c35521217ef7c6a05450f418c0dfc698929555` (`src/akhand_arth/api.py`).
- This is a hypothesis-driven correction to an order-sensitive completion predicate; exact-head CI is required to confirm whether it resolves the supervisor regression.
- PR #87 remains open/draft; this follow-up is stacked on PR #87 and is not merged. No runtime integration or paper validation is claimed.


## 2026-12-21 Research supervisor artifact-store wiring

- PR #88's follow-up supervisor regression was not caused by artifact ordering: the test constructed `ResearchDepartmentPipeline` with an injected `ResearchArtifactStore`, while `create_app` independently constructed a second store at `research_artifacts.sqlite` for the read endpoint.
- Queue counters therefore reflected tasks processed by the supervisor, but `/v1/research/runs/{correlation_id}` read a different database and saw no persisted artifacts.
- Added an explicit optional `research_artifact_store` dependency to `create_app`; the same store is now shared by the API reader and injected pipeline handlers when the host supplies it.
- Updated `test_worker_health_reports_injected_supervisor_lifecycle_and_rejects_mismatch` to inject the exact artifact store used by the pipeline. No assertions were weakened.
- Follow-up branch: `chatgpt/research-artifact-store-injection-r16`. Exact-head CI is pending; this correction is not yet validated.
- No broker route, live execution, deployment, paper validation, or PR merge is introduced.

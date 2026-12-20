# Akhand Arth Param AI — Engineering Build Status

Last updated: 2026-12-20 21:49 IST

## Operating rule

ChatGPT/GitHub first. Floot is deferred until a requirement demonstrably needs its app runtime, UI, database, deployment or connected resources. Use other tools only for a specific capability unavailable here or evidenced independent review.

## Evidence refresh

This section is based on live GitHub connector inspection on 2026-12-20. Historical PR descriptions are not proof of current mainline implementation.

### Default-branch CI configuration

- The current main workflow at .github/workflows/python-ci.yml has pull_request.branches set to main and claude/** only. It does not include chatgpt/**.
- push.branches includes chatgpt/**. Push and pull-request events are separate evidence.
- PR #81 proposes adding chatgpt/**, but its exact-head run #1713 failed Ruff in both Python jobs; CrewAI passed. Ruff reported I001 in tests/test_sqlite_execution_state_provider.py: BreakerSnapshot must precede BreakerState.
- The CI trigger change is not merged and is not active on main.

### Exact-head failures inspected

- PR #82 commit 1ee1aacbd162a9d5b2277375d92e2654399b8cf5: Ruff passed in both Python jobs, but pytest collection failed because akhand_arth.execution_state_snapshot is absent from the tested checkout. This is a missing source dependency, not an import-order failure. The durability/recovery assertions did not execute.
- PR #78 run 50625069058: Ruff passed; 425 passed, 2 failed, 1 skipped; coverage 93.92%. Failures:
  - test_worker_health_reports_injected_supervisor_lifecycle_and_rejects_mismatch
  - test_pipeline_rechecks_market_freshness_at_risk_stage (review_required returned where veto was expected).
- PR #80 run 50636325141: Ruff failed in both Python jobs on the I001 import ordering in tests/test_sqlite_execution_state_provider.py; pytest was skipped.
- PR #81 run 50643067147: Python 3.11 and 3.13 Ruff failed; CrewAI passed.
- PR #82 run 50643130903: Ruff passed; pytest failed at collection with ModuleNotFoundError for akhand_arth.execution_state_snapshot; CrewAI passed.

### Evidence classification

| Area | Current classification |
|---|---|
| CI guardrails PR #79 | Previously reported successful exact-head run; not equivalent to mainline protection |
| chatgpt/** PR trigger | Proposed in PR #81; default-branch workflow unchanged |
| SQLite execution-state test | Import order corrected in PR #82; required source module missing in tested base |
| Research Guardian | Two failed tests remain in PR #78 |
| 619-tool taxonomy | PR #73 draft scope; not proof that 619 tools are implemented |
| 500 specialist roles | Staged logical-role target; not 500 active agents |
| Paper trading | Repository paper-only code; external broker reconciliation and paper-forward validation not established |
| Live NSE/BSE/MCX feed | Entitlement and connectivity not verified |

## Next engineering actions

1. Reconcile PR #82 with the branch that introduces src/akhand_arth/execution_state_snapshot.py; do not add a dummy module or weaken tests to hide collection failure.
2. Correct the two PR #78 failures at source and rerun exact-head CI.
3. Correct PR #81/PR #80 Ruff import ordering, then verify a new exact-head run.
4. Refresh this ledger after exact-head results change.
5. Preserve human approval, independent risk veto, kill switch and audit invariants.

## Safety invariants

- ₹20,00,000 simulated paper capital only.
- Planned per-trade risk ceiling 0.5%, including estimated costs; not a realized-loss guarantee.
- Missing, stale or unauthorized data fails closed.
- Every paper proposal requires explicit human YES/NO.
- No live broker order placement, credentials, account changes, paid subscriptions, billing changes, publishing or PR merge without separate explicit authorization.
- No PR has been merged as part of this run.

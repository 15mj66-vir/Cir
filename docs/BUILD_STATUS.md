# Akhand Arth Param AI — Engineering Build Status

Last updated: 2026-12-20 23:45 IST

## Operating rule

ChatGPT/GitHub first. Floot is deferred until a requirement demonstrably needs its app runtime, UI, database, deployment or connected resources. Use other tools only for a specific capability unavailable here or evidenced independent review.

## Evidence refresh

This ledger reflects direct GitHub inspection on 2026-12-20. Historical PR descriptions are not proof of current mainline implementation.

### Default-branch workflow

- Main `.github/workflows/python-ci.yml` still has `pull_request.branches: [main, "claude/**"]`; it does not include `chatgpt/**`.
- Push filters include `chatgpt/**`, but push and pull-request triggers are separate.
- PR #81 head `844d44b16f40a351902cf7e7be5734ab29792863` changes the pull-request filter and fixes Ruff import ordering. Its latest observed run #1729 (ID `50655428119`) has Ruff PASS on Python 3.11 and 3.13, CrewAI PASS, but pytest FAIL on both Python versions. Thus the workflow-filter proposal is not yet CI-green and is not active on main.
- The workflow run #1729 jobs show failure at the pytest step, after successful dependency installation and Ruff. This is distinct from the earlier Ruff failure.

### Dependency-stack finding

- PR #82 head `1ee1aacbd162a9d5b2277375d92e2654399b8cf5` fixes Ruff ordering, but run #1716 fails pytest collection with `ModuleNotFoundError: akhand_arth.execution_state_snapshot`.
- The current main source directory listing does not contain `src/akhand_arth/execution_state_snapshot.py`. PR #82 is based on main and changes only the test import order; it does not introduce the missing provider.
- Do not add a placeholder module or weaken/remove the durability tests. First identify the intended provider contract and the branch/commit that owns its implementation, then stack or retarget the test against that actual implementation.
- PR #81 run #1729 confirms the same missing-provider dependency blocks pytest after Ruff is green.

### Other outstanding exact-head evidence

- PR #78 head `f848369b04ef97e7a42d25fa356a1a31b877d93a`: earlier run #1707 had two failures:
  - `test_worker_health_reports_injected_supervisor_lifecycle_and_rejects_mismatch`
  - `test_pipeline_rechecks_market_freshness_at_risk_stage`, where `review_required` was returned instead of `veto`.
  No newer workflow run was found for that exact head during this inspection.
- PR #74 Options Portfolio: latest PR head remains `bd2b104aff73685530036030c9d07eb15da132b8`; earlier CI failed Ruff. No new run was found for this exact head in this inspection.
- PR #76 Cost-Aware Sizing: head `f08f85ebf895c25224d6c90597bc6791c6e8306c`; exact-head validation remains outstanding.
- PR #83 is the current evidence-ledger PR; this update records run #1729 and the missing source dependency. Its new exact-head CI must be observed before marking this documentation update tested.

## Evidence classification

| Area | Status |
|---|---|
| PR #79 engineering guardrails | Earlier exact-head workflow reported successful; does not establish mainline branch protection |
| PR #81 CI filter | Proposed; Ruff PASS, pytest FAIL on latest observed run #1729 |
| SQLite execution-state provider | Missing from main source tree; dependency owner/contract unresolved |
| PR #78 Research Guardian | Two earlier regression failures; fresh exact-head run required |
| PR #73 619-tool taxonomy | Draft registry scope, not proof that 619 tools are implemented |
| 500 specialist roles | Staged logical-role target, not 500 active agents |
| Paper trading | Paper-only code exists; external broker reconciliation and paper-forward validation not established |
| Live NSE/BSE/MCX feeds | Entitlement and connectivity not verified |

## Next engineering actions

1. Locate the real SQLite execution-state provider contract and owning branch/commit; reconcile PR #82 without dummy code or weakened tests.
2. Fix the two PR #78 worker/freshness regressions and rerun exact-head CI.
3. Revalidate PR #74 Options Portfolio and PR #76 cost-aware sizing on their latest heads.
4. Keep PR #81's CI trigger change unmerged until all exact-head checks pass; its addition is not active on main until an approved merge.
5. Continue completed-bar strategy and deterministic OOS validation only after foundational CI is reliable.

## Safety invariants

- ₹20,00,000 simulated paper capital only.
- Planned per-trade risk ceiling 0.5%, including estimated costs; not a realized-loss guarantee.
- Missing, stale or unauthorized data fails closed.
- Every paper proposal requires explicit human YES/NO.
- Independent Risk Guardian veto and kill switch remain mandatory.
- No live broker order placement, credentials, account changes, paid subscriptions, billing changes, publishing or PR merge without separate explicit authorization.
- No PR was merged as part of this engineering run.


### Follow-up inspection — 2026-12-21 00:46 IST

- Open PR inventory was refreshed: PR #83 remains draft/open at head `544dc951be7daf46cfc4b66c2daedf3469037458`; PR #82 remains draft/open at `1ee1aacbd162a9d5b2277375d92e2654399b8cf5`; PR #81 remains draft/open at `844d44b16f40a351902cf7e7be5734ab29792863`. No PR was merged.
- PR #83 exact-head run #1733 (ID `50661916325`) failed in Ruff on both Python 3.11 and 3.13; pytest was skipped; CrewAI passed. The push run #1732 for the same SHA also failed. Therefore this ledger branch itself is not CI-validated.
- A fresh recursive tree inspection of `main` confirms `tests/test_sqlite_execution_state_provider.py` exists, but the source tree contains none of `execution_state_snapshot.py`, `market_data_circuit_breaker.py`, or `protective_checkpoint.py`. The test imports all three. This is a broader orphaned test/dependency-slice problem, not just one missing provider module.
- GitHub code search for `execution_state_snapshot` in this repository returned zero indexed matches (search index marked incomplete); this is not proof that no branch owns it. Do not create an implementation until branch/commit history and the intended store contracts are inspected.
- PR #83 run #1733 jobs: CrewAI passed; Python 3.11 and 3.13 failed at `ruff check src tests`; pytest did not run. The current default-branch workflow still lacks `chatgpt/**` in the pull_request base filter, as confirmed from the raw main workflow.

## Revised next actions

1. Trace the orphaned SQLite test's introduction commit and inspect all candidate branches/PRs for the three imported store contracts before implementing anything.
2. Fix the Ruff findings on the exact PR #83 branch, then rerun CI; do not infer pytest status from skipped jobs.
3. Reconcile PR #81/#82 only after the dependency slice is found or a coherent replacement contract is designed with full store tests.
4. Preserve PR #78's two outstanding Risk Guardian regressions and obtain a fresh exact-head run before changing its status.

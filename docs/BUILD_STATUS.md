# Akhand Arth Param AI — Engineering Build Status

Last updated: 2026-12-23 (run 11 exact-head verification)

## Latest exact-head CI evidence

- Repository: `15mj66-vir/Cir`; default branch: `main`.
- Main head at this inspection: `834c564aa7eb2eef394357f808e52e5f7d4abe38` (Department 21 merge, 2026-12-21T17:32:03Z).
- Documentation work remains on draft PR #97; no implementation PR was merged during this run.
- PR #97 branch: `chatgpt/ledger-reconcile-ci-2026-12-23`; exact head: `5e6b4a7ba720bcd8a03b44ebeec78159a1e4ada5`.
- Push workflow #1948 (run ID 51296016847) completed successfully on that exact head.
- Pull Request workflow #1949 (run ID 51296028496) completed successfully on that exact head.
- Each workflow had three successful jobs: Python 3.11, Python 3.13 and CrewAI.
- Both Python jobs passed Ruff and `pytest --cov=akhand_arth --cov-report=term-missing --cov-fail-under=90`; CrewAI passed `tests/test_crewai_adapter.py -rs`.
- The job metadata confirms command success but does not expose pytest pass/skip counts or the exact coverage percentage. Do not infer those metrics.
- These runs validate commit `5e6b4a7...` only. They do not validate later commits or other PR heads.
- GitHub workflow runs are tied to a specific head SHA and event; retain this exact-head discipline: https://docs.github.com/en/rest/actions/workflow-runs.

## Repository and pull-request checkpoint

- `main` remains at `834c564aa7eb2eef394357f808e52e5f7d4abe38`; recent documentation commits are on PR #97's branch, not main.
- PR #97 is open/Draft and unmerged. No merge was performed.
- The repository has a large stacked-PR backlog. Do not equate the existence of a branch or green CI on a dependent branch with mainline integration.
- Relevant current open heads observed:
  - PR #78 Research Guardian: `f848369b04ef97e7a42d25fa356a1a31b877d93a`, base `chatgpt/research-pipeline-host-api`.
  - PR #87 directional-veto regression: `3f7f00408b72993d55a958e4e10ccf86abed08ea`, base `chatgpt/research-guardian-hardening`.
  - PR #89 shared artifact-store injection: `d099a6b047107a101e7195db7c39137a34299293`, base `chatgpt/research-artifact-completion-order-guard`.
  - PR #91 SQLite task-queue closure: `6e191da3f5eab1a8b2061bf3b7812d675f61cf6b`, base `chatgpt/starlette-httpx2-testclient`.
  - PR #96 selective GM-ISB integration: `d9568ea814f242aec0612dc77819d7897bd03013`, base `main`.
- PR #87's earlier Push CI is stacked-branch evidence only; it is not proof that PR #78 is fixed or that either is integrated into main.
- PR #89's store injection must be ancestry-reconciled with #87 before any cherry-pick or duplicate implementation.

## Status by evidence level

| Capability | Status | Evidence / limitation |
|---|---|---|
| Typed agent/task/risk contracts | Implemented | Phase 1 foundation exists in main history; integration scope still needs consolidation |
| Planned risk ceiling | Implemented | 0.5% max planned risk including estimated costs; not a realized-loss guarantee |
| Market event contracts and deterministic replay | Implemented | Phase 2 foundation exists; metrics are descriptive proxies, not full exchange order-book truth |
| Governed agent quorum and provider-neutral adapters | Implemented in repository branches | Exact integration and runtime provider connectivity are not established by adapter unit tests |
| Human YES/NO proposal lifecycle | Source implementation exists | Full end-to-end approval, immutable audit and replay validation remain outstanding |
| External LLM provider connectivity | Not verified | Credentials and runtime connectivity are not established |
| Live NSE/BSE/MCX entitlement | Not connected/verified | No live feed claim; licensed tick/order-book data remains a separate entitlement |
| Strategy/backtest | Implemented in source | Department 21 evidence exists; survivorship and data-provenance assumptions require independent audit |
| Paper order lifecycle | Source foundation exists | Full host integration and sustained paper validation remain outstanding |
| Durable SQLite breaker/checkpoint/snapshot | Mainline merged | PR #86 merged in main history; host-level restart and paper validation remain outstanding |
| Research Guardian | Partial / stacked PRs | #78 has known behavioral failures; #87/#89 contain related fixes/tests but are not mainline integrated |
| SQLite task queue connection closure | Open PR #91 | Earlier CI evidence exists; current-head cancellation/exception behavior and warning reduction need exact validation |
| 500 logical specialist roles | Staged architecture target | Do not claim 500 active agents or 500 distinct foundation models |

## Research Guardian failure and dependency analysis

- PR #78 remains open/Draft on its older stacked head. Its previously inspected run #1765 had two Python behavioral failures: supervisor/API completion correlation and stale-evidence risk-stage decision. Coverage was 93.92%, so lowering the coverage threshold is not an acceptable fix.
- PR #87 adds a bullish-evidence SELL-direction veto regression and was previously tested on its own stacked branch (428 passed, 1 skipped, 93.97% coverage on Python 3.11/3.13, plus one CrewAI test, as recorded in its branch evidence). This is not a matching PR-event validation for the current head and not mainline integration.
- PR #89 injects a shared `ResearchArtifactStore` into `create_app` and checks persistence after reopening the artifact database. It is a separate dependent branch, not proof of multi-host/distributed transaction safety.
- Do not transplant either correction blindly. Compare actual merge bases and file diffs, then test a single combined branch while preserving existing successful regression tests.
- Effective market evidence age must include both the finding's original data age and elapsed time since the persisted artifact timestamp. Invalid/naive timestamps or stale data must fail closed.
- Preserve separate assertions for shared-store identity/correlation completion, stale-data veto, directional conflict veto and idempotent handoff.

## SQLite safety

- PR #86 is merged in main; its durable breaker/checkpoint/snapshot implementation was previously exact-head CI-tested.
- PR #91 is still open/Draft and targets a stacked TestClient dependency branch.
- Do not suppress ResourceWarnings. Verify explicit connection closure on success, exception and cancellation; inspect Python 3.13 logs and quantify warning changes before claiming resolution.
- Full application-host restart recovery and paper validation remain outstanding.

## Next bounded engineering sequence

1. Reconcile PR #78/#87/#89 ancestry and current exact-head workflow events; avoid duplicate shared-store code.
2. Build or update one integration branch with explicit shared-store identity, API completion correlation, stale evidence veto, directional veto and idempotency regression tests.
3. Run Python 3.11, Python 3.13 and CrewAI checks on the exact combined head; inspect job logs and actual pytest metrics.
4. Verify SQLite connection closure on success, exception and cancellation without warning suppression.
5. Validate human YES/NO approval, immutable audit, replay protection, independent Risk Guardian veto and kill switch end-to-end.
6. Continue data licensing/freshness contracts, completed-bar-only indicators, realistic lot/tick/cost sizing, deterministic replay and unbiased OOS/walk-forward validation.
7. Keep a separate evidence label for implemented, unit-tested, integration-tested and paper-validated.

## Safety invariants

- ₹20,00,000 is simulated paper capital only.
- Planned risk ceiling: 0.5% per trade including estimated costs; gaps, slippage, outages and rejected exits can exceed planned loss.
- Missing, stale or unauthorized data must fail closed.
- Every paper-trade proposal requires explicit human YES/NO; approval does not authorize live brokerage.
- Independent Risk Guardian veto, kill switch, margin/liquidity checks and audit trail remain mandatory.
- No live order placement, broker execution, credentials, account changes, paid subscriptions, billing changes, publishing or deployment without separate explicit authorization.
- Public/delayed data must not be represented as licensed live/tick/order-book data.
- 500 logical specialist roles are staged, not all active.
- No SEBI or broker compliance approval is implied.
- Keep implementation PRs Draft/Open; no merge without explicit user approval.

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

## Evidence refresh — 2026-12-20 (GitHub source checkpoint)

This section supersedes any earlier status statement above when the two conflict. Source baseline inspected from `main` at the time of this refresh; current default-branch CI workflow is `.github/workflows/python-ci.yml`.

### Exact-head CI evidence

| Work item | Head SHA | Workflow run | Result | Evidence |
|---|---|---:|---|---|
| PR #79 engineering guardrails | `d173eae5a8c719cd7a5776ccbd553eeaede4a4da` | #4 / 50629708516 | PASS | Python 3.11, Python 3.13, dependency audit and Bandit all passed |
| PR #78 research guardian hardening | `f848369b04ef97e7a42d25fa356a1a31b877d93a` | #1707 / 50625069058 | FAIL | 425 passed, 2 failed, 1 skipped; coverage 93.92%; Ruff passed |
| PR #74 options portfolio Ruff follow-up | `bd2b104aff73685530036030c9d07eb15da132b8` | #1699 / 50623998375 | FAIL | Python 3.11/3.13 lint/test jobs failed; CrewAI passed |
| PR #76 cost-aware position sizing | `f08f85ebf895c25224d6c90597bc6791c6e8306c` | #1642 / 50614914198 | FAIL | Exact head is not green; inspect job logs before changing code |
| PR #79 earlier usage-budget correction | `d173eae5a8c719cd7a5776ccbd553eeaede4a4da` | #3 / 50627269652 | FAIL | Regression fixture had insufficient total budget; later exact-head run #4 passed |

### Failure detail and next action

- PR #78 run #1707: `tests/test_research_api.py::test_worker_health_reports_injected_supervisor_lifecycle_and_rejects_mismatch` failed; `tests/test_research_pipeline.py::test_pipeline_rechecks_market_freshness_at_risk_stage` returned `review_required` instead of `veto`. Fix both causes; do not weaken assertions.
- PR #74 run #1699: import/lint correction branch still failed. Read the exact job logs and fix the remaining Ruff finding before claiming validation.
- PR #76 run #1642: failed exact-head validation. Review the job output and reconcile the cost-sizing tests with the current main/parent contracts.
- PR #79 run #4 passed on the exact head SHA listed above. This validates its current guardrail workflow and test/security matrix only; it does not validate unrelated PRs or integrations.

### Current integration/evidence boundaries

- Research pipeline PR #70 is still a Draft PR. Its description specifies authenticated Market → Quant → Risk Guardian orchestration, durable SQLite queue/artifacts, bounded worker supervisor and paper-only approval controls; this is not proof of a multi-host deployment.
- PR #78 is Draft and not CI-passing. Risk freshness recheck, directional conflict veto and retry idempotency must not be treated as validated until corrected and green on its exact head.
- PR #73 options/department registry is a Draft taxonomy and analytics foundation. The 619 tool IDs are not proof of 619 implemented tools; 500 specialist roles are staged logical roles, not 500 active agents.
- No external live NSE/BSE/MCX feed entitlement, broker order route, or Floot deployment is verified by these GitHub checks.
- No paper-forward validation is recorded by this refresh. Synthetic fixtures and unit tests are not paper trading.

### Safety invariants reaffirmed

- Simulated capital only: ₹20,00,000.
- Planned per-trade risk ceiling: 0.5% including estimated costs (₹10,000 planned ceiling at the stated simulated capital); not a guarantee on realised loss.
- Every paper proposal requires explicit human YES/NO and remains subject to independent Risk Guardian veto and kill switch.
- Missing, stale, malformed, contradictory or unauthorized data must fail closed.
- No live orders, credentials, account/billing changes, paid services, publishing or PR merges are authorized by this engineering run.

# Akhand Arth Param AI — Engineering Build Status

Last updated: 2026-12-20 (GitHub evidence reconciliation)

## Operating rule

ChatGPT/GitHub first. Floot is deferred until a requirement demonstrably needs its app runtime, UI, database, deployment or connected resources. Use other tools only for a specific unavailable capability or independent review, and report only evidence actually received.

## Repository checkpoint

- Default-branch base at PR creation: `3fdfd2c739490e696a9446a132b6258faed51aa5` (durable SQLite execution-state documentation commit). The earlier inspected commit `75adbd8` is its parent checkpoint, not the latest base.
- This ledger is a documentation-only reconciliation branch; it does not change runtime behavior.
- PRs remain open/draft unless GitHub explicitly reports otherwise. No merge is authorized by this ledger.

## Evidence-level status

| Capability | Status | Evidence and boundary |
|---|---|---|
| Phase 1 typed contracts and planned-risk foundation | Open PR / source exists | PR #2; do not call merged based on this ledger |
| Phase 2 market-event contracts and deterministic replay | Open PR / source exists | PR #5; exact current-head CI not established here |
| Phase 3 provider-neutral advisory coordination and approval contracts | Open PR / source exists | PR #6; provider credentials and live connectivity not verified |
| Governed 500-role catalogue | Definition/validation work exists | PRs #19 and #22 describe catalogue/governance; this is not 500 running agents |
| Durable Market → Quant → Risk research pipeline | CI evidence reported for earlier exact head | PR #65 reports run #1047, 349 passed / 1 skipped on Python 3.11, Python 3.13 passed, CrewAI passed, 93.62% coverage; later integration must be checked separately |
| Department-scoped artifact read API | Open stacked PRs | PRs #66, #67 and #69; host integration and exact-head CI remain separate gates |
| Bounded research pipeline host API | Open PR | PR #70; PR description documents paper-only and single-host limitations; verify latest exact head before treating as CI-validated |
| Research expiry timezone validation | Exact-head CI passed | PR #72 reports run #1175 / run ID 50600943120, 3 jobs successful |
| 20-department / 60-subdepartment initial registry and options foundation | Open PR; validation failure found | PR #73 run #1232 failed Ruff in Python 3.11/3.13 jobs; pytest did not run in those jobs |
| Options portfolio lint correction | Follow-up open PR; further fix committed | PR #74 commit `303bfa9` ran as #1235 and failed Ruff I001 in `tests/test_options_portfolio.py`; pytest was skipped in Python 3.11/3.13 jobs while CrewAI passed. Follow-up import-order commits `2d55f7e` and `e1b4e45` are newer; no workflow run for latest head `e1b4e45207d423d185d3b3646496145d0b8c476a` was returned at this check. Do not mark passed |
| Stacked-PR CI trigger correction | Open PR | PR #57 proposes adding `chatgpt/**` and `phase-*/**` to pull_request base-branch filters. Current default-branch workflow still lists only `main` and `claude/**` under `pull_request.branches`; correction is not on default branch |
| Event-bus in-flight retention protection | Earlier exact-head CI reported successful | PR #40; retain the run evidence on the PR, do not generalize to unrelated branches |
| Live NSE/BSE/MCX feed entitlement | Not verified | No claim of licensed live/tick/order-book access |
| External LLM account connectivity | Not verified | Adapter code/fake-transport tests do not prove authenticated provider connectivity |
| Paper validation | Not established for the complete system | Unit/API tests are not paper-session evidence |
| Live trading | Disabled / not authorized | No broker order placement |

## CI interpretation

- A successful check is evidence for the exact commit SHA it ran against, not automatically for later commits or stacked dependent PRs.
- The current default-branch workflow at this checkpoint has:
  - push branches: `main`, `phase-*/**`, `claude/**`, `chatgpt/**`
  - pull-request base branches: `main`, `claude/**`
- Therefore a PR targeting a `chatgpt/**` base can miss the pull-request trigger until the workflow correction is present on the default branch. A push-triggered run, if any, must be checked independently by SHA.
- GitHub skipped checks may appear successful in some contexts; inspect the actual workflow run and jobs, not only a summary badge.

## Next engineering sequence

1. Resolve the CI trigger correction through review/explicit merge authorization; until then, distinguish push CI from PR CI.
2. Obtain exact-head CI for PR #74 and validate the options foundation; fix any new failures rather than inheriting PR #73's failed run.
3. Validate worker lease renewal, crash/restart recovery, idempotent redelivery and dead-letter behavior end-to-end.
4. Complete provenance, freshness, licensing and conflict classification across specialist findings.
5. Keep Risk Guardian independent and fail-closed; test missing/invalid risk inputs and veto propagation.
6. Enforce completed-bar-only strategy inputs, warm-up/null rules and no-look-ahead tests.
7. Validate costs, tick/lot sizing, invalidation, stop/target/time exits and deterministic replay.
8. Run out-of-sample/walk-forward and robustness tests before any paper-session claims.
9. Verify paper order/position/kill-switch/journal lifecycle with mandatory human YES/NO.
10. Produce an exact integration handoff only for capabilities that demonstrably require Floot or another external runtime.

## Safety invariants

- ₹20,00,000 is simulated paper capital only.
- Planned per-trade risk ceiling: 0.5% including estimated costs; this is not a guarantee against gaps, slippage, outages or execution failures.
- Missing, stale or unauthorized data fails closed.
- Every paper-trade proposal requires explicit human YES/NO.
- Independent Risk Guardian veto, margin/liquidity checks, kill switch and audit trail remain mandatory.
- No live order placement, credentials/account changes, paid subscriptions, billing changes, publishing or PR merge without separate explicit authorization.
- Public/delayed data must not be represented as licensed live/tick/order-book data; no SEBI or broker compliance approval is implied.

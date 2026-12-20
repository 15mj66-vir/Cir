# Akhand Arth Param AI — Engineering Build Status

Last updated: 2026-12-20

## Operating rule

ChatGPT/GitHub first. Floot is deferred until a requirement demonstrably needs its app runtime, UI, database, deployment or connected resources. Use other tools only for a specific capability unavailable here or for independent review, and report only evidence actually obtained.

## Current repository baseline

- Default branch: `main`.
- Audited baseline commit: `125092d616d89099cc13c6a9c88b035b65da6d7c`.
- Phase 1–3 foundation is consolidated in the merged baseline (PR #8).
- Open PR inventory at this audit: #1, #2, #5, #6, #19–#30, and #32–#40. This includes historical Phase 1–3 branches, Dhan/outbox/stream work, market-data and paper-gate work, department orchestration, and documentation/event-bus increments.
- PR #8 is merged into main. Several older open PRs are stacked or overlap the merged baseline; do not merge them without comparing exact diffs and dependencies.
- PR #39 is the draft evidence-reconciliation branch. PR #40 is the draft event-bus in-flight/pending-retry capacity guard.
- Re-check PR state and exact head SHA before each build; branch names alone are not evidence of open/merged state.

## Status by evidence level

| Capability | Status | Evidence / limitation |
|---|---|---|
| Typed agent/task/risk contracts | Implemented; audited | Main source and Phase 1–3 audit |
| Deterministic planned-risk ceiling | Implemented; tested | 0.5% maximum planned risk including estimated costs; not a realized-loss guarantee |
| Market event contracts and deterministic replay | Implemented; tested | Main source and historical audit |
| In-process department event bus | Implemented; CI-tested at PR #40 head | In-flight and failed/pending subscriber retention guards; bounded and in-process only, not durable or cross-process |
| Paper proposal and human YES/NO lifecycle | Implemented; tested | Approval does not place a live order |
| Paper state persistence and kill switch | Implemented; tested | SQLite state validation; paper only |
| Audit hash chain | Implemented; tested | Tamper-evident detection, not immutable/WORM storage |
| Initial deterministic specialist cohort | 3 agents | Not 500 active agents |
| 500 specialist-role catalogue | Defined | Logical role target; disabled catalogue entries are not running agents |
| Department operations | Partial | Shared contracts and event foundation; full 20-department worker deployment not verified |
| External LLM provider calls | Not verified | Credentials, entitlement, runtime connectivity and provider cost controls require separate verification |
| NSE/BSE/MCX live feed entitlement | Not connected/verified | Public/delayed data must remain distinct from licensed live/tick/order-book feeds |
| Strategy/backtest | Implemented; historical research tested | Existing audit found no proven positive edge; no strategy is approved as profitable |
| Walk-forward/OOS robustness | Outstanding release gate | Independent validation still required |
| Floot end-to-end integration | Outstanding | Requires actual Floot runtime, database/UI/deployment access |

## CI and validation

- Main baseline has a successful Python CI run recorded in GitHub Actions; check the latest exact commit before relying on it.
- PR #39 head `cc9f9258403bb0a66775b7eb6b91eef5e9f2073e` has a successful exact-head Python CI run #844 (run ID `50569823802`, event `pull_request`, completed 2026-12-20 02:21 UTC).
- PR #40 initial capacity-guard commit `0df7eb3c90c4891f7aa4c7748905fcf74b28760e` passed Python CI run #848 (run ID `50574983217`).
- PR #40 latest head `bed821f2b4757e450c5611fcc3aae5c493b17d43` passed Python CI run #863 (run ID `50575195863`, event `pull_request`): Python 3.11 and 3.13 Ruff + pytest with 90% coverage threshold, and CrewAI adapter tests all succeeded.
- The PR #40 head test run included the in-flight delivery retention and failed-subscriber retry-retention regression tests.
- A successful CI run applies only to its recorded commit and jobs; it does not validate other open or historical branches.

## Next sequence

1. Review the department queue/worker chain in dependency order; add lease-expiry, duplicate-dispatch and restart recovery tests.
2. Complete one vertical slice: authenticated task intake → specialist advisory finding → independent Risk Guardian veto → human YES/NO → audit record.
3. Add provenance, freshness and conflict classification to specialist findings.
4. Build completed-bar-only strategy runtime with warm-up/null rules and no look-ahead.
5. Validate stops, targets, time exits, lot/tick sizing and realistic costs.
6. Run deterministic replay, walk-forward/OOS and robustness/Monte Carlo evaluation before paper promotion.
7. Prepare exact Floot/Replit handoff only for verified runtime-specific blockers.

## Safety invariants

- ₹20,00,000 simulated paper capital only.
- Planned risk ceiling: 0.5% per trade including estimated costs. Gaps, slippage, outages and failed exits can exceed planned loss.
- Missing, stale, conflicting or unauthorized data fails closed.
- Every paper-trade proposal requires explicit human YES/NO.
- Risk Guardian veto, kill switch, margin/liquidity checks and audit trail remain mandatory.
- No live order placement, broker/account credential changes, paid subscriptions, billing changes, publishing or PR merge without separate explicit authorization.

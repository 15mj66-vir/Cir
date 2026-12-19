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

## Update — 2026-12-20 (GitHub evidence)

The following incremental work is now present on stacked feature branches; none of these PRs has been merged into main:

| PR | Work | Latest verified state |
|---|---|---|
| #26 | FeedRouter/data-quality → microstructure → completed-bar regime → advisory risk readiness | Open, ready for review; latest head CI passed Python 3.11, Python 3.13 and CrewAI |
| #27 | Reject future-dated and unordered completed bars before risk calculation | Open, ready for review; latest head CI passed Python 3.11, Python 3.13 and CrewAI |
| #28 | Bind strategy signal side/entry/stop/lot to a recalculated risk decision; create paper-only proposals | Open, ready for review; latest head CI passed Python 3.11, Python 3.13 and CrewAI |
| #29 | Preserve an unexpired proposal after temporary market-data rejection; consume only on No or successful paper submit | Open, ready for review; latest head CI passed Python 3.11, Python 3.13 and CrewAI |

Additional verified scope:
- Signal validation requires eligible market data, microstructure evidence and a known regime.
- Proposal lot size is checked against risk-approved units.
- Regression coverage exercises the explicit human Yes → paper broker → audit path.
- Temporary missing/stale quote failures no longer consume the pending proposal; a fresh quote can be supplied and the same proposal retried.
- These are stacked PRs, not production deployment. PRs #20–25 also remain unmerged. Do not report these changes as present on main until the dependency chain is reviewed and merged.
- No live broker execution, real Dhan session, market-data entitlement, or Floot production deployment is claimed.

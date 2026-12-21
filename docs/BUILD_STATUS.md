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
- SQLite task queue connection closure: PR #91; explicit connection close semantics.
- GM-ISB-001: PR #93; executable multi-timeframe breakout/retest research strategy and backtest CLI.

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
| External LLM provider integration | Not verified | Credentials and runtime connectivity not established |
| Live NSE/BSE/MCX feed entitlement | Not connected/verified | No live feed claim |
| Strategy runtime/backtest | Implemented research components | Existing backtester and GM-ISB-001; no profitability claim |
| Paper order lifecycle | Implemented components; end-to-end validation pending | Approval hash, kill switch and SQLite state; paper only |
| 500 agents actively running | Not claimed | 500 is a staged logical-role target, not current runtime capacity |
| Research supervisor + shared artifact API store | CI verified | PR #89; run #1778 exact head, 428 passed, 1 skipped, 93.97% coverage on Python 3.11 and 3.13; CrewAI passed |
| Starlette TestClient httpx2 migration | CI verified at prior head | PR #90; run #1781 and follow-up run #1783 reported green; compatibility guard included in later test suite |
| SQLite task queue connection closure | CI verified at corrected head | PR #91; corrected head `6e191da3f5eab1a8b2061bf3b7812d675f61cf6b`, push run #1790 (`50844508503`) all 3 jobs succeeded |
| GM-ISB-001 strategy/backtest | CI verified at current PR head | PR #93 head `4ca95640898c54ad3e492172104c16df629feb6b`, run #1833 (`50847228772`) all 3 jobs succeeded; configuration audit findings remain open |

## CI and validation evidence

- PR #86 SQLite safety foundation previously passed Python 3.11/3.13 Ruff, pytest/coverage and CrewAI checks. This is source CI evidence, not deployment or paper validation.
- PR #89 exact-head push run #1778 (`50799649682`) validated shared artifact-store close/reopen persistence in one process: 428 passed, 1 skipped, 93.97% coverage on Python 3.11 and 3.13; CrewAI passed. It is not multi-host or crash/power-loss recovery.
- PR #90 exact-head dependency migration run #1781 (`50809692977`) passed Python 3.11/3.13 and CrewAI; the httpx2 compatibility guard was added subsequently and included in the later 429-test run #1783.
- PR #91 initial run #1787 (`50831349668`) failed before pytest due Ruff I001 import ordering. Corrected in `6f70bcfb3a555812cee376add214b910411f42c4`; the corrected branch head is `6e191da3f5eab1a8b2061bf3b7812d675f61cf6b`. Push run #1790 (`50844508503`) completed all three jobs successfully. Actual warning-count reduction remains unverified because a before/after warning inventory has not been recorded.
- PR #92 Money Making Intelligence remains exploratory. Its description reports 6.4% CAGR against 12.7% Nifty buy-and-hold and acknowledges survivorship bias from applying today's Nifty constituents to prior years. It is not accepted as a demonstrated edge. Point-in-time constituents, delisted names, corporate actions/dividends, cost completeness, liquidity/lot constraints, parameter leakage and reproducibility require audit. The missing execution-state provider is restored in PR #93 but is not available on main until integration/merge decisions are made.
- PR #93 head `4ca95640898c54ad3e492172104c16df629feb6b` has exact-head pull-request workflow run #1833 (`50847228772`); Python 3.11, Python 3.13 and CrewAI jobs all succeeded. This is code/test CI only, not performance validation or paper trading.
- No PR has been merged. No broker orders have been sent. No live trading is enabled.

## GM-ISB-001 focused source-review findings

- Initial PR #93 audit found that `volume_window` was unused and direct API positional defaults differed from CLI defaults.
- Corrected in commits `914786f0f8c8be09725210df9094ce8556e783c0` and `b3622452b30a16f8edfd8ef2efc4765cec5bad76`: volume baseline now uses the configured prior-bar window; direct API profile defaults now match CLI (positional monthly+weekly; intraday/swing daily+weekly); explicit confirmation overrides are preserved; invalid window values are rejected.
- Added regression tests for profile defaults, explicit overrides, volume-window sensitivity and invalid window rejection. Exact-head CI for this correction is pending; do not claim the findings resolved until both Python versions and CrewAI checks pass.
- OHLCV volume is only a proxy, not institutional participant identification. Costs in the example file must be replaced by dated verified charges. Supplied timeframe bars must be timestamped at completed candle close; no synthetic tick feed is claimed.
- Planned risk 0.5% including estimated costs is not a guaranteed realized-loss cap; gaps and slippage may exceed it.

## Next sequence

1. Validate the GM-ISB-001 configuration correction at exact head: volume-window semantics, positional/swing/intraday defaults and explicit overrides.
2. Inspect actual PR #91 before/after pytest warning logs to quantify SQLite ResourceWarning reduction; do not suppress warnings wholesale.
3. Validate Research Guardian directional veto, provenance, freshness and conflict handling on exact current heads.
4. Integrate the durable execution-state snapshot provider with application startup/recovery and fail-closed semantics.
5. Validate mandatory human YES/NO, immutable audit trail, kill switch, margin/liquidity checks and idempotent proposal handling end-to-end.
6. Enforce market-data freshness, authorization and licensing contracts; distinguish delayed/public from licensed live/tick/order-book data.
7. Expand completed-bar-only setup/indicator contracts, no-lookahead, warm-up/null rules and instrument/timeframe profiles.
8. Run deterministic backtest, costs stress, walk-forward/OOS, robustness and Monte Carlo on representative point-in-time datasets.
9. Validate paper order/position/stop/kill-switch lifecycle using ₹20,00,000 simulated capital only.
10. Prepare exact Floot/Replit handoff only for runtime/UI/database/deployment tasks that cannot be completed in GitHub.

## Safety invariants

- ₹20,00,000 is simulated paper capital only.
- Planned risk ceiling: 0.5% per trade including estimated costs.
- Gaps, slippage, outages and rejected exits can exceed planned loss; no guaranteed maximum realized loss.
- Missing, stale or unauthorized data must fail closed.
- Every paper-trade proposal requires explicit human YES/NO.
- Independent Risk Guardian veto, kill switch, margin/liquidity checks and audit trail remain mandatory.
- No live order placement, broker credentials, account changes, paid subscriptions, billing changes, publishing or PR merge without separate explicit authorization.
- 500 is a staged logical-specialist target, not a claim that 500 agents are active or that 500 foundation models exist.


## GM-ISB-001 required-context isolation follow-up

- Source review found that signal alignment iterated every caller-supplied confirmation series, although construction only requires names in required_confirmations. An unrelated optional timeframe could therefore veto a setup or fail when its data was unavailable.
- Follow-up branch chatgpt/gm-isb-required-context-isolation-r19 limits the confirmation gate to explicitly required timeframe names and adds a regression using an unreadable optional series.
- This is a source/test change only. Exact-head Ruff, Python 3.11/3.13 pytest and CrewAI CI are pending; no performance or paper-trading validation is claimed.

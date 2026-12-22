# Akhand Arth Param AI — Engineering Build Status

Last updated: 2026-12-21

## Operating rule

ChatGPT/GitHub first. Floot is deferred until a requirement demonstrably needs its app runtime, UI, database, deployment or connected resources. Use Replit/Claude/Grok/Manus only for specific work that cannot be completed here or for independent review. Do not claim external review or execution without evidence.

## Current GitHub work

- Phase 1 foundation: draft PR #2; typed contracts, agent registry/orchestration boundary and deterministic planned-risk calculation.
- Phase 2 market microstructure: draft PR #5; market event contracts, deterministic replay and descriptive microstructure metrics.
- Phase 3 governed coordination: draft PR #6; independent-agent quorum, advisory-only findings, and explicit proposal approval state machine.
- SQLite execution safety foundation: draft PR #86; durable breaker/checkpoint state and atomic snapshot reader.

## Status by evidence level

| Capability | Status | Evidence / limitation |
|---|---|---|
| Typed agent/task/risk contracts | Implemented | PR #2 |
| Planned risk ceiling | Implemented | 0.5% max planned risk including estimated costs; not a realized-loss guarantee |
| Market event contracts | Implemented | PR #5 |
| Deterministic event replay | Implemented | PR #5 |
| Spread/depth/trade-intensity metrics | Implemented | PR #5; descriptive proxies only |
| Governed agent quorum | Implemented; CI status must be checked on exact head | PR #6 |
| Human YES/NO proposal lifecycle | Implemented; CI status must be checked on exact head | PR #6; approval does not place an order |
| External LLM provider integration | Not verified in this repository | Credentials and runtime connectivity not established |
| Live NSE/BSE/MCX feed entitlement | Not connected/verified | No live feed claim |
| Strategy runtime/backtest | Implemented | Walk-forward on real Nifty and Bank Nifty bars: no proven edge, see AUDIT_2026-12-19.md |
| Paper order lifecycle | Implemented | Approval hash, kill switch, SQLite state; paper only |
| 500 agents actively running | Not claimed | 500 is a staged logical-role target, not current runtime capacity |
| Durable SQLite breaker/checkpoint/snapshot | Implemented; exact-head CI passed | PR #86, commit e621842c27eee921cf16092a86597d6ff2098142 |
| SQLite integration/paper validation | Outstanding | PR #86 is unmerged; no end-to-end host integration or paper validation |

## CI and validation

- PR #86 exact-head Python CI run 50713326713 completed successfully on commit e621842c27eee921cf16092a86597d6ff2098142.
- Python 3.11: Ruff passed; pytest passed with 269 passed, 1 skipped; total coverage 93.93%, above the 90% gate.
- Python 3.13: Ruff passed; pytest passed with 269 passed, 1 skipped; total coverage 93.93%, above the 90% gate.
- CrewAI adapter job: 1 passed. This validates the adapter test only, not live provider connectivity.
- Non-blocking warnings remain: Starlette/httpx deprecation, CrewAI deprecations, and a ResourceWarning for an unclosed SQLite connection in an existing provider-gateway concurrency test. Track and fix the connection warning separately.
- PR #86 remains draft/open and unmerged. Its source changes are CI-tested, but not yet integration-tested with the full application host or paper-validated.
- PR #78 is still draft/open and stacked on `chatgpt/research-pipeline-host-api`; no workflow run was returned for its current head SHA at this check. Do not infer a passing status.
- No PR has been merged. No broker orders have been sent. No live trading is enabled.

## Next sequence

1. Integrate the durable SQLite safety-state provider with the application host and verify startup/restart recovery while preserving fail-closed behavior.
2. Fix the existing provider-gateway SQLite ResourceWarning and add a regression assertion that connections close on cancellation/error.
3. Revalidate PR #78's Risk Guardian freshness, direction conflict and idempotent handoff gates on an exact-head CI run.
4. Add provenance, freshness and conflict classification to agent findings.
5. Extend risk checks to market-data quality, instrument lot/tick, liquidity and execution-cost inputs.
6. Build setup/indicator contracts with completed-bar-only semantics and no look-ahead.
7. Add stop/target/time-exit calculations and cost-aware sizing.
8. Build deterministic historical replay/backtest, then walk-forward/OOS and robustness validation.
9. Build paper order/position/kill-switch lifecycle with human approval and audit.
10. Prepare an exact integration handoff list for Floot/Replit/other tools only after the ChatGPT/GitHub work is exhausted.

## Safety invariants

- ₹20,00,000 is simulated paper capital only.
- Planned risk ceiling: 0.5% per trade including estimated costs.
- Gaps, slippage, outages and rejected exits can exceed planned loss; no guaranteed maximum realized loss.
- Missing, stale or unauthorized data must fail closed.
- Every paper-trade proposal requires explicit human YES/NO.
- No live order placement, credentials, account changes, paid subscriptions, billing changes, publishing or PR merge without separate explicit authorization.

## SQLite safety-state implementation — 2026-12-21

- PR #86 adds `market_data_circuit_breaker.py`, `protective_checkpoint.py`, and `execution_state_snapshot.py`.
- Breaker and checkpoint writes use SQLite `BEGIN IMMEDIATE` and monotonic persisted versions.
- Snapshot reads both tables in one read transaction and fails closed when either row is absent or malformed.
- Tests retain the three original assertions and add concurrent multi-instance versioning, missing-state, mismatched-database and future-checkpoint cases.
- Earlier Run #1754 failed Ruff in both Python versions; four lint defects were corrected in subsequent commits.
- Exact-head Run #1762 (ID 50713326713) on PR #86 head e621842c27eee921cf16092a86597d6ff2098142 passed all jobs: Python 3.11, Python 3.13, and CrewAI.
- Both Python jobs passed Ruff and pytest: 269 passed, 1 skipped, 93.93% coverage. Skipped is not passed; preserve that distinction.
- Integration-tested and paper-validated status remain outstanding. PR #86 remains draft/open; no merge or live execution is authorized.


## GM-ISB-001 selective mainline integration — 2026-12-22

- A clean integration branch was created from main commit `834c564aa7eb2eef394357f808e52e5f7d4abe38`: `chatgpt/gm-isb-mainline-selective-port-2026-12-22`.
- Selectively porting GM-ISB strategy/backtest/tests/documentation/configuration from the existing PR #93 source branch. The three duplicate SQLite safety modules and their duplicate test are intentionally excluded; canonical mainline safety code remains untouched.
- Backtest extension adds configurable planned risk fraction (default 0.5%) and timezone-aware session/time-boundary exits.
- Strategy correction: higher-timeframe evaluation now reads only explicitly required confirmation series. Optional series cannot veto a signal or be accessed. Missing required series still fails closed at construction.
- Regression tests include configurable lower risk and intraday session close, alongside the GM-ISB strategy tests.
- Exact-head CI is pending. No local test execution is claimed. Integration on this clean branch is source-level only until CI passes.
- Paper validation, representative licensed-data OOS validation and profitability are outstanding.
- Safety: ₹20,00,000 simulated paper capital; planned risk capped at 0.5% including estimated costs, not a realized-loss guarantee; no live trading or broker order route; every eventual paper proposal still requires human YES/NO, independent Risk Guardian veto, kill switch and audit trail.


### GM-ISB-001 CI failure and coverage remediation — 2026-12-22

- Exact-head Push run #1907 (ID 51121890275) and PR run #1908 (ID 51121904614) checked out GM-ISB head `88dc5c4861243e04525a4811cc7fe3b6db28ff5d`.
- Ruff passed in Python 3.11 and 3.13; CrewAI adapter job passed in both workflows.
- Both Python pytest jobs executed 295 passed and 1 skipped, but failed the repository's 90% coverage gate: total coverage 89.13%. This is a real CI failure, not a flaky workflow.
- Coverage report identifies `src/akhand_arth/gm_isb.py` at 66% (59 statements missed), primarily config validation, helper branches and CLI paths. No coverage threshold was lowered and no tests were weakened.
- Added focused regression coverage in `tests/test_gm_isb.py` for numeric configuration validation, EMA/trend warm-up and direction, relative-strength branches, bounded completed-bar alignment, flat-market no-signal behavior, and CLI paper-backtest output.
- Test additions committed as `df7312541ae52daad82d5f49b0d9e53ffdc748bc`. Exact-head CI for this remediation commit is pending; do not claim the coverage gate is restored until both Python jobs pass.
- Python 3.13 logs also retain SQLite `ResourceWarning: unclosed database` messages from `tests/test_provider_gateway.py::test_gateway_concurrency_limit_is_bounded`. This is separately tracked and not masked.
- Safety remains unchanged: ₹20,00,000 simulated paper capital, planned per-trade risk <=0.5% including estimated costs, no live trading or broker orders, mandatory human YES/NO, independent risk veto and kill switch.

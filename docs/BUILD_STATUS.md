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


## Engineering reconciliation — 2026-12-25 19:51 IST

This section supersedes the older dated status above where the same PRs are concerned. All PRs remain draft/open and unmerged.

### Verified current checkpoints

- PR #113 strategy-registry CI repair: exact-head PR workflow `51781756742` completed successfully; Python 3.11, Python 3.13 and CrewAI jobs passed.
- PR #110 Guardian atomic nonce + PaperBroker integration: guarded API hardening head `40d535d92d1bc99021f3934f1384d4aa48edc0f9` passed Push run `51791224725` and PR run `51791124336`, all three jobs each.
- PR #110 latest additional end-to-end rollback regression commit: `ba649b9df7b6ab7612a4c4b7c6557fc9f5ce05da`; exact-head PR run `51799109673` and Push run `51799103938` were queued/in progress at this reconciliation. No pass claim for this latest head.
- PR #112 strategy evidence schema v2: exact-head Push run `51791124336` and PR run `51791124336` were previously reported for the schema commit; verify event/head association before treating this as final evidence. Strategy evidence uses composite identity to permit multiple candidates per run; registry remains open-ended.
- PR #114 Dhan read-only adapter: exact-head Push run `51784494247` and PR run `51784498954` completed with Python 3.11, Python 3.13 and CrewAI jobs successful. Provider packet does not expose an upstream sequence number; local receive ordinal is not proof of upstream continuity. No entitlement or live connection verified.
- PR #115 walk-forward leakage regression: earlier head `c09a9c64c6548f5b64e21a6b3ee939067586327b` PR run `51784619095` passed all three jobs. New purge/embargo implementation commits are `7da7965ceb5f2bad6f1dd60f36195b8eecb634bc`, `d7ddd9c80dc737edcddd14dd32d0e8a0209fa67d`, and `15ef97e757559762020752127aa4abc0c2e1a1a5`. Latest-head PR run `51799071782` and Push run `51799067110` were still running at last check; no pass claim for the latest head.

### New implementation increments

- Walk-forward accepts optional `purge_bars` and `embargo_bars`, defaulting to zero. It records training/test boundaries and rejects negative values or a purge that removes the training window. These are caller-selected bar-count controls, not automatic label-horizon detection or a complete combinatorial purged CV implementation.
- PaperBroker integration now has an explicit failure-injection regression: if paper-state persistence fails after nonce insertion, the transaction rolls back both nonce and order; retrying the same signed verdict can then succeed. Commit: `ba649b9df7b6ab7612a4c4b7c6557fc9f5ce05da`.
- PR #110 and #115 descriptions were updated with current commits, CI evidence and limitations.

### Outstanding

1. Recheck exact-head PR and Push CI for PR #110 commit `ba649b9` and PR #115 commit `15ef97e`; fix any failures and repeat.
2. Validate PaperBroker restart and audit consistency under transaction commit/rollback failure, including post-commit process interruption.
3. Clarify purge/embargo semantics against strategy-specific label/holding horizons; caller-provided bars are only a proxy.
4. Add multiple-testing/selection-bias correction and robustness/Monte Carlo evidence before any strategy promotion.
5. Verify Dhan entitlement only from account-owner-controlled evidence; no credentials requested or handled.
6. NSE archive ingestion and paper-forward validation remain outstanding; no archive arrival or live feed is assumed.

### Safety

₹20,00,000 simulated paper capital only; planned per-trade risk 0.5% including estimated costs, not a guarantee of realized maximum loss. Every entry requires human YES/NO and independent Risk Guardian allow verdict. Kill switch, margin/liquidity and fail-closed data checks remain mandatory. No live orders, deployment, credentials, paid subscriptions or PR merge without explicit authorization.


## 2026-12-26 — walk-forward fold boundary regression
- Commit `ff0b459fe7862139ea30ee44e8bb33b41e60f524` adds an all-fold regression for combined purge and embargo settings.
- The test checks each fold's training start/end indices, test end index, strict training-before-test separation, and the exact embargo gap between consecutive test windows.
- This is synthetic boundary-contract evidence only; it does not establish that caller-selected purge/embargo sizes cover a strategy's label horizon or that any strategy is profitable.
- Current exact head: `ff0b459fe7862139ea30ee44e8bb33b41e60f524`. Exact-head CI has not yet appeared; no pass claim.

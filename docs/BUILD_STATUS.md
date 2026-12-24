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


## Live evidence reconciliation — 2026-12-24 19:44 IST

This section supersedes older status statements above where later PR metadata or exact-head workflow evidence differs. It does not change runtime behavior.

### PR #76 — cost-aware sizing
- Current open PR metadata: Draft/open; branch `chatgpt/cost-aware-sizing-2026-12-20`; latest observed head `f2b14183458cd3acd12bc1e7088f8924aa6d5d18`.
- Push workflow run #2003 (ID `51583629400`): completed failure. The two Python test jobs failed during collection with `ModuleNotFoundError: akhand_arth.execution_state_snapshot`; Ruff passed; CrewAI passed.
- Pull-request workflow run #2004 (ID `51583634159`): completed success; Python 3.11, Python 3.13 and CrewAI jobs passed. This is merge-ref CI evidence and does not prove standalone branch buildability.
- Canonical `src/akhand_arth/execution_state_snapshot.py` exists on current main (blob `bd149940dd6dde3afb935c4a4141bd61dfd334f2`) but is absent from the PR #76 branch at the inspected ref. Do not duplicate the module or remove tests. Reconcile the branch dependency with the mainline canonical source, then require both Push and PR workflows to pass on the resulting exact head.
- PR description validation text is stale relative to these later runs; use run metadata above.

### Current work inventory
- PR #99: Draft/open; documentation reconciliation. Its description records earlier PR #91 and #97 evidence, but current exact-head CI must be checked independently.
- PR #98: Open, non-draft; governed registry for 500 logical specialist roles. This is a staged role registry, not 500 active agents or 500 distinct foundation models.
- PR #96: Draft/open selective GM-ISB mainline port. Its description records 307 passed, 1 skipped, 90.14% coverage on its earlier exact head and later green documentation CI; newest head still requires its own CI.
- PR #93/#94: Draft/open strategy implementation and required-confirmation isolation; research/backtest only, not profitability or paper validation.
- PR #78/#87/#89: Draft/open research pipeline hardening work; stacked dependencies remain and must not be treated as mainline integration.
- PR #91: Draft/open SQLite lifecycle work. Earlier exact-head CI passed 429 tests, 1 skipped, 93.97% coverage, but Python 3.13 reported 10 warnings including unclosed database ResourceWarnings. Connection closure on success, error and cancellation remains to be demonstrated.

### Evidence levels and next gates
- Implemented source, exact-head CI-tested, mainline integration-tested and paper-validated are separate statuses.
- No strategy is claimed profitable. Survivorship-free, representative licensed-data OOS/walk-forward validation remains outstanding.
- No live NSE/BSE/MCX feed entitlement or broker order integration is verified.
- Continue with the highest-priority foundation task: reconcile PR #76 dependency without duplication and obtain green Push + PR CI; independently investigate SQLite connection ownership and warning regression.

### Safety invariants
- ₹20,00,000 simulated paper capital only; planned per-trade risk ceiling 0.5% including estimated costs, not a realized-loss guarantee.
- Stale, missing or unauthorized market data must fail closed.
- Every paper proposal requires explicit human YES/NO, independent Risk Guardian veto, margin/liquidity checks, kill switch and immutable audit evidence.
- No live orders, credentials/account changes, paid subscriptions, billing changes, publishing, deployment or PR merge without separate explicit authorization.
- No SEBI or broker compliance approval is implied.


## Engineering checkpoint — 2026-12-24 21:43 IST

- Connected GitHub repository inspection confirms main HEAD remains `834c564aa7eb2eef394357f808e52e5f7d4abe38`; repository default branch is `main`.
- PR #76 remains Draft/open, unmerged, mergeable=true, head `f2b14183458cd3acd12bc1e7088f8924aa6d5d18`, base `main`. Push run #2003 (ID `51583629400`) failed in pytest on Python 3.11 and 3.13 after Ruff passed; the CrewAI job passed. PR merge-ref run #2004 (ID `51583634159`) passed all three jobs. Preserve this distinction.
- Main contains the canonical `src/akhand_arth/execution_state_snapshot.py` (blob `bd149940dd6dde3afb935c4a4141bd61dfd334f2`). It must not be duplicated or made optional to hide the standalone branch failure.
- PR #91 remains Draft/open, unmerged, head `6e191da3f5eab1a8b2061bf3b7812d675f61cf6b`, stacked on `chatgpt/starlette-httpx2-testclient-r17`; exact-head Push run #1791 (ID `50844524572`) passed. Its description documents deterministic SQLite task-queue connection closure; warning reduction and lifecycle regression remain to be independently confirmed.
- PR #78 remains Draft/open and stacked on PR #70; PR #87 remains Draft/open and stacked on #78. Their branch CI evidence is not mainline integration.
- PR #98 remains open, non-draft, mergeable=false; 1,136 commits and 288 changed files. Do not merge wholesale; extract a narrow registry slice only after dependency review.
- PR #101 remains Draft/open and unmerged. Its exact-head Push run #2010 (ID `51602418492`) and Pull Request run #2011 (ID `51602427077`) both passed Python 3.11, Python 3.13 and CrewAI jobs. Documentation CI only.
- A clean main-based port branch `chatgpt/cost-aware-sizing-mainline-port-2026-12-24` was created. The GitHub create-file connector returned HTTP 422 (`sha wasn't supplied`) before writing any source file; no runtime source change was committed. The connector limitation is recorded, and PR #76 was given a factual status comment (comment ID 8039114765).
- Next: use Git Data blob/tree/commit operations or a local authenticated Git workflow to port the four cost-sizing files onto the main-based branch, preserve the canonical SQLite test, then require exact-head Push and PR CI. Separately inspect PR #91 warning evidence. Do not lower coverage, remove tests, merge, or enable live execution.

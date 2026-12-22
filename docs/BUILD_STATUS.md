# Akhand Arth Param AI — Engineering Build Status

Last updated: 2026-12-23

## Operating rule

ChatGPT/GitHub first. Floot is deferred until a requirement demonstrably needs its app runtime, UI, database, deployment or connected resources. Use Replit/Claude/Grok/Manus only for specific work that cannot be completed here or for independent review. Do not claim external review or execution without evidence.

## Current GitHub work

- Phase 1 foundation: draft PR #2; typed contracts, agent registry/orchestration boundary and deterministic planned-risk calculation.
- Phase 2 market microstructure: draft PR #5; market event contracts, deterministic replay and descriptive microstructure metrics.
- Phase 3 governed coordination: draft PR #6; independent-agent quorum, advisory-only findings, and explicit proposal approval state machine.
- SQLite execution safety foundation: PR #86 source is CI-tested; integration and paper validation remain outstanding.
- GM-ISB-001 selective mainline integration: PR #96, draft/open; source and regression suite now pass exact-head CI.

## Status by evidence level

| Capability | Status | Evidence / limitation |
|---|---|---|
| Typed agent/task/risk contracts | Implemented | PR #2 |
| Planned risk ceiling | Implemented | 0.5% max planned risk including estimated costs; not a realized-loss guarantee |
| Market event contracts | Implemented | PR #5 |
| Deterministic event replay | Implemented | PR #5 |
| Spread/depth/trade-intensity metrics | Implemented | PR #5; descriptive proxies only |
| Governed agent quorum | Implemented; exact-head CI evidence must be checked per PR | PR #6 |
| Human YES/NO proposal lifecycle | Implemented; end-to-end lifecycle validation pending | PR #6; approval does not place an order |
| External LLM provider integration | Not verified | Credentials and runtime connectivity not established |
| Live NSE/BSE/MCX feed entitlement | Not connected/verified | No live feed claim |
| Strategy runtime/backtest | Implemented research baseline | Existing audit found no proven edge on tested Nifty/Bank Nifty data; see AUDIT_2026-12-19.md |
| Paper order lifecycle | Source implementation exists | Full host integration and paper validation outstanding |
| 500 agents actively running | Not claimed | 500 is a staged logical-role target, not current runtime capacity |
| Durable SQLite breaker/checkpoint/snapshot | Implemented; branch CI evidence exists | PR #86; integration/paper validation outstanding |
| GM-ISB-001 strategy/backtest | Implemented on clean main-based branch; exact-head CI passed | PR #96; no profitability or paper-validation claim |

## CI and validation

- PR #96 head bcc3de6879aaf7c4748b0651ead0dc1c2c222559 has exact-head Push run #1911 (ID 51133673621) and Pull Request run #1912 (ID 51133690928); both completed successfully.
- Both runs report successful Python 3.11 and Python 3.13 jobs. In each job, Ruff and the pytest command with the 90% coverage gate completed successfully. This confirms the coverage gate is now met; exact percentage and test counts were not available in the fetched job metadata and are not inferred.
- CrewAI adapter job passed in both runs; this validates the adapter test only, not live provider connectivity.
- Earlier exact-head runs #1907/#1908 failed at 89.13% coverage; the threshold was not lowered. Focused regression tests were added in tests/test_gm_isb.py.
- Python 3.13 SQLite ResourceWarnings from tests/test_provider_gateway.py::test_gateway_concurrency_limit_is_bounded remain a separate issue; successful CI does not mean warnings are resolved.
- PR #96 remains draft/open. CI success is branch evidence only, not mainline integration, paper validation, live-data validation or profitability.
- No PR has been merged. No broker orders have been sent. No live trading is enabled.

## GM-ISB-001 selective mainline integration

- Clean integration branch chatgpt/gm-isb-mainline-selective-port-2026-12-22 was created from main commit 834c564aa7eb2eef394357f808e52e5f7d4abe38.
- Strategy/backtest/tests/documentation/configuration were selectively ported from PR #93. Duplicate SQLite safety modules were excluded; canonical mainline safety code remains untouched.
- Backtest extension adds configurable planned risk fraction (default 0.5%) and timezone-aware session/time-boundary exits.
- Higher-timeframe evaluation reads only explicitly required confirmation series; optional series cannot veto or be accessed. Missing required series fails closed at construction.
- Initial exact-head CI #1907/#1908 failed the 90% coverage gate at 89.13%, despite Ruff and CrewAI passing and 295 tests passing/1 skipped in each Python job.
- Added focused tests for numeric config validation, EMA/trend warm-up and direction, relative-strength branches, bounded completed-bar alignment, flat-market no-signal and CLI paper-backtest output.
- Exact-head Push run #1911 (ID 51133673621) and PR run #1912 (ID 51133690928) on head bcc3de6879aaf7c4748b0651ead0dc1c2c222559 both completed successfully. Python 3.11, Python 3.13 and CrewAI jobs passed; both Python jobs passed Ruff and the 90% coverage-gated pytest command.
- Paper validation, representative licensed-data OOS validation and profitability remain outstanding.

## Next sequence

1. Fix the provider-gateway SQLite ResourceWarning with explicit connection lifecycle handling and cancellation/error regression tests.
2. Revalidate the provider-gateway warning fix on Python 3.11/3.13 without suppressing warnings.
3. Revalidate Research Guardian freshness, direction conflict and idempotent handoff gates on exact-head CI.
4. Add provenance, freshness and conflict classification to agent findings.
5. Verify independent Risk Guardian veto across the proposal lifecycle.
6. Verify mandatory human YES/NO, immutable audit records and replay protection end-to-end.
7. Extend risk checks to market-data quality, instrument lot/tick, liquidity and execution-cost inputs.
8. Build completed-bar-only setup/indicator contracts and per-instrument/timeframe profiles.
9. Validate stops/targets/time exits, deterministic backtest, walk-forward/OOS and robustness.
10. Validate paper order/position/kill-switch lifecycle using ₹20,00,000 simulated capital only.
11. Prepare exact handoff list for Floot/Replit/other tools only when a requirement cannot be completed in ChatGPT/GitHub.

## Safety invariants

- ₹20,00,000 is simulated paper capital only.
- Planned risk ceiling: 0.5% per trade including estimated costs.
- Gaps, slippage, outages and rejected exits can exceed planned loss; no guaranteed maximum realized loss.
- Missing, stale or unauthorized data must fail closed.
- Every paper-trade proposal requires explicit human YES/NO.
- Independent Risk Guardian veto, margin/liquidity checks, kill switch and audit trail remain mandatory.
- No live order placement, credentials, account changes, paid subscriptions, billing changes, publishing or PR merge without separate explicit authorization.
- Free/delayed/public data must not be represented as licensed live/tick/order-book data.


## GM-ISB finite-parameter hardening — 2026-12-23

- Source commit 918ac85ab6443365b339c60354e5f25ecd0b272b adds finite-number validation for capital, planned risk fraction, volume multiplier, ATR trailing multiplier and stop buffer. Negative stop buffer is rejected.
- Test commit 5ab0df1e7d3ab6d96a9ac350a70a349843fe94a3 adds parameterized NaN, infinity and negative-stop-buffer regressions.
- Motivation: comparison-only validation can allow NaN values through because ordered comparisons with NaN are false. The new validation fails closed before sizing or signal evaluation.
- These two commits are newer than the successful exact-head CI runs #1911/#1912 on bcc3de6879aaf7c4748b0651ead0dc1c2c222559. Validation for the new head is pending; do not claim these new tests passed until exact-head CI completes.
- Previous successful exact-head runs: Push #1911 (51133673621) and PR #1912 (51133690928), all three jobs successful, including both Python coverage-gated test jobs and CrewAI adapter.
- No PR merged; no live trading or broker orders.


## Exact-head validation refresh — 2026-12-23 01:46 IST

- PR #96 current head at inspection: `1bc8973242887850cc9aed672aaa38de92af7349` (branch `chatgpt/gm-isb-mainline-selective-port-2026-12-22`, base `main`, open/draft, mergeable; no merge performed).
- Exact-head Push run #1917 (ID 51147685943) completed successfully: Python 3.11, Python 3.13, and CrewAI jobs all passed. Both Python jobs completed Ruff and `pytest --cov=akhand_arth --cov-report=term-missing --cov-fail-under=90` successfully.
- Exact-head Pull Request run #1918 (ID 51147695543) completed successfully with the same three successful jobs and both Python coverage-gated test steps passing.
- Job metadata did not expose the exact test count or percentage; do not infer them. The successful coverage-gated pytest step proves the configured 90% minimum was met on this exact head.
- The finite-number/negative-stop-buffer regression tests are included in this validated head. This supersedes the prior ledger statement that validation for these commits was pending.
- CI is branch evidence only. GM-ISB remains unmerged, not paper-validated, and has no profitability claim.
- PR #78 (Research Guardian hardening) remains open/draft and stacked on PR #70's host branch; its current head has no pull_request workflow run returned. Its push-run history includes a failed run #1765, so do not mark the current PR head CI-verified without a matching successful exact-head run.
- Outstanding: diagnose provider-gateway/SQLite ResourceWarning from the actual warning traceback before changing code; verify Research Guardian hardening; complete end-to-end proposal/Risk Guardian integration; paper and licensed-data OOS validation.


## Exact-head CI refresh — 2026-12-23 02:47 IST

- Verified PR #96 branch head `add07b3beeb05366da050aae026d51bb5a9406e4` from the actual Actions checkout logs for Push run #1919 (ID 51159519088) and Pull Request run #1920 (ID 51159530858).
- Both runs completed successfully with all three jobs successful: Python 3.11, Python 3.13, and CrewAI adapter.
- Python 3.11 in both runs: Ruff PASS; pytest PASS; 307 passed, 1 skipped; total coverage 90.14%; 1 warning.
- Python 3.13 in both runs: Ruff PASS; pytest PASS; 307 passed, 1 skipped; total coverage 90.14%; 6 warnings.
- CrewAI adapter in both runs: 1 passed; 12 dependency deprecation warnings.
- The 90% coverage gate is met on this exact head. The finite-number/negative-stop-buffer regression tests are included.
- Python 3.13 ResourceWarnings for unclosed SQLite connections remain. The logs identify the warning class but do not yet establish a single owning connection or complete allocation traceback; do not suppress or patch speculatively.
- CI is branch evidence only. PR #96 remains open/draft and unmerged; paper validation, representative licensed-data OOS validation and profitability remain outstanding.
- Research Guardian PR #87 remains stacked and must be revalidated at its current exact head before integration.


## Exact-head CI refresh — 2026-12-23 03:51 IST

- Rechecked the latest PR #96 branch checkpoint 8de9384dba120d7b8651e058cf77e9ecfdf3bc8e against GitHub Actions by commit SHA.
- Push run #1921 (ID 51172298315) completed successfully; all three jobs passed: Python 3.11, Python 3.13, and CrewAI adapter.
- Pull Request run #1922 (ID 51172311322) completed successfully; all three jobs passed: Python 3.11, Python 3.13, and CrewAI adapter.
- Both Python jobs completed Ruff and the pytest command with the configured 90% coverage gate. The run/job metadata fetched in this check does not expose exact test counts or coverage percentages; no values are inferred.
- This resolves the prior pending-CI note for documentation commit 8de9384...; it does not add new runtime validation beyond the already validated GM-ISB source head.
- PR #96 remains open/draft and unmerged. Paper validation, licensed-data OOS validation and profitability remain outstanding.
- PR #78 and #87 remain stacked research-hardening work; their current exact-head state must be checked independently before integration.
- No live trading, broker orders, publishing, paid subscriptions or credential/account changes were performed.


## Exact-head CI refresh — 2026-12-23 04:50 IST

- Rechecked open PRs and the GM-ISB integration branch through the connected GitHub repository.
- PR #96 remains open and draft. Branch `chatgpt/gm-isb-mainline-selective-port-2026-12-22` compares to `main` as 17 commits ahead and 0 behind; seven changed paths remain in scope. No merge was performed.
- Exact-head Push run #1923 (ID 51185335409) for commit `4cacf200000d487793dce8ece629281e58b6c2e9` completed successfully. Jobs: Python 3.11 PASS, Python 3.13 PASS, CrewAI adapter PASS. Both Python jobs completed Ruff and the pytest command with the configured 90% coverage gate.
- Exact-head Pull Request run #1924 (ID 51185343756) for the same commit completed successfully. Python 3.11, Python 3.13 and CrewAI jobs all PASS; both Python jobs completed Ruff and the 90% coverage-gated pytest command.
- The job metadata fetched for these runs did not expose exact test counts, exact coverage percentage, or warning totals. Do not infer them. The successful pytest step establishes only that the configured 90% minimum was met.
- These runs validate the branch checkpoint, not mainline integration, paper execution, licensed live-data behavior, or strategy profitability.
- PR #91 still documents a targeted SQLite connection-close change; its current exact-head validation and warning reduction must be checked from its own Actions run before integration. Do not infer warning resolution from PR #96 CI.
- Research Guardian PR #78/#87 remains separate stacked work; exact-head validation and clean mainline integration are outstanding.
- Safety remains unchanged: ₹20,00,000 simulated paper capital only; planned risk ceiling 0.5% including estimated costs; fail closed on stale/missing/unauthorized data; explicit human YES/NO, independent Risk Guardian veto, kill switch and audit trail mandatory; no live orders or broker execution.

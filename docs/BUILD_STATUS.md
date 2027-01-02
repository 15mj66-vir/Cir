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


## Paper close persistence failure recovery — 2026-12-26

- PR #110 latest pre-change head: `ba649b9df7b6ab7612a4c4b7c6557fc9f5ce05da`. Earlier Push runs #2274 and #2270 and PR run #2271 passed on earlier commits; those results do not establish CI for the latest head.
- Added a regression test proving that a failed durable save during manual close must not remove the in-memory position or advance realized P&L.
- Updated `PaperBroker._close` to restore the position and prior realized P&L when the closing state snapshot cannot be persisted. If a partial entry cancellation already persisted, the position remains open and the entry remains cancelled: fail-closed, not a completed exit.
- Commits: `f0d0505a5684547b4fd016aa4b4197a2764076a3` (test), `d797c77d32cb8f74715e988f7f67e0ae95da0305` (explicit limits in test), `7122733e5fa7d23d6cc2db6c7ae7d7942a515e05` (fix).
- Latest source blob verified: `e3cfeb6165ab4ebf26ea2994d55ad4ed15b71881`.
- Exact-head CI for the new commits is pending; do not claim tests passed.
- Next: add durable lifecycle event outbox coverage for fill/cancel/close and crash-recovery semantics; inspect audit sink failure handling separately.


## Risk Guardian / PaperBroker CI repair — 2026-12-26 12:45 IST

- Exact head `e7d2a1878ad4b8d9ceb63472967705716f65a947` failed Push run 51907655989 and PR run 51907660960.
- Ruff passed on Python 3.11 and 3.13; CrewAI passed. Both Python pytest jobs failed at setup because `test_close_persistence_failure_preserves_in_memory_position_and_pnl` requested a nonexistent `limits` fixture (tests/test_paper.py:358).
- Removed the undefined fixture parameter; the test constructs explicit `PortfolioLimits` locally, matching the existing test module's fixture conventions.
- Correction commit: `0fa942f4ea00407eb92bcf6ff30a4962cecd25b2`; file blob verified: `0ce746e3b292692edbcf9355cc5d6aed13fb7e5b`.

- Correction verified: exact latest head `57a6e2b9f110fad13fc57e9500435827bfa76e12`; Push run 51914241922 and PR run 51914246421 both completed successfully. Python 3.11 and 3.13 Ruff + coverage-gated pytest jobs passed; CrewAI job passed. The original fixture setup error is resolved on this exact head.
- Remaining PaperBroker limitation: fill, cancel, stop movement, kill/resume and reconciliation still persist snapshots through separate mutations; durable lifecycle event outbox coverage and failure rollback/recovery remain required. JSONL audit and SQLite are not a single atomic store.
- Next: inspect corrected exact-head CI; then add fill/cancel lifecycle failure recovery with transaction-bound state persistence and durable event intent.

## Paper fill persistence rollback — 2026-12-26 12:45 IST

- Added rollback protection around the in-memory fill mutation in `PaperBroker.on_quote`: if the durable snapshot save fails, restore prior order filled quantity, average, state and prior position (or remove the newly created position).
- Source commit: `ca82b26cdd2d3c3a2d97b6e29bc8150b783a1055`; source blob verified: `e90baa3432c7b9386be1ddbaeac15dc01cfbf7d6`.
- Regression test commit: `65662aecef9591f13d80f7504ed3224a4dbd7e5c`; test blob verified: `25542cf3b60fdd19af10cd49c3850fa24f6cef27`.
- CI for this new source/test head is pending. No tests are claimed passed.
- Limitation: fill state rollback is in-memory compensation around the existing SQLite snapshot write, not yet an immutable lifecycle event outbox. Crash recovery between state persistence and JSONL audit remains a separate protocol gap.


## Walk-forward input contract hardening — 2026-12-27 16:45 IST
- Corrected main-based branch: `chatgpt/walk-forward-input-validation-main-2026-12-27`, parent `c3be25191128c9ba0010236bf3401f06fdd0c7f2`.
- Hardened `walk_forward()` to reject booleans/non-integers/non-positive values for train, test and min_trades; reject empty/string grids and non-mapping grid entries before model selection.
- Added parameterized regression coverage for each invalid input class.
- Local tests were not run through the GitHub connector. Exact-head Push/PR CI is required; no pass is claimed.
- This validates input contracts only; it does not establish profitability or cure external-data leakage. No execution or risk policy changed.
- Next: exact-head CI, then inspect fold-boundary/embargo semantics for overlapping holding periods.


## Walk-forward parameter-name contract — 2026-12-27 17:44 IST
- Extended the existing main-based PR #174 branch; no duplicate branch/PR created.
- `walk_forward()` now rejects empty or non-string parameter names before calling the strategy factory, avoiding late `**kwargs` TypeErrors and malformed candidate definitions.
- Added two parameterized regression cases: integer key and empty-string key.
- Source commit: `fc6eee82eb2b95c9e239d45f87019fdab50dfb7f`; source blob: `1098021e7513c174bd127dd811ad1f270d453dcb`.
- Test commit: `88e8901c7dd272dee75768784703e42d8813f428`; test blob: `f7b88657a48d857c76258444cc1f1c5e4a6e03e5`.
- Earlier head `6b863caaed51be67d4e4379bb6c074fa67e8706b` passed Push run 52100484844 and PR run 52100496003 (Python 3.11, Python 3.13, CrewAI all successful). New commits require fresh exact-head CI; no pass claimed.
- Limitation: parameter contract validation does not establish strategy edge, remove all temporal leakage, or validate real-market performance.
- Next: verify fresh CI; add explicit fold boundary invariants and purge/embargo support only with tests that model holding-period overlap.


## Walk-forward embargo gap — 2026-12-27 18:51 IST
- Extended existing main-based PR #174; no duplicate branch or PR.
- Added optional non-negative integer `embargo` (default 0). Each fold ends its training slice `embargo` bars before test start and records train/test boundaries plus embargo count.
- Added negative, boolean and fractional embargo rejection tests, plus a 20-bar boundary regression.
- This configurable temporal gap is not automatic purge of overlapping trade labels. The caller must select an embargo at least as large as the maximum label/holding horizon; no claim of complete leakage elimination.
- Prior exact-head CI on `22e1c01af9db60b81c50089d377035100c51a838`: Push `52106947584` and PR `52106953340` both successful across Python 3.11, Python 3.13 and CrewAI. New commit requires fresh exact-head CI.
- Next: verify new CI and design trade-horizon-aware purge semantics.


## Walk-forward embargo CI repair — 2026-12-27 18:51 IST
- Exact head `7f690c2189478eec1ec104b9aef3663d1e31c3a3` failed Push `52115005695` and PR `52115011675` in the new boundary test on Python 3.11/3.13. Ruff and CrewAI passed.
- Log diagnosis: with train=600 and embargo=20, first fold begins at bar 620, training ends at bar 599, and the 600-bar training slice correctly starts at bar 0. The test incorrectly expected bar 20.
- Corrected only the assertion to `bars[0].time`; implementation boundary remains train_start=begin-embargo-train.
- Exact-head CI for the correction is pending; no pass claim.
- Python 3.13 also reports pre-existing ResourceWarnings in `test_provider_timeout_is_bounded` for unclosed SQLite connections. Track separately under Issue #100; this did not cause this run's failure.
- Next: verify correction CI, then design trade-horizon-aware purge semantics.

## Walk-forward fold isolation regression — 2026-12-27 19:42 IST
- Extended existing main-based Draft PR #174; no duplicate branch or PR.
- Added a deterministic regression proving that changing market bars after the first test fold does not alter that first fold's selected parameters, training score, trade count or test score.
- This is a point-in-time fold-isolation check for later data; it does not prove that a caller-supplied strategy factory or external features are themselves leakage-free.
- Test commit: `e3089a2e466c66d143842ee1a71f4145db0f6d2e`; test blob: `0e6b64876986f5f02f5541749ec2e2f068c10dde`.
- Prior head `fcb834df3b37348569e5f3d0d69b3a271daa3753`: Push run `52115156324` and PR run `52115159025` both completed successfully; Python 3.11, Python 3.13 and CrewAI jobs passed. The new regression requires fresh exact-head CI; no pass claimed.
- Next: verify new CI, then implement/validate holding-period-aware purge semantics with explicit label horizon; keep strategy results research-only until untouched OOS and paper-forward evidence.

- Follow-up test-boundary review: the first isolation fixture initially altered bars from index 900, which overlapped the first test fold ending at index 919. Corrected the mutation boundary to index 920 so only later folds are changed. This avoids a false claim that the altered data is outside the first fold.
- Boundary correction commit: `7e193e0fcefcdc115cea767d3b79f844d3b185c4`; test blob `d52bf3d5531cd08db9afe2633cddc2846c5e1767`.
- Exact-head CI for `bb57916d00f9b3fdbb1dcb311798c0859af2efd2` had not appeared at the time of inspection; correction head also requires fresh CI. No pass claimed.


## Walk-forward label-horizon purge — 2026-12-27 20:44 IST
- Extended the existing main-based Draft PR #174; no duplicate branch or PR.
- Added optional non-negative integer `label_horizon` (default 0). The final `label_horizon` bars before each test fold are excluded from parameter-selection training data, separately from the configured pre-test embargo gap.
- Fold evidence records `purged_label_bars`; first-fold test now checks train bars 0–599, a 10-bar purged label horizon, a 20-bar embargo and test start at bar 630.
- Added invalid horizon regression cases for negative, boolean and fractional values.
- Source commit: `57d71665b016a322f503394a964bfa7da70f9f58`; source blob: `92b440303c426b2c9e099650a26c4b33ab82bbdb`.
- Test commit: `f70df130257b890e49eaf41aecfd289f8f5d638a`; test blob: `3413cec29b892b832aa24c8797f31b8a23bc4b96`.
- This is caller-configured label-horizon purging for the historical training window, not automatic inference of every strategy's maximum holding period. Caller must supply a horizon consistent with label construction. It does not address future-side training samples (this expanding-window implementation only trains on prior data), external feature/factory leakage, survivorship bias or data licensing.
- Exact-head CI for the new commits is pending; no pass is claimed. No profitability or real-market performance claim.
- Next: verify CI, then add a fold-level assertion that no training label interval overlaps the test start under the declared horizon; inspect the current Risk Guardian/outbox exact-head CI and mainline dependency status.


## Walk-forward minimum dataset contract — 2026-12-27 21:48 IST

- Extended existing main-based Draft PR #174; no duplicate branch or PR.
- Added a fail-fast check requiring enough bars for at least one complete training/test fold after declared embargo and label-horizon gaps. Previously insufficient input could silently return an empty fold list.
- Added regression cases for inputs ending before the first eligible test window and the minimum boundary.
- Source commit: a9c2e03201fd0734bf09a7a9e37c5f932e14d715; blob: dd4601cb872c90395ddea45f3356fde01834a5ff.
- Test commit: dfce3dba99e9f4209d2838fccf23c33e6e3389ae; blob: f00b42ccbc7c973be8189649ac254395c8346be9.
- Previous exact-head b7ce1041f66ef4092f4c6d26f2c207821b3d8793 Push run 52128537624 and PR run 52128541712 completed successfully across Python 3.11, Python 3.13 and CrewAI. New commits require fresh exact-head CI; no pass claimed.
- Limitation: this guard proves only that a fold can be formed; it does not establish statistical adequacy, profitability, automatic holding-period inference or external-feature leakage control.
- Next: verify exact-head CI; inspect PR #118/#125 dependencies and only then make a fresh-main dependency-complete audit outbox/kill-latch integration.


## Walk-forward complete first-test-window guard — 2026-12-27 22:45 IST
- Found a boundary mismatch: the minimum-data guard required only two bars after the first test start, although its error and contract said a complete test window was required.
- Tightened the guard to require `train + embargo + label_horizon + test` bars for the first full test window.
- Added a 109-bar rejection and exact 110-bar acceptance regression for train=60, embargo=20, label_horizon=10, test=20.
- Source commit: `a27984b1213f2f33d5d42f4a210fa782240643b6`; source blob verified: `9c9ef37718d7cbaccddc9925f9d04343d527ffc6`.
- Test commit: `346cf3e4eca3a55f793de759fecc8f0a174ddf61`; test blob verified: `c954bf82aa029f1e6a4e52fd9d61a23424e0fc21`.
- Exact-head CI for the new head is pending/not yet checked; no pass is claimed.
- Limitation: a complete first fold does not guarantee every final fold is full-sized; the final fold may still be shorter when remaining bars are fewer than `test`. Caller-supplied label horizon remains an assumption and this does not establish profitability or remove external feature leakage.
- Next: verify exact-head CI, then assess whether partial final folds should be explicitly flagged or excluded.

- CI diagnosis on head `084bce31b8674e3e130f8ba3dfbe0e068d64c151`: Push `52143610754` and PR `52143619852` failed only because the new exact-boundary fixture omitted its intended `embargo=20, label_horizon=10` arguments; it therefore correctly produced three folds instead of the fixture's expected one. Ruff and CrewAI passed; pytest reported 1 failed, 334 passed, 1 skipped and 90.24% coverage on both Python versions.
- Corrected the fixture arguments only; source guard unchanged. Test commit: `d867de9ad6ed8fde0e854ff3187ce4059090e9e6`; test blob verified: `e442424dd3a12a2dd54dfaa08162ee42a7818e23`.
- New exact-head CI required; no pass claim.


## 2026-12-27 23:46 IST — scheduled engineering checkpoint

- Walk-forward branch head before this checkpoint: `253d0e0fddbee5432d316043c321d461f21c1944`.
- Added explicit per-fold `test_bars` and `test_window_complete` metadata so a trailing partial out-of-sample window cannot be mistaken for a full configured test window.
- Added `test_walk_forward_marks_partial_final_test_window` covering 20/20/20/5 bars and complete/partial flags.
- Source commit: `29726edac093156008a4be865bcbdea52b811f22`.
- Regression-test commit: `66b1d6eb3c39aa7d5dadb4f8759cea3dfc5ae899`.
- Exact-head CI for the new commits is pending/not yet observed; no pass is claimed. Recheck push and pull_request runs for the final ledger commit.
- Prior exact-head CI: #113 head `a6616de998a49c3d6faa2320effe64da492aa1d6` push `52006740933` and PR `52006675748` successful; #114 head `39ddd636dcbdd98b8eac356092f32630e317931a` push `52143838594` and PR `52143843026` successful; #174 prior head `253d0e0fddbee5432d316043c321d461f21c1944` push `52143744602` and PR `52143750557` successful.
- Next: verify this checkpoint's exact-head CI, then inspect the full #118/#125 dependency closure and selectively port required audit/kill-latch changes onto a fresh current-main branch. Do not merge or enable live execution.


## Walk-forward purge and future-data isolation — 2026-12-31 20:48 IST

- Extended the existing main-based Draft PR #174; no duplicate branch or PR.
- Strengthened the first-fold future-data isolation regression to run with both `label_horizon=10` and `embargo=20`, then assert the training end and both exclusion counts explicitly.
- The fixture changes only bars after the first test fold, so the first fold's selected parameters and evidence must remain unchanged under the declared purge/embargo contract.
- Test commit: `8973da478c8c878bbfed40cf6dcefdfc924d741c`; test blob: `e9698dc31e55da8eb9195a7a75c741f0bc747aed`.
- Exact-head CI for this new commit is pending; no pass claim. The preceding head `054ddcb3362e440552387e546f8069e9dc9ccafe` had Push run `52151151771` and PR run `52151156856` completed successfully.
- Limitation: caller-supplied label horizon remains an assumption; this test does not prove strategy-factory/external-feature leakage freedom, statistical edge or profitability.
- Next: verify exact-head CI; then inspect Dhan fresh-main branch dependency closure and PaperBroker kill-latch integration.


## Walk-forward CI failure and timestamp-preserving fixture repair — 2026-12-31 20:48 IST

- Exact-head PR workflow `52989419400` failed in Python 3.11 and 3.13 at `test_walk_forward_first_fold_is_independent_of_later_market_data`; Ruff and CrewAI passed, coverage remained 90.24%.
- Root cause: the altered synthetic suffix restarted timestamps at the beginning of its own generated series. The test compared folds with different timestamp axes, so fold end/trade evidence differed despite unchanged first-fold inputs. This was a test-fixture defect, not a discovered strategy implementation failure.
- Corrected the fixture to preserve original timestamps for every altered suffix bar while changing only synthetic market values after index 919.
- Test correction commit: `bce582e990448b6a2d1cdea42a7d226bce8198d5`; test blob: `8fdd8e84de8aadbf080146a8513fbbcb61de265f`.
- New exact-head CI is required; no pass claim. Prior failed PR run: `52989419400`; Push run `52989416337` was still in progress at inspection.
- Next: inspect corrected exact-head Push and PR CI; repair further failures from logs. This remains a first-fold isolation check under caller-declared label horizon and embargo, not proof of external feature leakage freedom or profitability.


## Walk-forward first-fold isolation boundary repair — 2026-12-31 22:49 IST

- Re-inspected exact-head CI for `3bcdd3ba9f82e0aa8a361b6d4c8c77cda1157f99`: Push `52989606791` and PR `52989614175` both failed in Python 3.11 and 3.13 at `test_walk_forward_first_fold_is_independent_of_later_market_data`; Ruff and CrewAI passed.
- Logs showed first-fold test evidence changed (9 vs 10 trades and different test expectancy). The test fold spans bars 630–929, but the fixture changed bars starting at index 920. The previous timestamp-preserving correction still modified the final 10 bars of the first test fold; this was a genuine test-boundary defect, not evidence of source-code leakage.
- Corrected the fixture to preserve bars 0–929 and mutate only indices 930 onward, preserving timestamps. No production source behavior changed.
- Test commit: `195470fd97ad4e1c9a453031408824e72695db7f`; test blob: `bc90f979e7c137771fe9c8e3d0622dc28f1b47d3`.
- Exact-head Push and PR CI must be checked for this commit; no pass claim until both complete.
- Next: inspect exact-head CI, then continue independent Risk Guardian/PaperBroker recovery and Dhan fresh-main dependency audits.


## Walk-forward timestamp ordering — 2027-01-02
- `walk_forward()` now rejects duplicate or descending bar timestamps and rejects mutually incomparable timestamps before constructing training/test windows.
- Added regressions for duplicate timestamps, descending adjacent timestamps and aware/naive timestamp comparison.
- Source commit: e462646b8db092dcafe481a31e2a8f576ae41e53; source blob: b517f2b04e0b936dfb51c5b64d29391837ad08a7.
- Test commit: 8db3ae3c752d7bd78ff24667c20d98f74e372957; test blob: 5356fd01b9e4591b0d3779c2bd60bad60a38f253.
- Exact-head CI must be checked on the final branch head; no pass claim is made until both Push and Pull Request workflows complete.
- This validates chronological input ordering only; it does not establish point-in-time constituent coverage, exchange-calendar correctness, provider data authenticity, or profitable out-of-sample performance.
- Strategy discovery remains open-ended with no fixed count ceiling; paper-only and human approval/risk controls remain unchanged.


## Walk-forward Ruff repair — 2027-01-02
- Exact-head Push run `53265077010` failed on Python 3.13 Ruff B905 because the adjacent-bar `zip()` omitted an explicit `strict` argument; pytest was skipped in that job.
- Updated the timestamp-order check to `zip(bars, bars[1:], strict=False)`, matching the intentionally offset adjacent sequences.
- Fix commit: d24e3fd8ab929f7088597e3c0fcd0e402d998e46; source blob: 0e5f0d785634a965fff04e879b5351dc978ccc45.
- Recheck both Push and Pull Request CI on the new final head; no pass claim until all required jobs succeed.

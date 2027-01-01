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


## Engineering checkpoint — 2026-12-26 01:48 IST

- PR #113 exact head `88ada885c0de5530e3e106508e211ccb07268103`: Push run `51781751385` and PR run `51781756742` passed.
- PR #121 exact head `865874d24fba24b9f5b5bf45513372a322c20f8c`: Push run `51835699523` and PR run `51835705076` passed all three jobs.
- PR #119 multiple-testing Ruff correction ported to its original research branch at `235c040dda2043438f1c7a7b9b6a69e063660ab1`; Push run `51842787229` passed Python 3.11, Python 3.13 and CrewAI. No PR-event run returned for that head.
- PR #120 was closed without merging after its exact Ruff correction was ported into PR #119, avoiding duplicate review.
- PR #118 integrates PaperBroker submission state, optional Guardian nonce consumption and a stable audit-outbox intent in one shared SQLite transaction. The hash-chained AuditLog uses event-ID deduplication for append-before-ack retries.
- PR #118 integrated head `cfd5dfe2fa1a69c262cf724cb9fb1e95c74ea79e`: Push run `51842873877` passed Python 3.11, Python 3.13 and CrewAI. No PR-event run returned for this head.
- PR #118 scope remains submission-only. Fill, cancel, stop movement, close, kill and reconciliation events still use direct AuditLog; JSONL partial-write recovery and full audit reconstruction remain outstanding.
- PR #91 exact head `6e191da3f5eab1a8b2061bf3b7812d675f61cf6b`: Push run `50844524572` passed. It remains stacked on PR #90, not main; the queue module is absent from main, so no speculative mainline port was created.
- No PR was merged. No live broker order, credential change, paid subscription or production deployment occurred.

### Next tasks

1. Extend the transactional outbox to fill/cancel/close/kill/reconciliation mutations, preserving same-transaction event intent.
2. Add a durable worker lifecycle and explicit recovery handling for partial JSONL writes; retain fail-closed audit verification.
3. Integrate strategy evidence provenance and candidate-universe snapshots with multiple-testing correction and purged/embargoed walk-forward validation.
4. Continue Dhan read-only entitlement/freshness/local sequence checks without claiming upstream sequence continuity.


## 2026-12-26 audit acknowledgement and Dhan dispatch retry checkpoint

- PR #118 commits `74ddbc61c54b5862c102e1195363ed11885e99d9` and `a19f281cc627499a1ed349ec0eae4aa58caaf650` require an event to have been claimed before acknowledgement and test that an unclaimed event remains pending.
- Exact-head Push run `51849917842` for `a19f281cc627499a1ed349ec0eae4aa58caaf650` is in progress. No PR-event run was returned at inspection.
- Limitation: outbox acknowledgements are not yet fenced with unique lease tokens; stale-worker acknowledgement after expiry/reclaim remains a follow-up.
- PR #117 commits `e892621213c2c5bdffcaecc5ec88d2b0874cd944` and `b55cb8a269e801e671d7211b7cb80b6c945f9bf7` prevent local sequence checkpoint advancement after a partial subscriber dispatch failure and add a same-sequence retry regression.
- Exact-head Push run `51849959890` for `b55cb8a269e801e671d7211b7cb80b6c945f9bf7` is in progress. No PR-event run was returned at inspection.
- Dhan upstream continuity remains unproven: the adapter's local checkpoint is not a provider-issued sequence guarantee. Dhan's support article says WebSocket delivery is event-based snapshots on a second-by-second basis, while available v2 documentation text describes the feed as tick-by-tick; verify the current provider contract and entitlement before making any granularity claim.
- Next: introduce lease-token fencing for outbox claims; then extend durable event capture to fill/cancel/stop/close/kill/reconcile only with state-and-event atomicity tests. For Dhan, verify documented sequence semantics and ensure subscriber retry does not falsely imply upstream continuity.

## 2026-12-26 lease-fencing CI repair checkpoint

- PR #118 lease-fencing head `5167c4a7ecea32c719246215ca8e1a69863a2c44` failed exact-head Push run `51856693333`: Python 3.11 and 3.13 each had three audit-outbox test failures because assertions/calls still reflected the pre-token API. CrewAI passed. Corrected expected claim payloads and supplied the required lease token in duplicate/unclaimed acknowledgement tests in commit `351474306b28cf9aa7b8fdef4e83a7a55bc27fef`. Its Push run `51862559788` is in progress; no PR-event run returned. Do not claim success yet.
- PR #117 reconnect-checkpoint head `9e1cdf2c20345a40a28aac4ee4bc6fe1c970a85d` failed Ruff E501 on Python 3.11 and 3.13 at the long initial-checkpoint validation error; pytest was skipped, CrewAI passed. Wrapped the message in commit `37083510f34988be1b4d5d499fd2146933120c8b`. Push run `51862574217` is queued; no PR-event run returned.
- The Dhan checkpoint is host-supplied local state only. It does not establish provider upstream continuity and is restart-safe only when the host persists and restores it.
- Next: re-check both exact-head workflows, inspect any remaining failed jobs, and continue PaperBroker fill/cancel/close/kill/reconciliation outbox integration with same-transaction state/event tests.


## 2026-12-26 07:48 IST — audit lease and Dhan CI reconciliation

- PR #113 exact head `88ada885c0de5530e3e106508e211ccb07268103`: PR workflow `51781756742` completed successfully; Python 3.11, Python 3.13 and CrewAI jobs passed.
- PR #112 strategy registry correction `6ba99e290a73f916a86ebf8a70ee22844c25a5b2`: Push run `51876723978` and PR run `51876729564` completed successfully; all three jobs passed on both workflows.
- PR #118 outbox head `c33022f8ee7fdee6104f2bfde09a0d95d034b023`: Push run `51876761543` failed one lease-fencing regression on Python 3.11 and 3.13. The test reclaimed a lease using a frozen timestamp but acknowledged the current lease using the real clock, making the test itself expire the reclaimed lease. Fixed by passing the same deterministic `now + 7s` to the final acknowledgement in commit `f137c7928eb6ff1e3493aa9a302c61332339aece`. Updated test blob verified as `5892c0b06b68252f3d6d1c9e130a324f6f55c251`. New exact-head CI was not yet returned at this checkpoint.
- PR #117 Dhan checkpoint head `9e1cdf2c20345a40a28aac4ee4bc6fe1c970a85d`: Push run `51856665552` failed Ruff E501 in `dhan_stream.py:58`; pytest was skipped. Wrapped the validation message in commit `75b4c980c19373d6010f6aa14a966f2abaec0443`; updated source blob `eceaaf72b13dcf5a4767323a8d3307df96c85e99`. No exact-head workflow had appeared yet.
- PR #118 corrected head has a new Push run `51883018157` in progress. No PR-event run was returned. Do not claim CI passed.
- Dhan local checkpoint remains host-supplied state, not a provider-issued sequence guarantee; durable host persistence and live entitlement remain unverified.
- Outbox submission path is transactional with Guardian nonce and PaperBroker state; full fill/cancel/close/kill/reconciliation event integration and JSONL partial-write recovery remain outstanding.

### Next tasks
1. Verify exact-head CI for commits `f137c792` and `75b4c980`; inspect and repair any remaining failure.
2. Add a restart/reopen test proving an expired outbox lease can be reclaimed and only the new token can acknowledge it.
3. Extend PaperBroker lifecycle mutations with same-transaction audit intent and failure-injection tests.
4. Continue strategy evidence-universe provenance and leakage-aware validation; no catalogue count ceiling.

## 2026-12-26 — PaperBroker lifecycle outbox expansion

- PR #118 exact head before this increment: `ef32dddebadfa958a7e2aea59f731a01040e7b86`.
- Exact-head Push run `51937551868` failed on Python 3.11 and 3.13. Ruff passed; pytest failed in `test_fill_partial_fill_cancel_and_close_enqueue_durable_lifecycle_events`.
- Root causes: the test incorrectly expected no positions after closing a second order even though the first order had a still-open partial-fill position; additionally, outbox events created at the same frozen timestamp were ordered by random event ID rather than enqueue order.
- Commit `0b8c8f59b46b8c9d104f753e0404640dbd4c9013` changes the claim tie-breaker to SQLite `rowid`, preserving enqueue order for equal timestamps.
- Commit `da8e3197c46f665d5193aee62412bb82d024ed59` corrects the lifecycle test to retain the first partial position and assert that only the second closed position is absent.
- Commit `b677f6e540911ec9c6de9ea3a186a1debd9e3527` adds a multi-event persistence helper and integrates kill/resume/reconciliation audit intents. Kill state, working-order cancellation and their intents are persisted in one SQLite transaction; failed persistence restores the in-memory switch and order states. Reconciliation mismatches persist the protective kill before the mismatch event.
- Commit `b12f017a15f60cc932d7fca658bc59de081a2961` adds regression tests for ordered kill/cancel/resume events, kill-outbox failure rollback and durable reconciliation mismatch kill.
- Commit `c5fa559a1a599a3a7694b8b66a098b7540b92ce0` updates `docs/PAPER_AUDIT_OUTBOX.md` with the expanded lifecycle scope.
- Exact-head CI for the new branch head must be checked before any test pass claim. The prior failing run `51937551868` is not a pass.
- Paper-only; no live broker order path, credential, production deployment or PR merge. Preserve human YES/NO, independent Risk Guardian veto, kill switch, ₹20,00,000 simulated capital and 0.5% planned per-trade risk including estimated costs. Planned risk is not a realized-loss guarantee.

### Next tasks
1. Verify exact-head Push and PR CI; inspect all failed jobs and repair them.
2. Add restart/reopen recovery tests for pending kill/resume/reconciliation outbox events.
3. Test that partial fill + cancel retains the filled position and cannot refill the cancelled remainder after restart.
4. Continue JSONL partial-write recovery and strategy provenance / leakage-aware walk-forward validation.

- Follow-up exact-head Push run `51938118535` failed in Python 3.11 and 3.13 only at `test_reconciliation_mismatch_durably_records_protective_kill`. The test expected two events, but the partial order was correctly cancelled by kill, so the transaction emitted three ordered events: kill, cancelled, reconciled. Ruff and CrewAI passed; pytest had 330 passed, 1 failed, 1 skipped and aggregate coverage 89.75% because the failing test was excluded from successful coverage.
- Commit `0577b2381f89c6ce55f17f8ef7d92b41a9c294c8` corrects the regression to assert the partial order remains filled for 100 units but its remainder is CANCELLED, and verifies all three durable events in order. Exact-head CI for this correction is pending/not yet returned; no pass claim.
- Commit `5f465cc944b0458b972463bbdfbbd2a4cd4cab93` adds a restart/reopen regression: pending submitted/kill/cancelled audit intents survive closing and reopening SQLite, the PaperBroker restores the killed/cancelled state, and the outbox drains the ordered events into a fresh hash-chained AuditLog. Exact-head CI is pending; no pass claim.
- Commit `dba9661576cb85410d8282365671408a71f1b16d` adds a resume-enqueue failure regression proving the kill switch remains enabled in memory and SQLite until the resume audit intent commits successfully. Exact-head CI is pending; no pass claim.


## 2026-12-26 — kill-switch fail-closed correction

- PR #118 source review found PaperBroker.kill() restored _killed to its prior false value after an audit/outbox transaction failure.
- Commit 9108d584df2a175d74eb2892ef38c087b6a4aab9 keeps the in-process kill latch enabled after failed persistence while restoring working-order memory to match the rolled-back SQLite snapshot.
- Commit 4480c75b3081826ee58671c129b8db1e650a595f prevents on_quote from filling any working order while the in-process kill latch is active; existing protective stop processing remains ahead of this guard.
- Commit 84fbda391a2705e672f400c47db3e1924292a8e9 updates the regression test to require the kill latch to remain on, prove a working order cannot fill, and prove a new submission is rejected.
- Commit f73adaf6e36665303e7322404fd355a4549ce4df documents the storage boundary: after SQLite rollback, a process restart can reload the previous un-killed snapshot. This patch therefore proves in-process fail-closed behavior only; a separate durable emergency latch is still required before production.
- Exact-head CI for the final code and documentation commits is pending; do not claim a pass until the current PR head has completed its workflows.
- PR #118 remains draft/open. No merge, live order, or production deployment.


## 2026-12-26 — independent emergency kill latch implementation

- Added `EmergencyKillLatch` in `src/akhand_arth/emergency_kill_latch.py`, backed by a dedicated SQLite file/connection with full synchronous writes and integrity-checked reads.
- `PaperBroker` accepts an explicit latch dependency, checks it during startup, trips it before attempting kill-state/audit persistence, and clears it only after an explicit resume event is durably persisted.
- A tripped latch survives paper/audit transaction rollback and process restart; working orders restored from the rolled-back paper snapshot remain unable to fill while the latch is active.
- Added unit coverage for latch persistence/reopen and missing-record fail-closed behavior, plus a PaperBroker regression covering audit failure, restart, blocked fills and explicit resume.
- The latch is opt-in and local-storage-backed; deployment wiring, durable-volume operations, broker-side cancellation/reconciliation and live-execution safeguards remain outstanding. No live orders or production deployment.
- Exact-head CI for this change is pending.

- Follow-up hardening: latch initialization now creates the default untripped row only for a genuinely new database. If an existing latch database loses its singleton row, reopening does not recreate an untripped record; the broker startup read fails closed. Regression test now verifies this across reopen.

- Exact-head CI run 51940495761 for `ce85a7a97cda17cffd351f709c3844434ac95a13` passed Python 3.11, Python 3.13 and CrewAI. An earlier run caught one Ruff E501 line-length issue; the correction was included and the final exact-head run passed.


## 2026-12-26 — API emergency latch wiring

- FastAPI `create_app()` now provisions `emergency-kill.sqlite3` in its data directory and injects the independent latch into PaperBroker; app shutdown closes both SQLite connections.
- Added an API restart regression: kill, recreate the app, verify kill remains active and denies proposal approval, explicitly resume, then recreate and verify the latch remains cleared.
- This makes the current paper API use the latch by default. Durable volume provisioning and operational backup/access controls remain deployment responsibilities; no live broker adapter is connected.
- Exact-head CI for API wiring is pending.

- Exact-head CI run 51940653755 for `32376f4b473fea8e391d116ac2416735c86a33fa` passed Python 3.11, Python 3.13 and CrewAI after API latch wiring and restart regression tests.


## 2026-12-26 — JSONL audit startup integrity

- Commit `37073c2205078a802ec4d0b1366ab6fce312422d` hardens `AuditLog` startup: a non-empty file without a final newline is rejected as an incomplete final record; invalid UTF-8/JSON, non-object records and hash-chain/schema failures are rejected with explicit errors.
- Startup does not truncate, rewrite, quarantine or silently repair audit history. The original bytes remain untouched on failure; operator-led recovery remains a separate controlled procedure.
- Commit `97b9ab0ad2870a50a8c7b9fc3e3ae87988947f5d` adds five regressions for round-trip, truncated-tail fail-closed behavior, complete malformed JSON, non-object records and hash tampering.
- Current head at this log entry: `97b9ab0ad2870a50a8c7b9fc3e3ae87988947f5d`. Exact-head CI has not yet appeared; no pass is claimed.
- This detects an incomplete final record but does not establish whether the final bytes were lost before reaching the filesystem, nor does it create a distributed transaction between SQLite and JSONL. Keep at-least-once delivery semantics and event-ID deduplication.

## 2026-12-28 — Persisted audit JSON duplicate-key hardening

- Commit `457ac2a7827181651f1fe97b405c17337d84478d` adds a strict JSON object-pairs hook to the outbox decoder. Both `claim()` and `snapshot()` now reject duplicate keys in persisted payloads rather than silently accepting the final value.
- Commit `25831d2ab4b883bac91226b97aeb6a53009cfa3f` adds parametrized regression coverage for duplicate-key payloads through both read paths. The test asserts the corrupt row remains pending and is not acknowledged.
- Verified source blob: `1b7e81a8c6bfb039817982b59be99c6900111858`; test blob: `b594ad1bdecde9454d9b2390b40fee2feef87db2`.
- Exact-head Push and Pull Request workflow lookups for `25831d2ab4b883bac91226b97aeb6a53009cfa3f` returned no runs. No CI pass is claimed.
- PR #118 remains stacked on `chatgpt/paperbroker-audit-failure-state-recovery`, not main. Do not transplant the whole branch; retain the duplicate-key hardening as a cohesive follow-up while reconciling the mainline integration.
- Delivery remains at-least-once across SQLite and JSONL, with event-ID deduplication. No distributed exactly-once claim.
- Next: exact-head CI, then selective fresh-main lifecycle integration with nonce/order/audit-intent atomicity preserved. Paper-only; no live orders, credentials, deployment, risk-policy change or merge.


## 2026-12-28 23:45 IST — PR #118 snapshot decoder CI repair

- Exact-head Push run 52345052191 for prior head ee0267a4a98585875961302d7fa2fefc92a56eb7 failed in Python 3.11 and 3.13; Ruff and CrewAI passed.
- Root cause: claim() used the duplicate-key rejecting object_pairs_hook, but snapshot() still called plain json.loads(). Regression test test_persisted_duplicate_json_keys_fail_closed[snapshot] failed with DID NOT RAISE.
- Commit 80550fe21e24cb6bd72819a62178f27649715489 changes snapshot() to use the same _unique_json_object hook and catch ValueError as corrupt persisted data.
- Verified source blob: 486a39ecb309f934c9ae4f089b1410d126564648.
- Exact-head CI for 80550fe21e24cb6bd72819a62178f27649715489 must be checked; no pass is claimed yet.
- PR #118 remains Draft/open and stacked on a non-main base. This repairs the existing branch only; selective fresh-main integration remains a separate dependency-reviewed task.
- Next: inspect exact-head CI, then address JSONL append/SQLite acknowledgement recovery without weakening fail-closed startup integrity. Paper-only; no live orders, credentials, deployment, risk-policy change or merge.


## 2026-12-29 06:47 IST — Audit outbox claim interruption rollback

- Source commit: `e4b0efdd97c4e15077c8186cb2877ffe9a693e2a`; changed `SqliteAuditOutbox.claim()` rollback handler from `Exception` to `BaseException`, preserving re-raise while rolling back an owned `BEGIN IMMEDIATE` transaction on interruption.
- Regression test commit: `1823a08736dd68641d0477ee922c495c98824334`; injects `KeyboardInterrupt` during lease update and asserts the transaction is closed, event remains pending, attempts remain zero and no lease token is persisted.
- This is a targeted correction on the existing stacked PR #118 branch `chatgpt/sqlite-audit-outbox-2026-12-25`; it is not a fresh-main integration. PR #118 still requires dependency-aware mainline porting.
- Exact-head CI for this new head has not yet been observed. No test-pass claim.
- Next: verify exact-head CI, then reconcile outbox and lifecycle work against main without transplanting the divergent branch. SQLite-to-JSONL delivery remains at-least-once; no distributed exactly-once claim.
- Paper-only. Preserve human YES/NO, independent Risk Guardian veto, kill switch, ₹20,00,000 simulated capital and 0.5% planned per-trade risk including estimated costs. No live orders, credentials, deployment, risk-policy changes or merge.


## 2026-12-31 16:48 IST — JSONL append-before-ack crash recovery regression

- Added a failure-window regression on the existing PR #118 branch: enqueue an event in SQLite, claim it, append it to the hash-chained JSONL sink with `AuditLog.record_once`, simulate process death by intentionally omitting acknowledgement, let the lease expire, reclaim the same event, and verify the sink deduplicates the retry before the current lease is acknowledged.
- Test commit: `b0c74a3c02d6cfa5ee664bac392971c807216226`; initial test blob: `0ad48e2544476e669f8d9b2c954ae9bd58e33ad4`.
- Import correction commit: `ed516df047e67446cbe5f6f2a950db9247764d60`; final test blob: `eb79f2f57f0f0f19d271be8a32bc56f34ad4d0c1`.
- The test asserts one physical sink entry, a valid hash chain after reopen, the same stable event ID on retry, and zero pending outbox rows after the reclaimed lease is acknowledged.
- Current PR #118 head after these test commits: `ed516df047e67446cbe5f6f2a950db9247764d60`. Exact-head Push and Pull Request CI must complete before any pass claim.
- This test demonstrates recovery only when the sink uses event-ID idempotency. It does not create a distributed transaction between SQLite and JSONL, nor guarantee delivery on unreliable filesystems.
- PR #118 remains Draft/open and stacked on `chatgpt/paperbroker-audit-failure-state-recovery`; no wholesale merge or fresh-main port was performed.
- Next: verify exact-head CI, inspect PR #118/#181 API/schema compatibility against main, and port only cohesive, dependency-complete pieces to a fresh main-based branch. Paper-only; preserve mandatory human YES/NO, independent Risk Guardian veto, kill switch, ₹20,00,000 paper capital and 0.5% planned per-trade risk inclusive of estimated costs. No live orders, credentials, deployment, risk-policy change or merge.


## 2026-12-31 17:45 IST — rollback corrupt outbox claims before lease commit

- Reviewed current PR #118 head and exact-head CI. Push run `52955100682` completed successfully; no Pull Request event run was returned for the stacked non-main base. Existing CI evidence applies to the pre-change head only.
- Found a failure-state gap in `SqliteAuditOutbox.claim()`: lease updates were committed before persisted payload JSON was decoded. A malformed or duplicate-key payload therefore raised an error after incrementing attempts and persisting a lease, unnecessarily mutating queue state on a rejected claim.
- Changed claim processing to decode/validate every claimed payload inside the owned `BEGIN IMMEDIATE` transaction and commit only after validation succeeds. Corrupt payload exceptions now roll back the lease updates; interruption still rolls back via the `BaseException` handler.
- Source commit: `6ea6ff3cdcd3e60eabed62b88e4e19f56d35b109`; source blob: `99f12c7d950bf66cedda50a30d5d758c41d7a6b1`.
- Regression commit: `a1a0049720db66e40af91fd2a8bd9ff38c0fcef0`; test blob: `a2265d84b54b45adf49bf6b2afe9292b52e76b82`. The duplicate-key corruption test now asserts attempts remain zero and lease fields remain NULL after failed claim.
- Latest code/test head: `a1a0049720db66e40af91fd2a8bd9ff38c0fcef0`. Exact-head Push and Pull Request workflows must be checked; no pass claim for these commits.
- PR #118 remains stacked on PR #116, not a fresh-main integration. Preserve the shared-connection transaction contract and reconcile the canonical schema before mainline porting.
- Paper-only; no live orders, credentials, deployment, risk-policy change or merge.
- Next: verify exact-head CI; then continue Dhan selective fresh-main port and strategy walk-forward evidence work without duplicate branches/PRs.

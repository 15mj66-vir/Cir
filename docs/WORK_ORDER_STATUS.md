# कार्यादेश की स्थिति — 20 दिसंबर 2026

यह स्थिति GitHub repo `15mj66-vir/Cir` की जाँची गई branch/PR सामग्री पर आधारित है।
"पूरा" का अर्थ केवल वही है जिसका code और automated test evidence उपलब्ध है। PR खुला होना या code मौजूद होना production deployment नहीं है।

## वर्तमान engineering PRs

| PR | दायरा | वास्तविक स्थिति |
|---|---|---|
| [#13](https://github.com/15mj66-vir/Cir/pull/13) | 500 specialist-role catalogue, least-privilege permissions, bounded orchestration, timeout controls, cross-review/shared memory | Draft/open; current head `24b4b9f` पर Python 3.11, Python 3.13 और CrewAI CI पास। 500 roles catalogue हैं, 500 deployed runtime agents नहीं। |
| [#16](https://github.com/15mj66-vir/Cir/pull/16) | Dhan read-only REST snapshot adapter, MCX mapping, FeedRouter provenance checks, risk/approval gate, paper broker/API, SQLite persistence, audit, versioned event envelope और in-process event bus | Draft/open; latest code head `f487172`; CI run `50535800502` queued (Python 3.11, 3.13, CrewAI)। पिछले run में Ruff pass हुआ, पर तीन persistence-fixture tests गलत JSON concatenation के कारण fail हुए; fixtures ठीक किए। Latest run का परिणाम pending। |

किसी PR को merge नहीं किया गया है। Live trading/order placement enabled नहीं है।

## Implemented code और सीमाएँ

### Department messaging foundation

`contracts.py` में strict immutable Pydantic contracts और `event_bus.py` में versioned event envelope, correlation ID, source department, expiry, content fingerprint, bounded in-memory idempotency, subscriber-failure isolation और republish पर केवल failed subscriber retry है। यह केवल single-process prototype है; durable delivery, replay, cross-process ordering, transactional outbox और production queue अभी नहीं हैं।

| क्षेत्र | कोड / स्थिति | शेष सत्यापन या सीमा |
|---|---|---|
| 500-agent role registry और orchestration | `agent_registry.py`, `agents.py`, `orchestration.py`; PR #13 | 500 roles परिभाषित; runtime deployment/provider credentials/cost budget अभी verified नहीं। |
| CrewAI adapter | `crewai_adapter.py`; CI adapter test पास | वास्तविक external LLM provider/account connectivity अभी verified नहीं। |
| Market data contracts और routing | `market_data.py`, `feeds.py`, `replay.py`, `data_quality.py`, `instruments.py` | NSE/BSE/MCX का वास्तविक entitled feed अभी connected/verified नहीं। |
| Dhan REST snapshot adapter | `dhan_feed.py`; PR #16 | REST snapshots only; WebSocket streaming और exchange-grade tick-by-tick नहीं। Valid token ≠ market-data entitlement। |
| Microstructure / order-flow features | `microstructure.py`, `indicators.py` | उपलब्ध feed की सीमा के भीतर descriptive metrics; complete institutional order flow का दावा नहीं। |
| Greeks, payoff और volatility | `options.py` | Model assumptions और real market calibration अलग से validate करनी होगी। |
| Strategy Builder / library | `builder.py`, `strategies.py` | Strategy code/definitions मौजूद; profitability या robust edge प्रमाणित नहीं। |
| Backtest / walk-forward | `backtest.py` | Synthetic/available bars पर tests; वास्तविक NSE/MCX OOS performance का प्रमाण नहीं। |
| Deterministic risk | `risk.py`, `costs.py` | Planned per-trade ceiling 0.5% inclusive of estimated costs; gaps/slippage/failed exits के कारण realized loss की guarantee नहीं। |
| Human Yes/No gate | `approval_gate.py`, `api.py` | Paper proposal approval; exact proposal hash, expiry और identity binding। |
| Paper execution | `paper.py`, `api.py` | Partial fills, stop/trailing, kill switch, reconciliation, portfolio limits; paper only। |
| Persistence and audit | `store.py`, `audit.py` | SQLite state recovery; hash-chain tampering detectable है, physically impossible नहीं। |
| HTTP integration surface | `api.py` | Authenticated FastAPI routes exist; service host नहीं हुआ और Floot app से end-to-end connected नहीं। API mutations process-local lock से serialize होते हैं; multi-process coordination बाकी। |

## अनिवार्य operating constraints

- Simulated paper capital: ₹20,00,000; यह live capital नहीं है।
- Per-trade planned risk ceiling: 0.5% (₹10,000 at configured capital), estimated costs सहित।
- 2% और 5% risk modes निषिद्ध हैं।
- हर entry पर explicit human Yes/No approval आवश्यक; कोई agent risk या approval bypass नहीं कर सकता।
- Kill switch, idempotency, audit, stale/unentitled data rejection और broker-state reconciliation आवश्यक हैं।
- Profit guarantee, zero-loss promise या autonomous recovery का दावा नहीं।
- API keys, OTP/TOTP और broker credentials केवल server-side secret storage/environment में; source code, logs या chat में नहीं।
- No live broker orders. Dhan adapter read-only है।

## अगले implementation gates

1. PR #16 के API/paper lifecycle की independent technical review और failure-injection coverage बढ़ाना।
2. SQLite restore को malformed/corrupt persisted state पर fail-closed बनाना; concurrent/multi-worker deployment के लिए shared lock/transaction design तय करना।
3. Common event/task/result contracts के ऊपर department integration map और API/event ownership स्पष्ट करना।
4. Floot server-side API integration: secret storage, authenticated health/state calls, dashboard binding और deployment smoke test।
5. Real Dhan connection तभी जब user स्वयं secure server-side secret और market-data entitlement उपलब्ध कराए; chat में credentials नहीं।
6. WebSocket adapter और licensed NSE/BSE/MCX feeds का अलग implementation/entitlement validation।
7. Paper workflow end-to-end pass होने के बाद ही broader strategy and agent cohorts बढ़ाना।

## उपयोगकर्ता की ओर से आवश्यक इनपुट

| काम | आवश्यकता |
|---|---|
| वास्तविक Dhan data test | Dhan server-side credentials और संबंधित market-data entitlement; credentials chat में नहीं। |
| Floot deployment | Primary Floot project/account में server-side environment secrets और deployment access। |
| Live trading | Broker capability review, applicable SEBI/exchange/broker compliance evidence और अलग स्पष्ट authorization; अभी disabled। |

## जोखिम रजिस्टर

| जोखिम | बचाव / स्थिति |
|---|---|
| Strategy में वास्तविक बढ़त न हो | Walk-forward/OOS/forward paper evidence के बिना strategy को validated न मानें। |
| Gap/slippage/liquidity failure | 0.5% sizing केवल planned estimate; daily/portfolio limits और kill controls भी जरूरी। |
| Data stale, incomplete या unlicensed | Quality/entitlement gates fail closed; REST snapshot को tick feed न कहें। |
| AI गलत निष्कर्ष दे | Advisory-only agents; deterministic risk और human approval अंतिम gate। |
| Process crash/restart | SQLite state restore tests मौजूद; corrupt-state validation और production backup/restore drill बाकी। |
| Public repository exposure | GitHub visibility और secrets policy की owner-side समीक्षा करें; कोई credential commit न करें। |

## 2026-12-31 — PR #182 independent-connection durability regression
- Added `test_independent_latch_connections_observe_durable_state` on the existing PR #182 branch.
- The test opens two independent SQLite-backed EmergencyKillLatch instances for the same provisioned file, trips through the first, verifies visibility through the second, resets through the second, and verifies visibility through the first.
- Test commit: `68398e3bc868d0c497c3aa47e4e3fd2ef26e0859`; test blob: `e5f8e734ec3f1d6d27e155886de2835f74f5eb71`.
- This proves cross-connection durable visibility under sequential operations only. It does NOT prove multi-process stale-owner fencing or safe reset-vs-trip concurrency; those remain open acceptance criteria.
- Re-check exact-head Push and Pull Request CI before claiming tests passed.
- Next: add generation/fencing semantics so a stale resume cannot clear a newer emergency trip; preserve the coordinator's reconciliation-before-reset ordering.


## 2026-12-31 — Generation-fenced durable kill-latch resume
- Source commit `e6f07ad50f254886d201507573a85262b469399e`: add a monotonic `generation` column, with an in-place migration for previously provisioned latch databases; each trip increments generation.
- Coordinator commit `b1ac3153cf99793faa1a85b95f22c5a66efda6c9`: capture generation before reconciliation and pass it to the conditional reset. A newer trip during reconciliation makes the reset affect zero rows and fails closed.
- Regression-test commit `9a3cf05ceca86ed7fda44537e6948440f04853da`: cover a new emergency arriving during reconciliation and direct stale-generation reset rejection.
- This fences a stale resume against a trip that commits after resume captures the generation. It does not provide distributed leases, owner authentication, or a hardware/broker kill; multiple operators must still use a governed actor identity and operational process.
- Latest head at ledger authoring: `9a3cf05ceca86ed7fda44537e6948440f04853da`. Exact-head CI must be checked before marking tests passed.
- Next: test old-schema migration and simultaneous multi-process trip/reset; inspect the PR workflow and repair any failures.

- Follow-up test commit `051aa25574552307e98d753ad3ecc5de1332a803`: add legacy-schema migration regression proving an existing pre-generation latch database opens without clearing its tripped state, migrates generation to zero, and supports a generation-guarded reset. Test blob: `8809ac2d688947861b1ab4577b3049f297654ef9`.
- Latest checkpoint now `051aa25574552307e98d753ad3ecc5de1332a803`; exact-head CI runs were not yet returned by the connector at checkpoint time. Do not claim pass until both push and PR workflows report completion on this head.

## 2026-12-31 — Generation-fenced emergency resume

- Added a monotonic generation column to the durable latch; legacy schema is migrated in place with default generation 0, preserving existing tripped state.
- Every trip increments generation. reset(actor, expected_generation=...) conditionally resets only the still-tripped generation captured before reconciliation.
- DurableKillCoordinator.reconcile_then_resume captures generation before invoking reconciliation and supplies it to the conditional reset. A newer trip during reconciliation makes the stale reset fail closed; recovery re-trips on ambiguous reset failure.
- Source commit: `b8b60a59087d5f3d5107f76654fb80d77de577f0`; source blob: `efe24eb26204d1570c250e541300247c8e3130ec`.
- Coordinator commit: `e3d2909c94b72bb0aab7dbb8dfcb620ee62e5726`; coordinator blob: `a406e62aaf9425a7df6bce62608d9212f0f0fe80`.
- Regression commits: `00ee6a1f0f2cd168b51718a542e28aa60ed8707b`, `a1e3bce83c456b6a149f429dafe6fa40f2bdfebd`, `7a911f32fc98540cbd8b55f274639475aeb5bbb4`.
- Exact-head CI for the new head must be checked before any pass claim. Prior head `3821f8de2ff95eca4a7ebb5a987e43be1d66a849` had Push `52832279859` and PR `52832284860` both successful; that evidence does not cover these changes.
- Remaining: run failure-injection and simultaneous cross-process race tests; audit outbox writer fencing remains a separate workstream. This SQLite conditional update prevents stale generation reset, but does not itself provide broker-side fencing or a distributed lock.

## 2026-12-31 — Generation fence CI correction

- First generation-fence head failed Ruff on Python 3.11 and 3.13: duplicate generation property, duplicate coordinator capture and one E501 line. The workflow logs were inspected; pytest was skipped by CI after Ruff failure.
- Removed the duplicate generation accessor and duplicate coordinator capture; wrapped the long stale-generation error; aligned the race test with the actual stale-generation exception.
- Corrective source commit: `2cd1b95c8d5a38089109048a60fc6fbaf52846a1`.
- Corrective coordinator commit: `d8b5e7ffcbb55d9fcc0a53d99adf57bfb8b9bde7`.
- Corrective test commit: `ec62b9276a3474254cca542fa7d385c50c52d289`.
- Re-run exact-head Push and Pull Request CI; no pass claim until both succeed.


## Automation checkpoint — 2026-12-31 05:43 IST

- Rechecked PR #182 exact head `9535d28d966557c52cd074d766097792ec5027ff`: Push run `52861053479` and Pull Request run `52861060117` both now report completed/success. This supersedes the pending state in the earlier PR body.
- Reviewed the PR #182 latch source and found a redundant second generation-column introspection/ALTER block immediately after the first migration check. Removed the duplicate block; the first guarded migration remains authoritative.
- Source fix commit: `6acbcf22b00e911f33f4dfaaded6535241e8227a`; new source blob: `9f6f07be4bdb28549983b1e807df56654b31df28`.
- Exact-head CI for this new source commit has not yet been returned; do not claim it passed.
- Next: add deterministic two-connection trip/reset race coverage, then audit PR #179 multi-process JSONL writer serialization. Keep PRs Draft/open and paper-only.

## 2026-12-31 06:51 IST — Exact-head CI reconciliation and independent-connection stale-reset regression

- Re-read live PR #182 metadata: actual head was `7836abd667b478548133579d25d34b86c07c4226`; the previous report's `9535d28d...` was not the live PR head. Corrected the PR description with the actual head and exact workflow evidence.
- Exact-head Push run `52868635246`: completed/success. Exact-head Pull Request run `52868637882`: completed/success.
- Added `test_stale_reset_from_independent_connection_cannot_clear_new_trip`: connection A captures a generation, connection B commits a newer trip, and A's stale conditional reset must raise while both connections continue to observe the tripped state.
- Test commit: `ba5df7d6c9f5eb1f26eb05a44970eae8dbec259d`; test blob verified: `59bcf8ee3e87284323f2e0dde8de0a89ee8bf2ce`.
- Exact-head CI for this new test commit is pending/not yet queried at ledger authoring; do not claim it passed.
- Reconfirmed PR #113 exact-head Push `52832221828` and PR `52832228572`, PR #177 `52572495180` / `52572503755`, PR #179 `52799935389` / `52799946626`, and PR #181 `52719090493` / `52719100670`: each event reports completed/success on its recorded PR head.
- Next: check both workflows on the new PR #182 head; if clean, extend concurrency testing to deterministic simultaneous cross-process trip/reset and migration contention. Separately inspect PR #179 outbox writer and avoid duplicate branches/PRs.

## 2026-12-31 07:50 IST — concurrent legacy latch migration hardening

- Rechecked live PR #182 metadata: branch `chatgpt/emergency-kill-latch-main-2026-12-30`, prior head `d80c0e77c2c80254b7523b1f1118e21f3439708a`.
- Exact-head CI on that prior head: Push `52877973702` and Pull Request `52877979531`, both completed successfully.
- Source commit `2de2486aa30ddad1ccfe0936750b8dceb4cacb52`: serialize legacy generation-column migration with `BEGIN IMMEDIATE`; re-read table columns after acquiring SQLite's write reservation; commit or rollback the migration transaction. Source blob `b3ce1046ad8a506e44266f2a20f680e957c46aae`.
- Regression commit `43c460cc38c74f4dd1192a99172c3f6a15866a94`: two threads synchronously open the same pre-generation database; both must observe the original tripped state and generation 0 after serialized migration. Test blob `5aa1d56ecccbac58cde1c2034613f4f5adcaae3c`.
- Exact-head CI for these new commits must be checked; no pass is claimed until both push and pull_request workflows complete successfully.
- Limitation: this is same-host SQLite write-reservation contention coverage, not a multi-host distributed lock or a guarantee against filesystem path replacement. The independent latch/PaperBroker coordination remains a recoverable cross-database protocol, not one transaction.
- Next: inspect exact-head CI and failures; then review PR #179 cross-process audit writer fencing. Paper-only; preserve YES/NO approval, independent Risk Guardian veto, kill switch, INR 20,00,000 paper capital and 0.5% planned per-trade risk including estimated costs. No credentials, live orders, deployment, risk-policy changes or merge.


## 2027-01-02 06:49 IST — PR #182 exact-head CI reconciliation

- Re-fetched PR #182: Draft/open, base `main`, head `1279de84377f85386d85ad03ef9400ec8731279e`, eight changed files.
- Exact-head Push run `53087815977` completed successfully: Python 3.11, Python 3.13 and CrewAI all passed.
- Exact-head Pull Request run `53087821179` completed successfully: Python 3.11, Python 3.13 and CrewAI all passed.
- These CI runs certify the current PR #182 head only. They do not establish hardware kill-switch behaviour, multi-host fencing, or all PaperBroker restart/race acceptance criteria.
- Remaining review: deterministic simultaneous trip/reset ordering, process-level contention, migration/filesystem path safety, and recoverable coordination with PaperBroker. The latch and PaperBroker use separate durability domains; no single cross-database transaction is claimed.
- No merge, deployment, live order, credential access or risk-policy change.


## 2027-01-02 — Independent-process emergency latch fencing
- Added `test_independent_process_trip_fences_parent_stale_reset` to PR #182. A spawned child process opens its own SQLite connection and commits a newer trip after the parent captures generation N; the parent's reset with N must be rejected and an independent observer must still read the child generation as tripped.
- Test commit: `37656f670619b687fd8d063148f96d2e0174bbd1`; test blob: `8b6c50db68bdf0f49231ce7ccd89cdfc9060ed51`.
- This is deterministic ordered cross-process fencing coverage, not proof of every simultaneous filesystem/process interleaving. Child timeout cleanup is explicit.
- Exact-head Push and Pull Request CI must be checked; no pass is claimed until both workflows complete.
- Paper-only; independent latch/PaperBroker coordination remains a recoverable two-database protocol, not one cross-database transaction. No live orders, credentials, deployment, risk-policy changes or merge.


## 2027-01-02 — Process-test timeout cleanup hardening
- Hardened the PR #182 spawned-process regression so the child is terminated and joined in a `finally` block if queue delivery or process completion times out; the multiprocessing queue is closed and its feeder thread joined before the parent latch closes.
- Test commit: `df2665eecfe2c5df6f0dca38bbf0ec41934f4ed3`; test blob: `d24d263e37f8102ca1bdd4dd32c2861a0c4046f7`.
- Prior process-test head `4a7dc4d49aca4ec66b7e29aaba1d65e2d917885d` had exact-head Push run `53241357231` and Pull Request run `53241361629` complete successfully, each with CrewAI, Python 3.11 and Python 3.13 successful. These runs do not certify this subsequent timeout-cleanup commit.
- Re-check both exact-head workflows for the new head before claiming CI success. Paper-only; no live orders, credentials, deployment, risk-policy changes or merge.


## 2027-01-02 — Exact-head CI completion for process-test cleanup
- Final head: `1f613ac736ed996f6994797c945f118a7ded14f2`.
- Push workflow `53241523419`: completed successfully on this exact head.
- Pull Request workflow `53241524597`: completed successfully on this exact head.
- Both workflows report success; the process-level stale-reset regression and timeout/child-process cleanup are covered by these exact-head runs.
- Test blob verified on branch: `d24d263e37f8102ca1bdd4dd32c2861a0c4046f7`.
- The independent latch and PaperBroker still use a recoverable two-database ordering protocol, not one cross-database transaction; filesystem directory ownership remains a deployment requirement. This is not a hardware/broker-side kill.
- Paper-only; mandatory human YES/NO, independent Risk Guardian veto, ₹20,00,000 simulated capital and 0.5% planned per-trade risk including estimated costs remain unchanged. No credentials, live orders, deployment, risk-policy changes or merge.

## Cross-process legacy migration regression — 2027-01-02 10:50 IST
- Added `test_independent_processes_serialize_legacy_latch_migration` to exercise two spawned processes opening the same legacy schema concurrently. Both must observe the preserved tripped state and generation 0; the final independent observer must see the same durable state.
- Test commit: `efc4518a14a92580efefd03daa81365392c257ed`; test blob: `4cf6961da6254fcef78beb3a1972f52b31ad82f4`.
- This extends the existing thread-level migration test with actual independent-process contention; it does not establish safety on unreliable network filesystems.
- Exact-head CI for the test commit is pending; no pass claim. Next inspect both Push and Pull Request runs, then review #118 partial JSONL append/SQLite acknowledgement recovery. Paper-only; keep Draft/open.

## Persisted emergency-latch generation corruption regression — 2027-01-02 11:50 IST
- Added `test_generation_property_fails_closed_on_corrupt_persisted_value` to PR #182. The regression corrupts the stored generation using a separate SQLite connection with CHECK constraints deliberately bypassed, then asserts the public generation property raises the established corruption error and the latch remains untripped.
- Test commit: `5f16effed3a5492f54421e2a313a584bdee35934`; test blob: `9fb98b55a51d1d8e62f35570f4ea090245636379`.
- Prior migration/process regression head `01b8d2299c471c6c1088fd0b028184d452d7c289` has exact-head Push run `53253579550` and Pull Request run `53253584348`; all three jobs (Python 3.11, Python 3.13, CrewAI) passed in each workflow.
- The new persisted-corruption test is not covered by those prior runs. Check exact-head Push and Pull Request CI for the new commit before claiming success.
- No production behavior changed. Independent latch/PaperBroker coordination remains a recoverable two-database protocol, not one cross-database transaction; paper-only, no credentials/live orders/deployment/risk-policy changes/merge.

## Corrupt-generation regression CI repair — 2027-01-02 11:50 IST
- Initial test commit `5f16effed3a5492f54421e2a313a584bdee35934` correctly verified that `generation` rejects a persisted negative integer, but its additional `latch.tripped` assertion expected a valid CHECK-constrained database after deliberately bypassing CHECK constraints. SQLite's `PRAGMA integrity_check` correctly rejected that database, causing the test to fail on Python 3.11 and 3.13.
- Failure evidence: Push run `53259573533` and Pull Request run `53259575743`; each Python job reported exactly one failure in `test_generation_property_fails_closed_on_corrupt_persisted_value[-1]`. Ruff passed; coverage was 90.17%.
- Corrected the regression to assert the raw persisted generation remains unchanged through an independent SQLite connection instead of requiring the corrupted database to pass the separate integrity-checking `tripped` property.
- Test correction commit: `98290e549bb5f59bb3f642551320d4705bd47af8`; test blob: `ff48e4d2032f278469966f1162abdc6408787bb4`.
- Exact-head Push and Pull Request CI for the correction must be checked; no pass claim until both workflows complete.
- The source fail-closed behavior is unchanged. The test now checks non-destructive validation without conflating the generation type/range guard with whole-database integrity validation. Paper-only; no credentials, live orders, deployment, risk-policy change or merge.

## Corrected persisted-generation regression exact-head CI — 2027-01-02 11:50 IST
- Final code/test head before this documentation-only entry: `98290e549bb5f59bb3f642551320d4705bd47af8`.
- Push workflow `53259667283`: completed successfully; CrewAI, Python 3.11 and Python 3.13 all passed.
- Pull Request workflow `53259673200`: completed successfully; CrewAI, Python 3.11 and Python 3.13 all passed.
- Both runs are exact-head results for the corrected test commit. The failed prior runs `53259573533` and `53259575743` are superseded; their only failing assertion incorrectly expected the separately integrity-checking `tripped` property to accept a database deliberately corrupted with CHECK constraints bypassed.
- Re-fetched test blob `ff48e4d2032f278469966f1162abdc6408787bb4`; it asserts the invalid persisted generation remains unchanged after validation.
- This evidence certifies the code/test head above, not the following documentation-only commit. Keep Draft/open. Paper-only; no credentials, live orders, deployment, risk-policy change or merge.

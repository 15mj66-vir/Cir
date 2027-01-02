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

## 2026-12-28 — idempotent audit event append primitive

- Fresh-main branch `chatgpt/audit-log-idempotent-event-delivery` adds `AuditLog.record_once(event_id, ...)`.
- Duplicate event IDs return `False` without appending; new IDs append to the existing hash chain and fsync when file-backed.
- Regression covers duplicate delivery in-process, restart/reload deduplication, continued append and blank-ID rejection.
- This is an at-least-once delivery deduplication primitive only. SQLite and JSONL remain separate durability domains; caller must retain durable outbox intent and retry/ack semantics.
- Paper-only. No live broker actions, credentials, deployment, merge or risk-policy changes. Preserve human YES/NO, independent Risk Guardian veto, kill switch, ₹20,00,000 paper capital and 0.5% planned per-trade risk inclusive of estimated costs.
- Next: reconcile PR #118/#125 outbox and latch dependency closure onto a fresh main branch, then exercise crash-between-append-and-ack behavior against this primitive.

## 2026-12-28 — JSONL terminator correction

- During post-write verification of PR #179, source inspection found the new idempotent append path emitted a literal backslash-n sequence rather than a line-feed. This would make a subsequent JSONL reload fail after multiple records.
- Corrected the append terminator to a real newline and strengthened the restart regression to assert one physical line per event before and after a second append.
- Newline source correction commit: `7cd750d1ed367eb24344d4bf758c22a50f313ce2`; line-boundary test commit: `37f78cceb3f7596b50f1c0b427211a26d3e03528`; correction ledger commit: `be3d113aed0411bd2eb34890ae47afacc17ba20f`.
- SQLite/JSONL remain separate durability domains; no distributed exactly-once claim.

## 2026-12-28 — duplicate event-ID chain integrity

- `AuditLog.verify()` rejects empty, non-string, or repeated `event_id` values in an otherwise hash-valid chain.
- Source commit: `0bfa6c2f6b458c6b703af357907c6976afbd2b6a`; regression test commit: `4c2a59fad40324d10afb4f3fedd67ad069ad6ba2`.
- A crafted second record with the same event ID, correct sequence/prev link and recomputed hash must fail startup verification.
- This does not provide cross-process file locking or a distributed SQLite/JSONL transaction.

## 2026-12-28 — conflicting retry payload rejection

- Updated `AuditLog.record_once()` so an existing event ID is accepted as an idempotent retry only when action, entity, actor and normalized detail match the original immutable event.
- Reusing an event ID with changed payload now raises `ValueError` rather than silently treating a conflicting event as delivered.
- Source commit: `468619155371b0eb3ee570de75958a202a0ca7cd`.
- Regression commit: `ac65f9bd4910b8f56f06bd8f5c42c34b60b29e1f`.
- Additional regression commit: `8f15e58763d1132a284bca3cd9222fdcbcdff785`, covering changed entity and actor as well as action/detail conflicts.
- Ledger commit: `c0b24041e5150e0fdb461cad215fb817b5e86035`.
- Source, test and ledger blobs were fetched again and verified: `748f5408e758e1b3167d95f2f06bb38cb90e88d8`, `e5dd3ac2854c1b5f701ad1f47a8dd7bc2675e774`, `4782f916029f5fc39a5711b87e5bd631cd40c49f`.
- Exact-head Push/PR CI lookups returned no runs for ledger head `c0b24041e5150e0fdb461cad215fb817b5e86035`. No pass claim. The current event-ID index is process-local; multi-process file writer serialization remains a separate integration requirement.
- Next: check the final head's CI and then selectively integrate the outbox/latch dependency closure from PR #118 to a fresh main-based branch. Preserve paper-only controls.


## Concurrent audit event deduplication regression — 2026-12-29 15:45 IST

- Added `test_record_once_concurrent_same_event_id_appends_exactly_once` to the existing AuditLog idempotent-delivery PR.
- The test launches 32 concurrent same-payload retries across eight threads against one persistent AuditLog instance and asserts exactly one append succeeds, 31 retries return False, one hash-chain entry exists, and reload/verification preserves exactly one event ID.
- This verifies in-process thread serialization only; it does not establish cross-process file locking or distributed exactly-once delivery. SQLite outbox intent/lease/ack remains required for durable retries.
- Test commit: `ce6e6b079f080ffa622f7db05b54183c6f9ae6a9`; test blob: `554877ea61aacc160d1072529158bc8333b8924c`.
- Prior PR #179 head `3cb3b95c0e5b1c3447f662ceb8a1f33530ebbcb1` had exact-head Push `52313159148` and PR `52313166024` successful; this new test commit requires fresh exact-head CI. No pass is claimed.
- Next: verify exact-head CI, then compare AuditLog partial-line fail-closed behavior with PR #118/#125 recovery proposals without claiming SQLite/JSONL distributed atomicity.
- Paper/research only. No live orders, credentials, deployment, risk-policy change or merge. Preserve human YES/NO, independent Guardian veto, kill switch, ₹20,00,000 paper capital and 0.5% planned per-trade risk inclusive of estimated costs.


## Concurrent audit test CI failure and syntax repair — 2026-12-29 15:45 IST

- Exact-head Push run `52499655442` and PR run `52499662159` failed on head `a1648304a240407c8a4485d672e54140ac4b2a30`.
- Both Python 3.11 and 3.13 Ruff jobs reported invalid syntax at line 58 in `tests/test_audit_record_once_conflict.py`: the appended test began with literal escaped characters `\\n\\n` instead of actual newlines. CrewAI passed in both workflows.
- Corrected the source text to use real line breaks. Fix commit: `1b59477785b961b197939fd756ba498817e838c0`; test blob: `c300f60b346374b95234796d5c52bace91a20a62`.
- New exact-head Push/PR CI must be checked before claiming the concurrency regression passes. No claim is made for the failed head.
- Next: inspect new exact-head logs/results, repair any additional failure, then recheck Guardian nonce and PaperBroker exact-head CI.


## 2026-12-29 — indexed idempotent audit lookup

- Replaced the process-local event-ID set plus linear history scan with an event-ID-to-entry index rebuilt from the verified JSONL chain at startup.
- Duplicate retries now resolve their original immutable payload directly from the index; conflicting payloads still fail closed.
- Added a restart regression with 20 distinct event IDs and a conflicting retry of the first entry, verifying index reconstruction and unchanged chain length/integrity.
- This remains single-process/thread-safe only. It does not add cross-process file locking or make SQLite and JSONL one distributed transaction.
- Paper-only; no broker order, credential, deployment, merge or risk-policy change.
- Exact-head CI must be checked for the source/test commits before claiming success.

 
## 2026-12-29 — fail-closed after uncertain JSONL append

- Source commit `31034e7569c3f6cae7168945afced600c5110dee`; source blob `750901988d9a77404cb1b4353a82d24f26aa1a94`.
- Regression commit `f736db44d581bc8dc5f661fc1f4dce9ab11e62ea`; test blob `d264e7e6b0da50840091989f96b4e4758f0be959`.
- If file append, flush or fsync raises after an uncertain partial/complete write, AuditLog now latches itself read-only. Both record() and record_once() reject subsequent appends until a fresh instance reopens and verifies the chain. This avoids continuing with an in-memory sequence that may disagree with file bytes.
- The regression injects fsync failure, confirms the first error propagates, then confirms both append APIs fail closed and the file is not modified by retries.
- This is process-local fail-closed behavior. A fresh process still must verify the file; an unterminated/corrupt final record remains a manual recovery case. No cross-process writer lock or SQLite/JSONL distributed transaction is claimed.
- Current PR head after source/test commits: `f736db44d581bc8dc5f661fc1f4dce9ab11e62ea`. Ledger update follows.
- Paper-only; no live orders, credentials, deployment, merge or risk-policy change.

## 2026-12-29 17:49 IST — exact-head Ruff repair

- Exact-head Push run 52508768636 and Pull Request run 52508775165 failed on head a693a250e0f4116f7904406353f89ab06eef3c3a.
- Both Python jobs failed Ruff before pytest: E501 at src/akhand_arth/audit.py:63 (104 characters) and F821 because tests/test_audit_record_once_conflict.py used pytest.raises without importing pytest. CrewAI passed; pytest was skipped.
- Source correction commit 4bc4030c2d5b525f1e245f55d7ddd1f85097f862; source blob 3b8d23626e71d4349fcdd0828b3fb1fd9b917a68.
- Test correction commit 43946866622564162d9f65b221599650bfd0c2dc; test blob 0b4ae8d13408748c384209195bbec755c569296c. Added explicit pytest import and removed stray whitespace-only separators.
- New exact-head CI must complete before tests are described as passing. Cross-process writer coordination remains absent; SQLite and JSONL remain separate durability domains.
- Next: verify both workflows for the new head, then add an inter-process lock protocol only if it can be made portable and crash-safe; otherwise keep AuditLog single-writer and enforce it at the outbox worker boundary.
- Paper-only; no live orders, credentials, deployment, merge or risk-policy changes.


## 2026-12-30 22:42 IST — reject torn trailing audit JSONL record

- Added a restart regression that appends an intentionally unterminated JSON object after one valid, fsynced audit event and verifies that reopening raises ValueError rather than silently truncating or appending past the ambiguous tail.
- Test commit `f725a6c53d38a36d0af56718d3dea54627439c81`; test blob `07117360ac62ed6a06db4b7bfa84f35b79708e62`.
- The change is test-only and documents the existing fail-closed recovery contract; it does not implement automatic repair, inter-process writer fencing, or distributed exactly-once delivery.
- Exact-head Push and Pull Request CI for the new branch head must complete before claiming this regression passes.
- Paper-only; no live orders, credentials, deployment, merge or risk-policy change.


## 2026-12-31 — cross-process audit writer serialization

- Added a sidecar lock file and OS-level exclusive locking for file-backed AuditLog operations; POSIX uses `flock`, Windows uses `msvcrt.locking`.
- Both `record` and `record_once` now reload and verify the JSONL chain while holding the process lock before assigning the next sequence/hash and appending. This prevents independent process-local indexes from appending the same event ID or stale sequence concurrently.
- Source commit: `8159ab0ed9d0d3be0b890cb4d42185a43f893dcb`; source blob: `181db8d7cafc1d2c3f6456d25445468b62f46ba1`.
- Added a ProcessPoolExecutor regression where 16 independently constructed AuditLog instances race to append the same event ID; expected exactly one append and 15 idempotent duplicates.
- Test commit: `f28bc2d00dc953430cf0d26ab9c689b0ac289adc`; test blob: `6c625c0b2132909d9e2dbe7ff2eaeaf5ea6ac819`.
- Exact-head CI is not yet available for these commits. Do not claim tests passed until Push and Pull Request workflows both complete on the final head.
- Limits: file-backed operations require a filesystem with working advisory locks and a shared sidecar path. This is not a distributed lock for network filesystems whose locking semantics are unreliable. The sidecar file must be protected by the same directory permissions as the audit log. SQLite outbox and JSONL remain separate durability domains; no cross-database exactly-once claim.
- Next: run exact-head CI, inspect any process-spawn/locking failures, then add crash/partial-append recovery tests and reconcile the outbox worker's acknowledgement protocol.


## 2026-12-31 — private audit process-lock file

- Hardened sidecar lock creation with `os.open(O_CREAT | O_RDWR | O_NOFOLLOW where available, 0o600)`; reject non-regular lock paths and POSIX lock files with group/other permissions.
- Source commit: `28e6ac59866ba3d99ae9c948d8b2cc068dae3d50`; source blob: `9a056d9166289458c1d27fc85d529bd34cd4812d`.
- Added a POSIX regression asserting the sidecar lock file is exactly mode 0600. Normalized imports in the test.
- Test commits: `26f983ca87984c154ede0c16bb10774cbfff4466` and `bcfadfd588c2b1759919470a37a230dee1b8cb2d`; final test blob: `805a668aa77090c5e9fb80c16b6e7fe495e36616`.
- Final exact-head CI must cover the complete sequence; earlier queued run on head `35e7f105...` does not validate these follow-up changes.
- Next: inspect current exact-head workflows and logs. If passing, add a process crash/partial-append boundary test; if failing, repair before any integration.


- Exact-head CI failure on pre-correction head `2e9a6c57e8df744a9367f89755c2df4e08690b91`: Python 3.11 and 3.13 Ruff both reported UP035 (Iterator must be imported from collections.abc); pytest was skipped. Logs: Push run `52892410020`, PR run `52892404388`.
- Corrected the import in source commit `6eca1aeefe586047dfdbc705668c8a8b0d852ff4`; final source blob `eb61c37727dab60a7f7dd54b71175f1b23f8d0b8`.
- Re-run exact-head Push and Pull Request CI; the prior failure is not evidence about the corrected head.


## 2026-12-31 — in-memory AuditLog idempotency repair

- Exact-head Push run 52892497191 and Pull Request run 52892499669 failed on head `9dffc9a5734d4d0a8093b27d2be097faabee1d68`. Ruff passed and CrewAI passed; both Python pytest jobs failed three existing in-memory conflict tests (changed action, entity and actor were not rejected).
- Root cause: `_reload_locked()` treated `path is None` like a missing file and cleared the authoritative in-memory entries and event index on every operation. This reset caused duplicate event IDs and changed payloads to be accepted.
- Source fix: for pathless/in-memory AuditLog instances, `_reload_locked()` now returns without clearing the instance-owned entries/index. File-backed missing-file behavior remains unchanged.
- Source commit: `4f9f16f4e6837921c17a1ccfb1ab907748259d69`; source blob: `44dcec43b6ce4b6b90c536bdb06e7a36fc88e8de`.
- Added an in-memory mixed record/record_once regression verifying duplicate returns False, changed payload raises, sequence remains contiguous and hash-chain verification succeeds.
- Test commit: `5135f0aa63379e9a6f34d37a46440156f4a1495c`; test blob: `2e112e1365d7a0ad6a87544aeea27c57b27acb6b`.
- Both source and test were fetched again from branch `chatgpt/audit-log-idempotent-event-delivery`; returned blob SHAs match the write results.
- New exact-head Push and Pull Request CI must complete before claiming the fix/tests pass.
- Next: verify new CI; inspect process crash boundaries in the audit writer. Keep the branch Draft/open and paper-only; no live orders, credentials, deployment, risk-policy change or merge.


## 2026-12-31 — reject non-regular audit log paths

- Hardened file-backed AuditLog startup/reload with `lstat()` and a regular-file check before reading; symlink and non-regular paths fail closed. This narrows path confusion but does not eliminate the lstat/read TOCTOU window; a protected directory remains required.
- Source commit: `95b045ffb42c8461a5833b0dd7e5fa53ddb573d8`; source blob: `c8ebc8b8cef6b0b90b42e8af08a1fffc1a0187d5`.
- Added POSIX symlink regression proving construction rejects the link and leaves the target unchanged. Test commit: `36548e922cc2cce9063c4e62072708f3e5f4f789`; test blob: `6e59b73837470c349df9d4c2e1babc11c1e45a01`.
- Exact-head Push and Pull Request CI must complete on the final head before claiming this test passes.
- Paper-only; no credentials, live orders, deployment, merge or risk-policy change.


## 2026-12-31 — descriptor-based audit log read hardening

- Verified prior exact head `d6b2c95bc3392f7831fc269343c3632540ead701`: Push run `52907103511` and Pull Request run `52907110584` both completed successfully.
- Replaced the audit JSONL read sequence (path `lstat()` followed by path-based `read_text()`) with `os.open(O_RDONLY | O_NOFOLLOW where supported)`, `fstat()` regular-file validation, and reading through the opened descriptor. This closes the prior lstat/read symlink substitution window on platforms supporting O_NOFOLLOW.
- Preserve missing-file initialization and the existing ValueError contract for symlink paths by translating ELOOP into a fail-closed ValueError.
- Source commits: `38b8ee5482a3474455038f0f05480c88b1d042a2` and `bae61b8307c604535a829efe2cfc086ecba1a346`.
- Exact-head CI for `bae61b8307c604535a829efe2cfc086ecba1a346` is pending inspection; no pass claim.
- Remaining limitation: append still uses a path-based open and needs the same descriptor/no-follow treatment. Windows lacks O_NOFOLLOW on common Python builds; the regular-file fstat check still applies but a path substitution race needs platform-specific handling.
- Next: secure append with O_APPEND/O_CREAT and O_NOFOLLOW where available; preserve file permissions, fsync and uncertain-write latch; add regression tests and inspect exact-head CI.


## 2026-12-31 — no-follow audit append and descriptor read

- Exact-head CI for prior head `d6b2c95bc3392f7831fc269343c3632540ead701` passed: Push run `52907103511`, Pull Request run `52907110584`.
- Replaced path-based audit JSONL read with `os.open(O_RDONLY | O_NOFOLLOW where available)`, `fstat()` regular-file validation, and descriptor-backed reading. Symlink ELOOP is translated to the existing fail-closed ValueError contract.
- Replaced path-based append with `os.open(O_WRONLY | O_APPEND | O_CREAT | O_NOFOLLOW where available)`, descriptor-backed regular-file validation, flush and fsync. The uncertain-write latch is preserved for all append failures.
- Added a regression that substitutes a symlink after reload and proves append refuses it without changing the target.
- Source commits: `38b8ee5482a3474455038f0f05480c88b1d042a2`, `bae61b8307c604535a829efe2cfc086ecba1a346`, `8aa2e243ea2b4813db50817ffb2ed2495d3c2f0e`, `ea1d5675669ba4136e3a09b13f88f11c36665036`.
- Regression commit: `81e1669089cb797c5f0ba612af0008e06a9a8b04`.
- Exact-head CI for the new source/test head is pending inspection. No test-pass claim.
- Portability limit: on platforms without O_NOFOLLOW, fstat still rejects non-regular descriptors, but an adversarial path replacement race cannot be fully excluded with this implementation. Protected directory ownership remains required.
- Next: verify current exact-head Push and PR CI; inspect all failure logs; if green, compare PR #118 outbox acknowledgements and SQLite/JSONL crash windows. Keep PR Draft/open.

## 2026-12-31 12:48 IST — mixed multiprocess audit append regression

- Rechecked PR #179 head `03f2c456a993d519b8640cee2df54cfbc9a0089d`: Push run `52915231646` and Pull Request run `52915236965` both completed successfully.
- Added a mixed-operation process regression: 24 independent processes/instances interleave `record()` and `record_once()` against one JSONL file; the test asserts 24 contiguous sequence numbers, 12 unique event IDs and a valid reloaded hash chain.
- Test commit: `3a672698577920357d26622ccf62705a1195ddf8`; test blob: `4763ef639a6bbad8fe54c2535029e6c60a49f8b3`.
- Exact-head Push and Pull Request CI for the new commit must complete before claiming this test passes.
- This tests advisory-lock serialization on the current runner filesystem; it does not prove semantics on unreliable network filesystems or provide a transaction spanning SQLite outbox and JSONL.
- Next: verify exact-head CI; then inspect PR #118 outbox claim/ack transitions and test crash-after-JSONL-append-before-SQLite-ack idempotent recovery.
- Paper-only. No live orders, credentials, deployment, merge or risk-policy change. Preserve human YES/NO, independent Risk Guardian veto, kill switch, ₹20,00,000 paper capital and 0.5% planned per-trade risk inclusive of estimated costs.

## 2026-12-31 12:58 IST — mixed-process audit CI verified

- Current PR #179 head before this ledger-only checkpoint: `b01eda929b466a989511b5247fa934aa42b6e559`.
- Exact-head Push run `52922481450`: CrewAI, Python 3.11 and Python 3.13 all completed successfully.
- Exact-head Pull Request run `52922487963`: CrewAI, Python 3.11 and Python 3.13 all completed successfully.
- Mixed multiprocess regression test commit `3a672698577920357d26622ccf62705a1195ddf8`; test blob `4763ef639a6bbad8fe54c2535029e6c60a49f8b3`.
- Ledger records the exact-head evidence; ledger-only commit follows. The next exact head requires its own CI run.
- Independent review found PR #181 and stacked PR #118 define incompatible `audit_outbox` schemas and different `enqueue_in_transaction` call signatures. Do not combine them as-is. PR #181's PaperBroker calls the event_id-first API; PR #118's API is event-dict-first and adds lease columns. Reconcile to one canonical schema/API before integration.

## 2026-12-31 13:49 IST — fail closed on audit-log disappearance

- Source commit: `65838f375abaf01e2c7f211b1f00dcbd6284163e`; source blob: `eb89ecc81a89be5183afa71b8e765eda88ad482f`.
- If a file-backed AuditLog instance has already loaded entries and the JSONL path subsequently disappears, reload now latches the instance read-only and raises ValueError rather than treating the missing file as a new empty log. This prevents silent sequence/history reset and accidental recreation.
- Regression commit: `e42c5b9c1a932190b9ea4b251cc1f15c3ae4001e`; test blob: `f3d9cd5cfbc4249646f2c20cd1d02d41024475fe`. The test records an event, unlinks the file, verifies the next append fails closed, and verifies a later ordinary record cannot recreate it.
- These two writes are on existing Draft PR #179 branch `chatgpt/audit-log-idempotent-event-delivery`; no duplicate PR created.
- Exact-head CI for the new source/test commits has not yet been observed. Do not claim tests passed until Push and Pull Request workflows complete on the final head.
- Limitation: an external deletion before any event has been loaded remains indistinguishable from a never-created empty log; protected directory ownership and deployment filesystem controls remain required.
- Next: update this ledger, verify the resulting head and exact-head CI, then inspect PR #118 lease/ack state transitions and crash-after-append-before-ack recovery. Keep paper-only and Draft/open.

 
## 2026-12-31 14:45 IST — reject deletion of an observed empty audit log

- Closed a gap in missing-file detection: an empty JSONL file successfully opened during initialization is now tracked as observed, so deleting it before the first event is still an integrity failure rather than indistinguishable from a never-created file.
- Source commit: b61b9e4984a08f91066fb01c8c24dfada19f1369; source blob: affb4695293d865f4b1d63ed812523c1369a223f.
- Regression commit: f2aa0f3697f8f3c6110ee200e12ad492fa414d8a; test blob: 18ecf4cb565ad6a5e44651c87305de07d14a59c5.
- The regression initializes an empty file, deletes it, verifies record_once raises and latches read-only, then confirms record cannot recreate the path.
- Exact-head CI must be checked on the final ledger head; no test-pass claim is made for this increment.
- Next: inspect exact-head Push and Pull Request runs; then review crash-after-JSONL-append-before-SQLite-ack in PR #118 and design canonical outbox API migration without changing PaperBroker's transaction contract.
- Paper-only. No live orders, credentials, deployment, merge or risk-policy change.


## 2026-12-31 15:42 IST — exact-head CI repair: empty-file regression fixture

- Inspected exact-head Push run 52937999693 and Pull Request run 52938007572 for head 82114e1d628b901362ecf18a9838633c6497676f. Both Python jobs failed the new test `test_empty_observed_audit_file_cannot_be_deleted_and_recreated`; CrewAI passed and Ruff passed.
- Failure evidence: test asserted the path existed immediately after `AuditLog(path)`, but constructor intentionally opens existing paths without creating an empty file. This was a faulty fixture, not a demonstrated production failure.
- Corrected the test to explicitly `path.touch()` before constructing AuditLog, so the test now exercises deletion of an actually observed empty file.
- Test commit: `81689d3fe6d861d76d1987d490985988707ba0ca`; verified test blob: `231474e34eb334d37c3905a730ef1c10da3364d9`.
- Latest head after this test commit: `81689d3fe6d861d76d1987d490985988707ba0ca`. Exact-head Push and Pull Request CI must complete before claiming success.
- Existing AuditLog constructor semantics remain unchanged: it does not create a missing file until first append. The regression explicitly creates an empty file before observing/deleting it.
- Next: inspect exact-head CI; if passing, add process-crash recovery coverage around JSONL append and SQLite acknowledgement. Keep PR #179 Draft/open and paper-only.


## 2026-12-31 16:48 IST — exact-head Audit Outbox CI recheck

- Current PR #179 head observed from GitHub PR metadata: `0d5ad12740d488b92b6663cd2fb30af5c1c60a97`.
- Exact-head Push workflow run `52945934976`: completed successfully; jobs `test (3.11)`, `test (3.13)`, and `crewai` all passed.
- Exact-head Pull Request workflow run `52945942248`: completed successfully; jobs `test (3.11)`, `test (3.13)`, and `crewai` all passed.
- This evidence applies to `0d5ad127...` only; later commits require new exact-head checks.
- PR #179 remains Draft/open and based on main. No merge or production action.


## 2027-01-01 15:42 IST — reject symlinked audit process-lock path

- Added POSIX/O_NOFOLLOW regression `test_audit_process_lock_refuses_symlink_substitution`: create a protected target, replace the expected sidecar lock path with a symlink, and assert AuditLog construction fails with ELOOP before creating or modifying the audit JSONL file.
- Test commit: `02343393af0b856f95e501c907bcaab4758f4e38`; test blob: `f5abd4ae6baa946d8790f42cfa8a80bc76c9d523`.
- This covers the existing `O_NOFOLLOW` lock-file open behavior; it does not change the production lock protocol. The test is POSIX-specific and skipped where `O_NOFOLLOW` is unavailable.
- Exact-head Push and Pull Request CI for the final ledger head must be checked before claiming success.
- Next: inspect CI and PR #179 association, then continue with outbox acknowledgement/crash-window recovery. SQLite and JSONL remain separate durability domains; no distributed exactly-once claim. Paper-only; no live orders, credentials, deployment, risk-policy change or merge.

## 2027-01-01 17:44 IST — conflicting cross-process audit retry regression

- Added `test_record_once_conflicting_cross_process_payload_fails_closed` to the existing AuditLog PR branch.
- Two independent processes race to append the same event ID with different immutable entity payloads. The process lock and reload-under-lock protocol must permit exactly one append and reject the conflicting retry with `ValueError`.
- The reloaded JSONL chain must contain exactly one record for that event ID and verify successfully.
- Test-only change; no production behavior or audit protocol changed.
- Exact-head Push and Pull Request CI must complete before claiming the regression passes.
- Next: inspect both workflow results and failure logs; then reconcile PR #118 outbox append/ack crash windows with AuditLog record_once. SQLite and JSONL remain separate durability domains; no distributed exactly-once claim.
- Paper-only; no credentials, live orders, deployment, risk-policy changes or merge.


## 2027-01-01 18:46 IST — in-memory AuditLog idempotency CI repair

- Inspected exact-head Push run `52892497191` and Pull Request run `52892499669` for PR #179 head `9dffc9a5734d4d0a8093b27d2be097faabee1d68`.
- Both workflows failed the same three tests (changed action/entity/actor); Ruff and CrewAI passed. Root cause: `_reload_locked()` cleared the in-memory event index when `self._path is None`.
- Source fix: preserve in-memory entries/index for pathless AuditLog; only reset indexes for a missing file-backed path.
- Source commit: `745f9423575be421fe5bd737670e6ca111192247`; source blob: `5e26fcb70e2263240ec7b90ad2f93f699028b6fd`.
- Added an explicit in-memory duplicate retry regression.
- Test commit: `62ad3e03015edf74cca039dda654a38db867708d`; test blob: `5cb59b370df38191ebeb4e35d0dcb754c3f9cded`.
- Next: append this checkpoint, verify all final blobs, and inspect exact-head Push/PR CI. Do not claim pass until both workflows finish.


## 2027-01-02 — AuditLog idempotency reconciliation
- Re-fetched `src/akhand_arth/audit.py` from branch `chatgpt/audit-log-idempotent-event-delivery`; current blob `5e26fcb70e2263240ec7b90ad2f93f699028b6fd`.
- Source inspection confirms `_reload_locked()` returns without clearing `entries` or `_event_entries` when `self._path is None`; the earlier in-memory idempotency defect is already fixed on this branch. Do not duplicate the source change.
- Current PR checkpoint recorded as `03f2c456a993d519b8640cee2df54cfbc9a0089d`.
- Exact-head Push workflow `52915231646`: completed successfully.
- Exact-head Pull Request workflow `52915236965`: completed successfully.
- Both workflows are successful on the exact head. This supersedes the stale prior checkpoint claiming that no exact-head runs were available.
- This PR's branch remains subject to full diff/mainline reconciliation; no wholesale integration. JSONL and SQLite remain separate durability domains; partial trailing JSONL corruption stays fail-closed and is not automatically repaired.
- Paper-only; no live orders, credentials, deployment, risk-policy changes or merge. Preserve human YES/NO, independent Guardian veto, kill switch, ₹20,00,000 paper capital and 0.5% planned per-trade risk including estimated costs.

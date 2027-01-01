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

## 2027-01-01 18:46 IST — malformed persisted audit record validation

- Fresh-main branch: `chatgpt/audit-verify-malformed-records-2027-01-01`.
- Hardened `AuditLog.verify()` to return False for non-object entries, missing required chain fields, non-integer sequence values (including booleans), invalid prev/hash types, and hash serialization errors. Constructor continues to fail closed with its documented ValueError.
- Source commit: `39687beb4312834fbce109e553292627944f573e`; source blob: `4492732bff4f98c95ec4e28937a063f2180ce0b0`.
- Added parameterized persisted-record regression cases: missing fields, boolean sequence, invalid prev type, absent hash, list and string records.
- Test commit: `6b0d9d8e38f65ef3a63dcc00e9cb7fab2c16bde1`.
- Exact-head CI not yet checked; do not claim tests passed.
- Separate finding: PR #179 exact head `9dffc9a5734d4d0a8093b27d2be097faabee1d68` Push run `52892497191` and PR run `52892499669` both failed in three in-memory `record_once` conflict tests. Root cause: `_reload_locked()` clears in-memory entries whenever `self._path is None`, so each call loses the event index. This requires a targeted fix on PR #179's actual branch after confirming its head branch name; do not transplant the PR wholesale because its diff is heavily diverged from main.
- Next: verify the fresh-main malformed-record branch's final file SHAs and exact-head CI; then fix the in-memory `record_once` state-loss bug on the existing PR #179 branch and re-run both workflows.
- Paper-only. No credentials, live orders, deployment, risk-policy changes or merges.


## 2027-01-01 19:44 IST — strict JSON numeric audit validation

- Extended AuditLog parsing to reject non-standard JSON constants (NaN/Infinity) through a strict `parse_constant` handler.
- Canonical hash serialization and record writes now use `allow_nan=False`; non-finite detail values fail before append.
- `verify()` also treats recursion errors during canonical serialization as invalid persisted evidence.
- Added regressions proving malformed non-standard numeric JSON is rejected without modifying original file bytes, and non-finite new details do not append or create a file.
- Source commit: `e725c8837f8ae49bb1b1a8721e68a57110ec5ad8`.
- Test commit: `5a7961389b65eb29b4fe0695da8a912ddc78fedb`.
- Exact-head CI not yet observed for this update; no pass claim.
- Next: fetch final source/test/ledger blobs, record exact head, inspect CI; separately fix PR #179 only after its massive unrelated deletion diff is safely isolated from main.
- Paper-only. No credentials, live orders, deployment, risk-policy changes or merges.


- Additional positive-control regression: finite numeric detail values survive append/reopen and retain hash-chain verification.
- Positive-control test commit: `b777cb231a0ed6a2c24492fc27a8d2b72ef484ed`.
- Final exact-head verification and CI are pending at the time of this ledger update.


## 2027-01-01 20:47 IST — expanded non-standard JSON constant coverage

- Expanded persisted audit JSON regression from NaN alone to NaN, Infinity and -Infinity; each case asserts rejection and byte-for-byte preservation of the original file.
- Test commit: `eb7acd633cb996be9675084747e7dee25ecac2d1`.
- Test blob re-fetched and verified: `d0e9925259dd9b519bf6d9534497dcf89440c737`.
- Exact-head CI for this new commit is pending; prior successful runs on head `8692abdac2aba786b83e46bfec77143c07728324` do not certify this update.
- Next: inspect both exact-head workflow events and job results; then continue with the in-memory AuditLog idempotency defect on PR #179 only after reconciling its actual current head and branch diff.
- Paper-only; no credentials, live orders, deployment, risk-policy changes or merge.


## 2027-01-01 21:44 IST — malformed JSON framing regression

- Normalized JSON syntax failures (truncated and blank JSONL records) to the documented fail-closed AuditLog corruption ValueError.
- Added regressions asserting the original persisted bytes remain unchanged for truncated object, truncated field, empty line and whitespace-only line.
- Source commit: e908f56cb24fbc87095c72dc31a0c9c8491a6f23; source blob: 8ea6a38ab060545a66b538762cc511f492ae2d02.
- Test commit: eef31040f557ed5a7f0e161cc965ccad4e9bdea3; test blob: a50a0a39887a8b5b603fc92e70531f59ea75690d.
- Exact-head CI is pending; prior green CI on d72b12a13d09078986cc8a255fea2b0d1703d30f does not certify these changes.
- Next: inspect exact-head Push and Pull Request workflows, then resume issue #107 nonce/order atomicity review. Keep PR #188 Draft/open.
- Paper-only. No credentials, live orders, deployment, risk-policy changes or merge.


## 2027-01-01 21:44 IST — CI failure correction

- Exact-head Push run `53164402056` and PR run `53164407020` failed on Python 3.11 and 3.13 with the same assertion: an empty file was expected to be corrupt, but existing AuditLog semantics intentionally treat a zero-byte file as an empty log.
- Truncated JSON and whitespace-only lines are malformed and remain covered. Removed only the incorrect empty-file rejection expectation and added a positive-control regression that a zero-byte file opens as a valid empty log.
- The production JSONDecodeError normalization remains unchanged.
- Corrective test commit: `19a6b5754951dcba34cc9a1b1a2900b1d0eda214`; test blob: `e9f848922f68f87f9ba1b954737d725bfafe3af2`.
- New exact-head CI must be inspected; the failed prior head is not green. No pass claim until both workflow events complete.
- Paper-only; no live orders, credentials, deployment, risk-policy change or merge.


## 2027-01-01 22:47 IST — exact-head CI correction follow-up

- Inspected failed Push run 53164641783 and Pull Request run 53164643654 on commit e2ca81ce6ff695be1980423a8d3099f7dd45548e.
- Both Python 3.11 and 3.13 jobs failed only in `test_audit_log_rejects_invalid_json_without_rewriting_file[]`: the parameter list still contained an empty string, although empty files are intentionally accepted as valid empty logs. CrewAI passed in both workflows; coverage was 90.15%.
- Corrected the parameter list to retain truncated JSON and an actual whitespace-only line while removing the zero-byte case; the separate empty-file positive-control test remains.
- Test commit: 2cc506b5103533068e03e570c9235f73ebdc3fad; test blob: f9e48e9f1038aa3819ce1b48e223d65bae71adec.
- Exact-head Push and Pull Request CI for this correction must be rechecked; no pass claim yet.
- Next: verify the exact new head CI; then continue issue #107 atomic nonce/order acceptance review and PR #118 outbox crash-recovery tests.
- Paper-only; no credentials, live orders, deployment, risk-policy change or merge.


## 2027-01-01 23:42 IST — invalid UTF-8 audit record handling
- Normalized UnicodeDecodeError from persisted JSONL reads to the documented fail-closed AuditLog corruption ValueError.
- Added a regression with invalid UTF-8 bytes and verified the test asserts byte-for-byte preservation of the original file.
- Source commit: 3095212d393ae8b383c29b59b93a0d471177ce9d; source blob: c0503f9c08d3db2a89da1643257020c8574a68eb.
- Test commit: f2d45ddddabdb40e51ee29fab2b2b822524e2f94; test blob: 0f4e6657cbaa40ebfe103b3133e46d086656c968.
- Exact-head Push and Pull Request CI for the resulting branch head must be checked before claiming success.
- Valid empty-file semantics and non-standard JSON constant rejection remain unchanged.
- Paper-only. No credentials, live orders, deployment, risk-policy changes or merge.

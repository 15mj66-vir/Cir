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

## 2026-12-28 — SQLite usage-budget bootstrap connection lifecycle
- Main-based branch: `chatgpt/sqlite-usage-budget-init-close`, created from main `c3be25191128c9ba0010236bf3401f06fdd0c7f2`.
- Source commit `e9e3bd5e49bf6560dc980d216e6cc4183bf77a0f`: SQLiteUsageBudget schema bootstrap now wraps the connection in `contextlib.closing` and retains the connection transaction context, because sqlite3.Connection's context manager commits/rolls back but does not close the handle.
- Test commit `64dc20b2f9ee7c95af70a2b74c294a92793c4fd9`: tracks the bootstrap connection and asserts it is closed after construction.
- Verified source blob `39683a897b36f074389c0310e4a46b430e9f5036`; test blob `94b94018ea1a364ec44f637aff2fc0f1ad6b7a09`; both re-fetched at the test commit.
- No local test execution is claimed. Exact-head CI must verify Python 3.11, Python 3.13 and CrewAI.
- Motivation: PR #113's Python 3.13 CI logs emitted ResourceWarning for unclosed SQLite connections; this source audit found SQLiteUsageBudget.__init__ used a connection context manager without explicit close. The warning attribution in pytest was indirect, so this fix addresses a confirmed lifecycle defect but does not yet prove it was the sole warning source.
- Next: inspect exact-head CI and add close/rollback coverage for bootstrap exceptions if needed. No broker, trading, or risk behavior changed.

## 2026-12-28 — SQLite bootstrap failure-path close regression
- Test commit `61aaf509c76e652d7cc4366532002a0ecf0ac3c0` adds a failure-injection regression: pre-create a conflicting SQLite view, force schema bootstrap to raise, then assert the connection was still closed by `contextlib.closing`.
- Test blob `fabddcbb008d23004132439687da8e2058611989` returned by GitHub; exact-head refetch and CI remain required.
- This covers cleanup on an exception after connection acquisition, complementing the successful-bootstrap close test. No broker, trading or risk behavior changed.
- Next: inspect exact-head Push and PR CI; if SQLite's conflict error differs across supported versions, adjust the assertion to the stable exception contract. Paper-only; no live orders, deployment, merge or risk-policy change.


## 2026-12-28 — SQLite bootstrap failure-injection test correction
- Exact-head Push runs 52186768687 (Python 3.11) and 52186760673 (Python 3.13) failed because a pre-existing SQLite view does not make CREATE TABLE IF NOT EXISTS fail; SQLite correctly treats the object as already present. This was a faulty test injection, not a production-code failure.
- Replaced the view collision with a SQLite authorizer that denies SQLITE_CREATE_TABLE, deterministically raising sqlite3.DatabaseError: not authorized after the connection is acquired.
- Test commit: 346847631018ae1fd32c3728ea9374e8bf14f7c0; test blob: ae45c4b165c7f06454a7ab98781f2629f7e789bc.
- This verifies the contextlib.closing cleanup path when schema creation raises. Exact-head CI for this correction remains required; no test-pass claim.
- Next: inspect exact-head Push and PR workflows, then address remaining Python 3.13 provider-gateway ResourceWarnings separately using allocation evidence. No broker, trading or risk behavior changed.

## 2026-12-28 — Atomic SQLite usage-budget schema bootstrap
- Test commit `262319be6be432f03844fb9db3c8f4992caa29cf` adds second-DDL failure injection: deny creation of `usage_charges` after `usage_reservations` creation, then verify the connection is closed and no partial schema remains.
- Source commit `8c257d3081052bad8ad0ad5fd2e540b5b6bfe431` explicitly begins an IMMEDIATE transaction around both schema DDL statements. This is required because SQLite DDL is not implicitly transactional; connection context management alone does not guarantee rollback of earlier DDL.
- Test blob: `0aa071367100342d51f0ca4a12348db1a272f03c`; source blob: `481e3e3c0b9baa6d99c5e826075e32d36e533a1b`.
- Exact-head CI has not yet been observed for the resulting branch head. No test-pass claim.
- Next: re-fetch source/test/ledger at the final branch head, inspect exact-head Push and PR CI, and repair any failures. This is local SQLite schema initialization only; no broker, trading or risk behavior changed.


## 2026-12-30 — close bootstrap connection when WAL setup fails
- Test commit `1dbf07de627c7b0897f633a607c6450815e0cdc0`; test blob `fc8206aa0de5a096ce3c7b8b13f87b02823acf43`.
- Added a SQLite authorizer failure injection for the initial `PRAGMA journal_mode=WAL` call. The test asserts that the bootstrap connection is closed even when failure occurs before schema DDL begins.
- This covers the outer `contextlib.closing` boundary independently from the existing schema-creation failure tests.
- Exact-head Push and Pull Request CI must be checked for the updated branch head; no pass is claimed yet.
- No broker, trading or risk behavior changed. Paper-only controls remain unchanged; no credentials, live orders, deployment or merge.

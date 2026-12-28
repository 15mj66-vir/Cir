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
- This is the file-side idempotency primitive for an at-least-once SQLite outbox. It does not make SQLite and JSONL a distributed atomic transaction; callers must retain durable outbox intent and retry/ack semantics.
- Paper-only. No live broker actions, credentials, deployment, merge or risk-policy changes. Preserve human YES/NO, independent Risk Guardian veto, kill switch, ₹20,00,000 paper capital and 0.5% planned per-trade risk inclusive of estimated costs.
- Next: reconcile PR #118/#125 outbox and latch dependency closure onto a fresh main branch, then exercise crash-between-append-and-ack behavior against this primitive.


## 2026-12-28 — JSONL terminator correction

- During post-write verification of PR #179, source inspection found the new idempotent append path emitted a literal backslash-n sequence rather than a line-feed. This would make a subsequent JSONL reload fail after multiple records.
- Corrected the append terminator to a real newline and strengthened the restart regression to assert one physical line per event before and after a second append.
- Newline source correction commit: `7cd750d1ed367eb24344d4bf758c22a50f313ce2`; line-boundary test commit: `37f78cceb3f7596b50f1c0b427211a26d3e03528`; correction ledger commit: `be3d113aed0411bd2eb34890ae47afacc17ba20f`.
- This is an explicit correction to the initial PR #179 implementation; earlier source blob is superseded. SQLite/JSONL remain separate durability domains; no distributed exactly-once claim.

- Follow-up performance commit: `598b537edec6b73d17d3bbc15082833fc900b76c` maintains an in-memory event-ID set rebuilt from the verified file on startup, avoiding a full history scan for every outbox retry. This remains process-local; concurrent writers in separate processes require external serialization.

## 2026-12-28 — duplicate event-ID chain integrity

- `AuditLog.verify()` now rejects empty, non-string, or repeated `event_id` values in an otherwise hash-valid chain. This prevents a crafted/replayed duplicate identifier from being silently collapsed into the startup in-memory set.
- Source commit: `0bfa6c2f6b458c6b703af357907c6976afbd2b6a`; regression test commit: `4c2a59fad40324d10afb4f3fedd67ad069ad6ba2`.
- Test builds a second record with the same event ID, correct sequence/prev link and recomputed hash; startup must fail closed.
- Exact-head CI for the resulting branch head must be checked before claiming test success. This does not provide cross-process file locking or a distributed SQLite/JSONL transaction.
- Next: recheck PR #179 exact-head Push and PR workflows, then selectively port the transactional outbox/latch dependency closure from PR #118/#125 to a fresh main-based branch. Preserve paper-only controls.

## 2026-12-28 — duplicate-ID regression fixture correction

- Exact-head Push run `52274220346` and PR run `52274227425` failed on the new duplicate-event-ID regression in both Python versions; Ruff and CrewAI passed.
- Logs showed the fixture wrote literal backslash-n characters, so JSON parsing failed with `Extra data` before the duplicate-ID verifier was exercised.
- Corrected the fixture to write physical newline delimiters. Test correction commit: `24cb172e19fc76ea161ae0473bad2dfd69a71ada`.
- New exact-head CI must be checked; no pass claim until both workflows complete.

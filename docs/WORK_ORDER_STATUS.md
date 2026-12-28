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

## 2026-12-28 — Strategy Registry lookup contract hardening

- Updated `StrategyRegistry.resolve()` to reject non-`EntityKind` filters and non-text lookup keys with explicit `ValueError` messages, matching the validation contract used by `list_entities()` and `list_evidence()`.
- Added regression coverage for a string kind and integer alias; no database query is issued for malformed inputs.
- Branch: `chatgpt/strategy-registry-mainline-consolidation`; base remains the fresh-main integration branch for PR #180.
- Exact source/test/ledger CI must be rechecked at the resulting head. Earlier green CI at `d6d49a1eaba5d66d62094e807e1c090d428379ef` does not cover these edits.
- Paper/research only. No execution or risk-policy changes.


## 2026-12-28 — Strategy evidence duplicate-ID preservation

- Strengthened duplicate evidence run-ID regression: after a conflicting second insert is rejected, assert the original evidence row remains intact with its original stage and outcome.
- Verifies uniqueness rejection cannot overwrite or mutate previously recorded evidence.
- Branch: `chatgpt/strategy-registry-mainline-consolidation`; see the test commit immediately preceding this ledger update.
- Exact-head CI must be checked after both commits; no pass is claimed here.
- Paper/research only; no trading execution or risk-policy changes.


## 2026-12-28 — Strategy registration rollback completeness

- Strengthened alias-collision rollback coverage to assert the failed entity leaves no strategy_version or strategy_provenance rows, in addition to no strategy_entity row and preserving the original alias owner.
- This verifies all related inserts roll back together after an alias conflict.
- Test commit: `fbceb3c90e6ab7388b332b1762ede4e23ca4a29a`.
- Exact-head CI must be rechecked after this commit; no pass is claimed.
- Paper/research only; no execution or risk-policy changes.

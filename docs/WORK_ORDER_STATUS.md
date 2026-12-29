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

## 2026-12-28 — PR #177 exact-head CI repair checkpoint
- Exact head `a42b5b0117a12e0808c2dcff86bb5d0d05b3aa34` failed both Push run `52223305683` and Pull Request run `52223316439`.
- Both Python 3.11 and 3.13 jobs failed at Ruff before pytest; CrewAI passed.
- Root cause: E501 in `tests/test_market_data.py` lines 114–115 (two 113-character parameter rows, limit 100).
- Corrected only test formatting by wrapping both rows; source semantics unchanged.
- Repair commit: `98842fd37b3be0a0f9ced541702ac8626c9ca869`; test blob `1898f49526b891658b61997efd8d23731bec96c9`.
- Latest exact-head CI must be checked for this repair commit; no pass is claimed yet.
- Next: verify CI; then inspect the current PR #113 head and reconcile strategy registry overlap before any integration.


## 2026-12-28 — finite market-data numeric validation
- Added `allow_inf_nan=False` to TradeEvent, QuoteEvent and DepthLevel Pydantic contracts so NaN and infinity cannot enter normalized price/quantity fields.
- Added regression cases for NaN, positive infinity and negative infinity on trade values, plus non-finite quote/depth values.
- Source commit: `b444506cb73cc90c03f9529ff1d31d3b40913d39`; source blob: `eddd66e57851f84d6a338571760d90f0d3b62295`.
- Test commit: `48ca731b2136c2b08cd9725dc06fe86ee3c1d42b`; test blob: `72ed9d514eb6c190284d337acbdab8b569a6ca1b`.
- Latest head after these changes must be re-fetched and exact-head CI checked. No pass is claimed for this new head.
- Prior PR #177 repair head `b52861231864100419c41cf73e1b0be18ee25926`: Push run `52229994000` and PR run `52230000794` completed successfully; Python 3.11, Python 3.13 and CrewAI jobs passed.
- Next: verify CI for the finite-value hardening, then reconcile PR #113 on a fresh main-based branch without merging.


## 2026-12-28 — freshness-window type validation
- Hardened `EventMetadata.assert_signal_eligible` to reject non-`timedelta` max_age values with a clear fail-closed ValueError instead of leaking a TypeError.
- Added regressions for None, integer and boolean freshness-window inputs.
- Source commit: `174c6308297bde07ffd1ea85aa2a46b2c0c095f1`; source blob: `d5cbb804ebfa9fac4d95026671903e1f012c8ed2`.
- Test commit: `16c29176966fa2857dffbe858c3395168c501616`; test blob: `bac43b5ce8df25404a3c8e4200963b3c2112bdac`.
- Previous head `c258e2a883906592e9776468dcbec9f38f3af723`: Push run `52237601075` and PR run `52237606590` were still in progress at last job inspection; both Python lint steps and Python 3.11 pytest had passed, Python 3.13 pytest and CrewAI were still running.
- New head requires fresh exact-head Push and PR CI; no pass is claimed.
- Strategy registry reconciliation: PR #112 and #113 both add the same two registry paths and are diverged. PR #112 head `6ba99e290a73f916a86ebf8a70ee22844c25a5b2` is 22 ahead / 50 behind main; PR #113 head `a6616de998a49c3d6faa2320effe64da492aa1d6` is 17 ahead / 22 behind PR #112. Avoid a duplicate registry PR; perform file-level consolidation.
- Risk integration: PR #118 head `d239f5e4a0c656561d22745955f4c68fab94870f` is 113 ahead / 17 behind main with broad paper/audit/latch overlap. PR #125 is stacked and states it consolidates to one EmergencyKillLatch. Selective port only; no wholesale transplant.


## 2026-12-28 — strict market sequence identifiers
- Changed EventMetadata.sequence_id to strict integer validation so booleans, numeric strings and floats cannot be silently coerced into sequence identifiers.
- Added regression cases for True, "7" and 7.0; these are malformed identity/order metadata and must fail closed.
- Source commit: 199a904945a445ca7c9837fc67bf6abb2d3f5ce7; source blob: 77d6427799db8fbde71fd6eec7097a1dd493d64e.
- Test commit: 9c1f9ae65ee52739ce8bcf1b4fbcd4961521573e; test blob: 9f55b6761eb199fe2b35ec12f319a76438d9c597.
- Prior head f6f16fcf192bc79990907db3ab8e898355d00dc9 had successful exact-head Push run 52237736007 and PR run 52237739195; Python 3.11, Python 3.13, Ruff, coverage-gated pytest and CrewAI all passed.
- New strict-sequence head requires fresh CI; no pass is claimed.
- Next: verify exact-head CI; then reconcile Strategy Registry PR #113/#112 and resume atomic Guardian/PaperBroker selective integration.


## 2026-12-28 — strict entitlement boolean validation
- Changed EventMetadata.entitled to strict Pydantic boolean validation. Truthy integers and strings such as 1, 0 and "true" must not be silently interpreted as verified licensing evidence.
- Added parametrized regression coverage for coerced entitlement values.
- Source commit: c58b3a112a6a256f7d6bd86f670bc281b3e372c4; source blob: ecb67fe0ad4469af33e1aa82aca22356ec64a131.
- Test commit: e2f6f38804efb509e9ea54390db678cad95f735e; test blob: ec7a76bf6ba3a545b56f4f379be2f6cbf71cb26f.
- Exact-head CI is pending for the new commits; no pass is claimed.
- Next: verify both Push and PR workflows on the final head; continue Risk Guardian/PaperBroker selective integration without changing paper-only controls.

# Broker API Latency Research & Benchmark Plan

**Status:** SAVED / RESEARCH INPUT — NOT A VERIFIED LATENCY RANKING  
**Captured:** 2026-12-20  
**Primary user-supplied source:** [Gemini shared conversation](https://share.gemini.google/86lj5krQzAVY)  
**Resolved shared page:** https://gemini.google.com/share/c8e22fd4045de71ed1afc6dc16a1a892?skid=4b3d1b18-c28f-4ce0-8451-98b96081080e

## 1. What was captured

The Gemini conversation compares Indian broker APIs and proposes Nubra, Kotak Neo Trade API, and FYERS as candidates for low-latency testing, alongside the user's existing DhanHQ and Angel One SmartAPI integrations. It emphasizes measuring p50/p95/p99 rather than relying on average latency, separating market-data delivery from order acknowledgement, and testing from the actual production-region network.

It also contains a sample HTTP RTT script. That script is **not adopted as-is**: a generic GET endpoint does not measure order-placement latency, and repeatedly calling an order endpoint would risk placing real trades. Any order-path test must use an officially supported UAT/sandbox or a broker-approved non-trading test route.

## 2. Evidence review: published claims vs measured facts

No independent, apples-to-apples public benchmark was found that proves a universal fastest broker. Vendor-published performance claims and rate limits are not comparable to measured end-to-end order latency.

| Provider | Officially published information found | Interpretation for this project |
|---|---|---|
| Nubra | Official API pages advertise low-latency execution; its documentation describes UAT and production environments, REST trading, WebSocket market data, and a recommended trading API rate around 10 operations/second. | High-priority UAT evaluation candidate; vendor claims are not an independent p50/p95/p99 benchmark. |
| Kotak Neo Trade API | Official page advertises under-50-ms execution and up to 10 orders/second; static-IP whitelisting is required for API order execution from 1 April 2026. | High-priority candidate; verify actual acknowledgement/fill timing, eligibility, static-IP and account requirements. |
| FYERS | Official support documentation lists Standard transaction/user-info limits of 10 requests/second, 200/minute and 100,000/day; Prime changes some minute/day limits. | Strong comparison candidate with documented throttling; no latency rank inferred. |
| DhanHQ | Official API page advertises sub-second execution, up to 25 orders/second, and a latency claim below 100 ms. | Existing integration baseline; published claims require local measurement. |
| Angel One SmartAPI | Official docs list cumulative place/modify/cancel order throttling of 9 requests/second and describe WebSocket market/order updates. | Existing integration baseline; measure order path and feed separately. |

### Official sources checked

- Nubra API overview and UAT/production documentation: https://nubra.io/products/api/docs/index.html and https://nubra.io/products/api/docs/rest-api-v3/
- Nubra rate-limit FAQ: https://nubra.io/products/api/docs/faq/rate_limits/index.html
- Kotak Neo Trade API: https://www.kotakneo.com/platform/kotak-neo-trade-api/
- Kotak static-IP rules: https://www.kotakneo.com/platform/kotak-neo-trade-api/static-ip-details/
- FYERS API rate limits: https://support.fyers.in/portal/en/kb/articles/what-are-the-fyers-api-rate-limits-for-standard-and-prime-plans
- DhanHQ API overview: https://dhanhq.co/trading-apis/
- Angel One SmartAPI docs: https://smartapi.angelone.in/docs

Published numbers can change. Re-check the broker's official documentation and account-specific entitlements before implementation.

## 3. Benchmark design to add to the execution intelligence layer

Run the same test harness from the intended deployment region and network path. Use only read-only calls for connectivity baselines and official UAT/sandbox for order-path tests.

Record each observation with:
- broker, API version, environment (UAT or production-read-only), endpoint class, region, timestamp, request correlation ID;
- DNS/TCP/TLS/connect time where observable, request-to-response RTT, HTTP status/error, retry/throttle response;
- market-data exchange timestamp, receive timestamp, feed type, sequence/cursor and reconnect/gap indicators;
- order submit request time, broker acknowledgement time, first status event, terminal status, and exchange fill time when available;
- instrument, segment, order type, payload size, connection reuse, concurrency and market regime.

Report sample count and error rate with p50, p90, p95, p99, max, and confidence/coverage notes. Separate:
1. DNS/TCP/TLS connection establishment;
2. REST read-only API RTT;
3. market-data feed delivery lag (exchange timestamp to local receive);
4. order submit-to-broker-acknowledgement;
5. acknowledgement-to-first-status and acknowledgement-to-fill;
6. cancel/modify acknowledgement and final state.

Do not call a provider fastest based only on a GET endpoint, a single test, average latency, or vendor marketing. Compare the same operation, same environment, same region, similar market windows, and equivalent order types. Record throttling and rejected requests; do not discard tail latency.

## 4. Safety and compliance gates

- Paper/UAT first. No live order is placed by this research module.
- No credentials, OTPs, access tokens, client secrets, cookies, account IDs, or personal data in source control or logs.
- Do not probe undocumented endpoints or bypass broker rate limits.
- Use official SDK/API versions and broker-approved UAT accounts.
- For live order routing, require separate operator approval, broker static-IP and authentication requirements, account entitlements, exchange segment permissions, and current SEBI/exchange retail-algo compliance review.
- This project remains paper-only until those gates are independently completed. No latency score can override the Risk Guardian, per-trade risk ceiling, human YES/NO approval, or kill switch.

## 5. Integration decision

Add Nubra, Kotak Neo, and FYERS as **candidate adapters for evaluation**, not as active broker connections. Keep DhanHQ and Angel One as existing integration baselines. The first implementation deliverable should be a broker-neutral latency telemetry contract and a UAT-only benchmark runner; adapter work follows only after official API contract and test-account readiness are verified.

**Current status:** research saved; no broker credentials connected, no API requests made to broker accounts, no benchmark run, no live trading enabled.

## 6. Code availability and implementation

The user's shared Gemini conversation includes a Python `requests` example that
measures GET-endpoint RTT and prints percentiles. That original example is
research material, not a safe order benchmark: it contains placeholder
credentials and must not be pointed at an order-placement endpoint.

A safer project implementation has now been added:

- `src/akhand_arth/broker_latency_benchmark.py` — HTTPS GET-only measurement,
  bounded sample count, timeout, percentile summary, and retained error counts.
- `tests/test_broker_latency_benchmark.py` — tests for percentile math,
  error accounting, GET-only call shape, and unsafe configuration rejection.

This is a read-only baseline utility, not yet a full multi-broker UAT runner.
It has not made network calls to broker accounts. Tests have been authored but
must be confirmed by CI before the module is considered verified.

## 7. Verified commercial comparison and preferred candidate (2026-12-20)

**Preferred candidate: Kotak Neo Trade API on the Trade Free Plan (TFP)** for
API-routed equity and F&O, subject to account eligibility and UAT validation.

Official Kotak pages state:
- API service/subscription fee is currently ₹0.
- API-routed orders on Trade Free plans have ₹0 brokerage per order; statutory
  exchange, SEBI, GST and other applicable charges remain.
- The API FAQ makes an exception for Bracket Order square-off legs, which can
  attract standard brokerage.
- Order placement limit is 10 orders/second. The product page advertises
  10,000 orders/day and average order execution below 50 ms; the latency is a
  vendor-published claim, not an independent measurement.
- Static IP whitelisting is required for order APIs; create the session from
  the same whitelisted IP. TOTP/session security is required.

Official sources:
- API product and limits: https://www.kotakneo.com/platform/kotak-neo-trade-api/
- API-specific brokerage FAQ: https://www.kotakneo.com/support/what-is-the-brokerage-for-using-neo-trade-api/
- Trade Free Plan eligibility/tariff: https://www.kotakneo.com/pricing/trade-free-plan/
- Static IP and session binding: https://www.kotakneo.com/platform/kotak-neo-trade-api/static-ip-details/
- Commodity API support: https://www.kotakneo.com/support/can-i-place-trades-in-currency-or-commodities/

**MCX caveat:** Kotak confirms MCX commodity F&O is supported through Neo Trade
API, but its commodity tariff page separately lists charges (including
age/plan-dependent terms). Do not assume the API zero-brokerage waiver covers
MCX until Kotak confirms the exact account + segment + API order tariff in
writing. Until then, keep DhanHQ as the existing MCX comparison baseline.

Comparison:
- DhanHQ: trading API access is advertised at ₹0, but Dhan's current tariff
  charges brokerage on intraday/F&O/commodity trades; market-data API pricing
  is separately advertised at ₹499. API free does not mean trades are free.
  Sources: https://dhanhq.co/trading-apis/ and https://dhan.co/pricing/
- FYERS: Standard API access is free, but current brokerage is charged per
  executed order (₹20 standard for F&O options; Prime ₹15), and Prime is a
  paid API tier. Sources:
  https://support.fyers.in/portal/en/kb/articles/does-fyers-charge-any-subscription-fees-for-trading-api
  and https://fyers.in/pricing
- Nubra: API and UAT access are advertised as free, with a vendor claim of
  sub-5-ms latency and 10 orders/second. Its public pricing page lists AMC,
  DP and other charges, but the accessible pricing evidence did not establish
  an unambiguous zero-brokerage tariff for every relevant segment. Treat the
  latency as a vendor claim and request the written segment-wise tariff.
  Sources: https://nubra.io/products/api/ and https://nubra.io/pricing

### Decision and activation gate

Use Kotak Neo as the preferred zero-brokerage API candidate for equity/F&O;
do not replace DhanHQ or activate any live broker route yet. First confirm
the user's eligibility for TFP, account-specific tariff, MCX API brokerage,
static-IP setup, and UAT order/status/cancel/reconnect behavior. Run the
benchmark only in UAT or with read-only endpoints. Live routing remains
disabled until explicit operator approval and compliance/security gates pass.

## 8. Critical correction after extended segment-level verification

The earlier recommendation must be narrowed. Kotak's official bulletin says
**MCX API orders are not allowed from 1 April 2026**. Kotak's current Trade
Free Plan page also states that commodity and currency brokerage is ₹10 per
executed order. Therefore Kotak Neo is not a suitable API route for this
project's MCX execution, regardless of its equity/F&O API brokerage offer.

- Kotak MCX API restriction: https://www.kotakneo.com/bulletins/api-orders-disabled-mcx-1-april-2026/
- Kotak current Trade Free Plan tariff: https://www.kotakneo.com/pricing/trade-free-plan/
- Kotak API page and equity/F&O zero-brokerage terms:
  https://www.kotakneo.com/platform/kotak-neo-trade-api/

Segment-specific decision:
- **Equity/F&O:** Kotak Neo is a preferred zero-brokerage API candidate, if
  the user's account is on an eligible Trade Free Plan. Statutory charges
  remain. The <50ms is a vendor claim, not measured.
- **MCX:** Do not route via Kotak API. Keep DhanHQ as the current MCX API
  baseline pending account tariff confirmation and UAT. Dhan's trading API
  itself is free, but brokerage applies and data APIs are separately charged.
  https://blog.dhan.co/support/platforms/dhanhq-api/what-are-the-available-api-subscription-plans-and-how-can-i-subscribe-to-them/
  https://dhan.co/support/platforms/dhanhq-api/what-are-the-api-rate-limits-for-dhan/
- **Nubra:** Promising UAT candidate; vendor advertises <5ms and UAT availability,
  but no independent latency test or verified segment-wise zero-brokerage
  schedule is established. Do not treat the latency claim or zero API fee as
  zero brokerage.
  https://nubra.io/products/api/
  https://nubra.io/pricing
  https://nubra.io/products/api/docs/faq/rate_limits/index.html

No universal fastest broker is proven. Final ranking requires same-region,
same-session UAT tests covering market-data delivery, order acknowledgement,
status, fills, cancel/modify, reconnect, throttling, and error rates.

## 9. Benchmark implementation hardening

The read-only benchmark summarizer now counts HTTP 4xx responses (including
429 rate-limit responses) as failed samples instead of successful latency
observations. The regression test explicitly includes HTTP 429. This corrects
a measurement-classification bug found during review.

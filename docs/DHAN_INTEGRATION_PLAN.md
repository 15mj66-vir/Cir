# DhanHQ Integration Plan — Akhand Arth Param AI

Status: design checkpoint only. No Dhan account session, credentials, market feed, or broker order route is connected by this document.

## 1. Integration boundary

Dhan is the first broker adapter target. Keep the broker-specific implementation behind provider-neutral contracts so Angel One can be added later without changing the decision, risk, or strategy layers.

- Market-data adapter: read-only quotes, depth, option-chain and historical data where the user's Dhan entitlements permit.
- Account adapter: read-only funds, holdings, positions and order status.
- Execution adapter: separate, disabled-by-default capability. It must not be reachable from agent reasoning or market-data code.
- Paper execution: continue to use Akhand Arth's internal PaperBroker. Do not treat Dhan Sandbox as a virtual-money/live-market paper-trading simulator.

## 2. Official Dhan references checked (20 Dec 2026)

- Developer documentation: https://docs.dhanhq.co/cloud
- API access and token generation: https://dhan.co/support/platforms/dhanhq-api/how-to-access-dhan-api/
- Order API usage: https://dhan.co/support/platforms/dhanhq-api/how-can-i-place-an-order-using-an-api-access-token/
- Sandbox purpose and limitations: https://blog.dhan.co/support/platforms/dhanhq-api/can-i-use-dhanhq-sandbox-for-paper-trading-with-virtual-money-and-live-market-data/
- API terms: https://dhan.co/download-centre-pdf/DhanHQ_terms_and_conditions.pdf

The official documentation describes Trading APIs for orders/account workflows and Data APIs for market data. Dhan's support page currently lists Data API at ₹499 + applicable taxes per month; confirm the live price and entitlement in the account before enabling data endpoints. The Sandbox is for testing API request/response and order workflows in a closed environment; Dhan explicitly says it is not a virtual-money paper-trading environment with live-market simulation.

## 3. Authentication and secret handling

1. The account owner generates an access token from Dhan Web → Profile → DhanHQ Trading APIs.
2. Store Dhan Client ID and access token only in the server-side secret manager (Floot project resources or deployment secrets).
3. Never place credentials in browser code, Git, logs, test fixtures, screenshots, prompts, or agent messages.
4. Add token expiry/rotation checks and a redacted health status. Never print the token.
5. Treat the current OTP web login as distinct from a verified API-token connection; do not infer API access from a browser session.

Suggested environment names (names only; values must be supplied through secret storage):
- DHAN_CLIENT_ID
- DHAN_ACCESS_TOKEN

## 4. Data flow

Dhan REST/WebSocket response
→ schema and instrument validation
→ timestamp/sequence normalization
→ source provenance and entitlement tagging
→ stale/duplicate/out-of-order checks
→ canonical MarketEvent / QuoteEvent / DepthSnapshot
→ FeedRouter
→ market intelligence and strategy research.

Reject order eligibility when data is stale, malformed, out of entitlement, missing required depth, or has an unresolved sequence gap. Store source event time and local receive time separately.

## 5. Execution safety boundary

The Dhan execution adapter must initially expose read-only account and order-status methods only. Order placement, modification, cancellation and position conversion remain unavailable until all of the following are true:

- Authenticated Dhan API access is verified in a non-production/sandbox workflow.
- Broker API contract, rate limits, supported order types and instrument identifiers are checked against current official documentation.
- Applicable SEBI/exchange/broker algo requirements and any required registration/approval are confirmed for this exact deployment.
- Deterministic risk gates enforce the configured 0.5% per-trade ceiling (₹10,000 on ₹20,00,000 paper capital), including estimated costs.
- Proposal hash, expiry and explicit human Yes/No approval are mandatory for each trade.
- Idempotency, order-state reconciliation, partial-fill handling, bounded retries, kill switch and audit logging pass fault-injection tests.
- Live execution remains separately disabled until the owner explicitly authorizes it after review.

Never claim that an API acknowledgement is a fill. Never automatically retry an uncertain order until broker order/position state is reconciled.

## 6. Implementation sequence

1. Add typed Dhan configuration and response models with strict validation and redaction tests.
2. Implement read-only authentication/health and account-state probes.
3. Implement instrument-master mapping and read-only REST quote/depth/history adapters, subject to entitlements.
4. Implement WebSocket feed lifecycle, reconnect/backoff, heartbeat, sequence-gap and stale-data handling.
5. Normalize responses into the existing market-data contracts and test with sanitized fixtures.
6. Verify the adapter in Dhan Sandbox for API workflow compatibility; separately validate market-data ingestion against entitled data. Sandbox does not replace the internal PaperBroker.
7. Run paper-only end-to-end tests through the existing approval and deterministic risk gates.
8. Only after compliance and owner review, consider a separately gated execution adapter.

## 7. Acceptance tests

- Missing, invalid, expired and rotated tokens fail closed; no secret appears in logs or errors.
- Unknown security IDs, unsupported segments and invalid lot sizes are rejected.
- Duplicate, stale, out-of-order and sequence-gap events are rejected or quarantined.
- Feed disconnect, timeout, rate limit and malformed payload do not create trade eligibility.
- Market-data entitlement failures are explicit and do not silently fall back to synthetic data.
- PaperBroker remains the only enabled execution target during this phase.
- A negative human approval, expired approval, mismatched proposal hash, risk breach or active kill switch blocks submission.
- No live order endpoint is called by unit or integration tests.

## 8. Current blockers

- No Dhan API token/client ID has been verified in the project secret manager.
- No Dhan resource is confirmed connected to the Floot project.
- Floot's daily build-action quota is exhausted; project source inspection and changes must wait for the account reset.
- No authenticated Dhan Sandbox test or entitled live-data test has been run.
- Compliance/Algo-ID readiness is not verified.

This plan is a work item, not evidence of a working Dhan integration.

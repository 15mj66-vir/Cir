# Live Trading Readiness Gate

## Current verified state

- The HTTP API created by `src/akhand_arth/api.py` is paper-only.
- The API exposes `/v1/paper/*` endpoints and the authenticated `/v1/live/readiness` evidence-assessment route; it has no live broker order-submission route.
- `/v1/live/readiness` evaluates the 14 named release gates and writes a secret-free readiness audit event. It cannot enable live mode or submit orders.
- `/v1/order-preview` builds a short-lived, authenticated, risk-bounded preview only after fresh market data passes the existing data-quality checks. It records a preview hash and audit event; it cannot submit or approve an order.
- The paper state endpoint reports `mode: paper`.
- The department worker credential is separate from the application bearer token and is not a Dhan credential.
- A successful GitHub CI run is software-test evidence only. It does not prove broker authentication, exchange connectivity, order permissions, or live-trading readiness.
- No Dhan live order has been submitted by this service.

## Activation must remain blocked

Do not add or enable a live order path until every gate below has verifiable evidence.

1. **Broker identity and permissions**
   - Confirm the Dhan account is the intended account.
   - Confirm API application status, allowed products/segments, order permissions, and current token expiry.
   - Keep API credentials in server-side secret storage. Never place them in browser code, source control, logs, chat, or screenshots.

2. **Environment isolation**
   - Separate paper and live configuration, credentials, base URLs, databases, and audit streams.
   - Require an explicit deployment-time live-mode flag and fail closed if any required live setting is absent.
   - Paper credentials must never authenticate against live endpoints.

3. **Order safety**
   - Require a fresh quote and instrument-master validation before order preview.
   - Calculate quantity from the user's maximum planned loss cap of 0.5% per trade, including estimated brokerage, taxes, fees, and slippage. Reject if costs cannot be estimated reliably.
   - Enforce exchange lot sizes, tick sizes, price bands, product restrictions, funds/margin checks, and maximum order/position limits.
   - Bind the user's YES/NO approval to an immutable order preview hash with a short expiry. Any changed field invalidates approval.
   - No unattended live order submission. Every trade requires explicit user YES approval.

4. **Operational controls**
   - Implement broker-side order/position reconciliation, idempotency keys, duplicate-order protection, timeout handling, partial-fill handling, and cancel/replace safety.
   - Provide an independently callable kill switch and verify cancellation of open orders plus controlled position handling.
   - Audit every preview, approval, rejection, submission, broker response, fill, cancel, and reconciliation event without storing secrets.

5. **Compliance and release**
   - Verify current broker requirements and applicable SEBI/exchange algo-trading obligations, including Algo-ID/registration where applicable.
   - Complete unit, integration, sandbox/paper, failure-injection, and operational runbook tests.
   - Require an explicit release review before any live deployment.

## Immediate next implementation milestone

The broker-neutral live-readiness evaluator and authenticated API route are implemented. A non-submitting `/v1/order-preview` route now checks fresh data, applies the 0.5% risk ceiling and dated cost schedule, returns a two-minute preview hash, and records an audit event. This is not yet an approval endpoint and cannot place orders. Add Dhan connectivity only behind a separately reviewed adapter after the account's API permissions and official integration requirements are verified.

## Status

**LIVE TRADING: DISABLED / NOT IMPLEMENTED**

**PAPER TRADING: EXISTING CODE PATH ONLY**

**USER APPROVAL: REQUIRED FOR EVERY TRADE**

This document is a release gate, not evidence that any broker connection or live-trading capability is active.

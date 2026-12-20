# Live Trading Readiness Gate

## Current verified state

- The HTTP API created by `src/akhand_arth/api.py` is paper-only.
- The API exposes `/v1/paper/*` endpoints and the authenticated `/v1/live/readiness` evidence-assessment route; it has no live broker order-submission route.
- `/v1/live/readiness` evaluates the 14 named release gates and writes a secret-free readiness audit event. It cannot enable live mode or submit orders.
- `/v1/order-preview` builds a short-lived, authenticated, risk-bounded preview only after fresh market data passes the existing data-quality checks. It records a preview hash and audit event; it cannot submit an order.
- `/v1/order-preview/{preview_id}/approval` binds one YES/NO decision to the exact preview hash, rejects mismatches, expired previews, and repeat decisions, and records the decision. Approval binding is deliberately non-executing; it does not create a broker order.
- Preview and decision state is stored in `order_previews.db` using SQLite WAL and full synchronous commits. Approval uses an atomic write transaction, so competing requests cannot both win; duplicate preview IDs, hash mismatches, expired previews, and replayed decisions are rejected. The ledger stores decisions only and never invokes a broker.
- The paper state endpoint reports `mode: paper`.
- The department worker credential is separate from the application bearer token and is not a Dhan credential.
- A successful GitHub CI run is software-test evidence only. It does not prove broker authentication, exchange connectivity, order permissions, or live-trading readiness.
- No Dhan live order has been submitted by this service.
- Authenticated `/v1/reconciliation/orders`, `/v1/reconciliation/orders/{client_order_id}/events`, and `/v1/reconciliation/orders/{client_order_id}` endpoints now expose the isolated reconciliation ledger for registering expected order IDs, ingesting broker observations, and reading reconciled state. They do not send broker commands or connect to Dhan.
- Broker-neutral reconciliation reducers and a durable SQLite event ledger validate acknowledgements, cumulative partial/full fills, cancel-pending/cancelled states, duplicate event IDs, timeouts, and contradictory observations. The authenticated reconciliation API ingests observations but does not send broker commands.
- A separate `PaperReconciliationAdapter` now mirrors PaperBroker submit, partial/full fill, and cancel state transitions into the ledger when explicitly configured. Its broker-order IDs are namespaced `paper:` and it is a simulator bridge only; it does not connect to Dhan or any external broker. The two SQLite stores are not one atomic transaction. On PaperBroker startup, restored simulator orders are replayed into the paper reconciliation ledger using deterministic event IDs; an already-recorded snapshot is idempotent, while a missing ledger observation is repaired from persisted paper state. Identity/quantity mismatches and contradictory observations fail closed through the paper kill switch. Failure-injection validation and production operational testing remain required.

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

The broker-neutral live-readiness evaluator and authenticated API route are implemented. `/v1/order-preview` checks fresh data, applies the 0.5% risk ceiling and dated cost schedule, returns a two-minute preview hash, and records an audit event. `/v1/order-preview/{preview_id}/approval` now binds one YES/NO decision to that exact hash, rejects expired/mismatched/replayed decisions, and records the outcome. Approval binding is durable across API restarts and serialized transactionally. It remains non-executing. The broker reconciliation reducer and durable event ledger are implemented. The API wires a paper-only adapter into PaperBroker; startup replay repairs the known cross-database crash window from persisted simulator state, and mismatches fail closed. Broker transport integration, end-to-end reconciliation against real broker responses, failure-injection validation, cross-service deployment validation, and a separately reviewed Dhan adapter remain outstanding.

## Status

**LIVE TRADING: DISABLED / NOT IMPLEMENTED**

**PAPER TRADING: SIMULATOR + OPTIONAL PAPER-ONLY RECONCILIATION ADAPTER**

**USER APPROVAL: REQUIRED FOR EVERY TRADE**

This document is a release gate, not evidence that any broker connection or live-trading capability is active.

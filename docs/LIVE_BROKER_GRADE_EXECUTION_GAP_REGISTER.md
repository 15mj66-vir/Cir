# Live-Broker-Grade Execution Architecture: Order Lifecycle Boundary

## Design target

The platform is being developed around the same lifecycle semantics required by
a real broker integration. Research and risk decisions must be converted into a
versioned order intent, approved, submitted through an adapter, acknowledged by
the broker, tracked through partial fills/cancel requests, and reconciled with
authoritative broker order and trade records.

## Implemented foundation

`broker_order_lifecycle.py` provides a normalized order/event contract and a
fail-closed state reducer for:

- client order identity and idempotency keys;
- broker order ID binding;
- submit, acknowledgement, partial fill, full fill, cancel pending, cancelled,
  rejected, expired, and unknown states;
- cumulative fill monotonicity and quantity bounds;
- fill-price validation and event timestamp ordering;
- refusal of late events after terminal state;
- a broker adapter protocol for submit, cancel, and order lookup.

A cancel request is not treated as a cancellation until the broker confirms it.
Partial fills are tracked as cumulative quantities; they must never be
mistaken for a full fill.

## Required live-grade controls still to implement

1. Broker-specific adapters for Dhan, Angel One, Zerodha, and Upstox, with
   official API contracts, auth refresh, rate limits, session expiry, and
   account/segment permissions.
2. Durable order-intent/outbox and broker-event inbox with unique idempotency,
   deduplication, replay protection, and crash recovery.
3. Streaming WebSocket events plus REST polling fallback and gap detection.
4. Exchange/broker order-book reconciliation, trade-book reconciliation,
   position and funds/margin reconciliation.
5. Pre-trade margin, freeze quantity, lot/tick/price-band validation, market
   hours, product type, and instrument-master version validation.
6. Execution quality: bid/ask spread, depth, market impact, partial-fill
   handling, latency, price collars, slippage budgets, retries only when safe,
   and cancel/replace races.
7. Realized costs and statutory charges from verified effective-dated sources;
   estimates must not be confused with actual contract-note charges.
8. Distributed kill switch, account-level exposure, daily loss controls,
   broker disconnect handling, credential vault, signed approvals, RBAC,
   immutable audit export, monitoring, alerting, and incident runbooks.
9. Compliance review, broker onboarding, exchange permissions, and required
   SEBI/algo controls before live order routing.

## Safety boundary

The current order lifecycle module is a deterministic local contract/reducer.
It is not a broker connection and cannot place orders. Existing proposal and
execution engine remain paper-only. No live broker credentials or live-order
route are embedded in this module. Production readiness must be demonstrated
with broker sandbox tests, fault injection, reconciliation, security review,
and explicit operator activation—not inferred from unit tests.

## Broker API latency evaluation (research saved 2026-12-20)

The user-supplied Gemini comparison has been preserved in
`docs/BROKER_API_LATENCY_BENCHMARK_AND_CANDIDATE_REVIEW.md`. Nubra, Kotak
Neo Trade API, and FYERS are evaluation candidates; DhanHQ and Angel One remain
the existing comparison baselines. Published vendor latency claims are not
treated as verified benchmark results.

Next engineering deliverable: a broker-neutral latency telemetry contract
and UAT-only benchmark runner. It must distinguish REST RTT, market-data
delivery lag, order submit-to-acknowledgement, status updates, and actual fill
timing; report p50/p90/p95/p99, errors, throttles, and sample coverage. Never
place live orders as a benchmark probe. No candidate is an active connection
or approved live route until its official API contract, UAT tests, account
entitlements, static-IP/auth requirements, and compliance gates are complete.

# Akhand Arth Param AI — System Architecture

Owner: DR. MAHAVIR JAKHAR
Status: Target architecture; component implementation must be verified in the live Floot project.

## System boundary
The Grand Master AI Trading Super Hub is one application composed of independently testable services and modules. This document describes intended boundaries, not proof that integrations are already live.

## Logical layers
1. **Experience layer** — dashboard, watchlists, scanners, strategy builder, paper-trading console, alerts, approvals, and administrative controls.
2. **API and orchestration layer** — authenticated endpoints, request validation, task orchestration, rate limits, and typed service contracts.
3. **Market-data layer** — NSE/BSE/MCX/broker adapters, instrument master, normalization, timestamps, provenance, entitlement checks, and stale-data gates.
4. **Microstructure layer** — canonical event sequence, trades/quotes/depth, order-flow features, replay engine, and synthetic scenario generator.
5. **Intelligence layer** — regime, sector, multi-timeframe, volatility, liquidity, demand/supply, and probability features.
6. **Research layer** — strategy registry, builder, payoff/Greeks/cost calculators, backtesting, walk-forward validation, and paper execution.
7. **Agent layer** — specialist agents, shared task contracts, independent review, evidence aggregation, disagreement handling, and model provider routing.
8. **Decision and control layer** — deterministic eligibility, portfolio risk, human approval, command engine, control engine, kill switch, circuit breakers, and execution permissions.
9. **Broker execution layer** — broker-specific adapters, order lifecycle, idempotency, fills, reconciliation, and safe cancellation/close workflows.
10. **Governance layer** — audit log, model/strategy versions, access control, observability, incident records, compliance evidence, and retention.

## Critical data flow
Market events -> validation and normalization -> feature computation -> strategy candidates -> independent agent review -> deterministic risk decision -> human Yes/No approval -> broker/paper adapter -> order/fill reconciliation -> audit and monitoring.

Any failed or stale upstream gate must stop downstream order eligibility. Agent confidence cannot override deterministic risk checks or human approval.

## Core contracts
- **MarketEvent:** venue, instrument, event type, exchange/source timestamp, receive timestamp, sequence, payload, source ID, and quality flags.
- **FeatureSnapshot:** instrument, timeframe/window, feature values, source event range, computation version, and freshness.
- **SignalCandidate:** strategy/version, direction, entry/invalidations, target logic, expected costs, evidence, and expiry.
- **RiskDecision:** allow/deny, planned quantity, worst-case estimated loss, portfolio impact, reasons, and policy version.
- **ApprovalRecord:** proposal hash, Yes/No, approver, timestamp, and expiry.
- **Order/Fill:** broker, client idempotency key, order state, requested/filled quantities, prices, costs, and reconciliation status.
- **AuditEvent:** actor, action, entity, before/after reference, timestamp, correlation ID, and immutable evidence pointer.

## Command & Control
The Command Engine coordinates requests and state transitions. The Control Engine enforces permissions, risk gates, kill-switch state, circuit breakers, and operational limits. They must be separate from strategy generation and agent reasoning.

Kill switch behavior must be explicit for each adapter: block new orders, cancel eligible open orders, reconcile broker state, and only close positions where the configured policy and broker capability permit. Never assume a cancel/close succeeded without broker confirmation.

## Model providers
Use a provider-neutral interface. Hosted models and optional local Ollama inference are adapters, not privileged decision makers. Model prompts, outputs, latency, cost, versions, and fallbacks should be logged with appropriate privacy controls.

## Deployment boundaries
- Floot remains the primary application until the user explicitly changes that decision.
- Docker Compose may support reproducible local development and testing.
- Cloud endpoints must not assume a local Ollama host is reachable.
- Secrets belong in managed secret storage and must never enter source control.

## Non-functional requirements
Security by default; least privilege; deterministic risk; idempotent execution; event traceability; graceful degradation; bounded retries; observability; tested recovery; data licensing compliance; and reproducible backtests.

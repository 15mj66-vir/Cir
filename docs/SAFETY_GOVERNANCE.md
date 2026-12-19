# Safety, Risk & Governance Controls

Owner: DR. MAHAVIR JAKHAR
Status: Mandatory design controls; live operation remains disabled until each control is implemented and tested.

## 1. Trading mode policy
- Default mode: research / paper trading.
- Every proposed trade requires an explicit human Yes/No approval.
- Live execution remains disabled unless broker access, market-data rights, compliance requirements, operational readiness, and user authorization are independently verified.
- No system component may promise guaranteed profits, zero losses, or loss-free recovery.

## 2. Per-trade risk policy
Configured paper capital: ₹20,00,000.
Planned per-trade risk ceiling: 0.5% = ₹10,000, inclusive of estimated brokerage, taxes, slippage, and other execution costs.

The risk engine must calculate quantity from the distance between entry and invalidation/stop, contract multiplier, lot size, and estimated round-trip costs. Reject a trade if the estimated total loss exceeds the configured ceiling, if required inputs are missing, or if data is stale. Gaps, slippage, liquidity shortages, rejected exits, and market closures can cause actual losses to exceed planned risk; the ceiling is not a guarantee.

## 3. Mandatory pre-trade gates
1. Instrument and contract validity.
2. Market data freshness, provenance, and entitlement.
3. Strategy version enabled and validation status current.
4. Entry, invalidation, exit logic, quantity, and estimated costs present.
5. Portfolio exposure and concentration checks.
6. Per-trade risk check and configured limits.
7. Broker adapter health and trading-session eligibility.
8. Human approval bound to an immutable proposal hash and expiry.
9. Kill switch and circuit breaker state clear.

Any failed gate means DENY; no agent may override it.

## 4. Command & Control requirements
- Separate command orchestration from policy enforcement.
- Global kill switch and scoped instrument/broker switches.
- Kill switch blocks new orders immediately.
- Cancel open orders where supported; confirm every cancellation.
- Reconcile positions and orders against broker state.
- Position-closing actions require a documented policy and confirmed broker capability.
- Fail closed on uncertain state; alert the operator and prevent duplicate orders.
- Record every state transition and operator action.

## 5. Execution integrity
- Use client-generated idempotency keys.
- Maintain an explicit order state machine.
- Handle partial fills, rejects, timeouts, disconnects, and out-of-order events.
- Never infer a fill from a request acknowledgement.
- Reconcile broker positions and trades before retrying.
- Apply bounded retries and circuit breakers.
- Keep credentials server-side; rotate and revoke exposed credentials immediately.

## 6. Data and model governance
- Store source, timestamps, licensing/entitlement, and quality flags with market data.
- Reject stale, incomplete, or inconsistent data for order eligibility.
- Clearly label synthetic data and prevent it from being mixed with live observations without provenance.
- Version models, prompts, features, strategies, and risk policies.
- Agents provide evidence, assumptions, confidence, and references; outputs remain advisory.
- Log provider, model version, latency, fallback, and relevant decision evidence without exposing secrets.

## 7. Validation gates
Before any paper-trading release:
- Unit and integration tests for calculations and state transitions.
- Backtest with realistic fees, taxes, slippage, liquidity, and contract specifications.
- Walk-forward and out-of-sample validation.
- Replay tests for microstructure and event sequencing.
- Fault injection: stale data, missing events, partial fills, broker outage, duplicate requests, rejected orders, and kill-switch activation.
- Security review and secret scanning.
- Independent review of performance claims and compliance constraints.

Before any live-trading consideration, additionally require broker sandbox/production verification, market-data licensing confirmation, applicable SEBI/exchange/broker compliance review, operational runbooks, monitoring, rollback plan, and explicit user authorization.

## 8. Incident response
On a critical incident: stop new orders, preserve logs, reconcile broker state, notify the operator, and require manual review before resuming. Never automatically increase risk or trade size to recover losses.

## 9. Audit record
Each decision must retain: correlation ID, instrument, source data references, feature/strategy/model versions, proposal, cost and risk calculation, gate outcomes, approval, order events, fills, reconciliation, and operator actions.

## 10. Status discipline
A feature is **implemented** only when code exists and tests pass; **integrated** only when an authenticated end-to-end test succeeds; **operational** only when monitoring and runbooks exist. Documentation alone is not implementation evidence.

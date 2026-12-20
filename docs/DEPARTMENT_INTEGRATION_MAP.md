# Department Integration Map — Akhand Arth Param AI

**Engineering integration stack:** PR #20 (Dhan WebSocket), PR #21 (SQLite outbox), PR #23 (readiness/replay verification).  


**Engineering branch:** `chatgpt/department-identity-access-control`  
**Catalogue baseline:** 500 roles across 20 departments (25 roles each).  
**Important:** catalogue roles are definitions, not 500 running agents. The current code contains a three-agent initial cohort; the catalogue is disabled by default.

## Shared integration contract

All departments exchange typed, versioned messages. No department calls a broker directly.

1. `MarketEvent` / `QuoteEvent`: instrument, venue, source, exchange/event time, receive time, sequence and quality/provenance.
2. `FeatureSnapshot`: instrument, timeframe, feature values, source-event range, computation version and freshness.
3. `ResearchTask`: task ID, objective, scope, correlation ID, deadline and allowed data sources.
4. `AgentFinding`: agent ID, advisory stance, confidence, evidence, assumptions and creation time.
5. `SignalCandidate`: strategy/version, direction, entry, invalidation/stop, expiry, evidence and expected costs.
6. `RiskDecision`: deterministic allow/deny, approved quantity, planned loss, portfolio impact and policy version.
7. `ApprovalRecord`: proposal hash, explicit Yes/No, approver, time and expiry.
8. `OrderEvent` / `FillEvent`: paper/broker adapter, idempotency key, state, quantities, price and reconciliation result.
9. `AuditEvent`: actor, action, entity, timestamp, correlation ID and evidence reference.

**Fail-closed rules:** stale, missing, conflicting, synthetic or unlicensed data cannot qualify a trade; an LLM finding cannot approve or size an order; risk and approval are independent mandatory gates; no department has a live-order permission.

## Department map

| # | Department (25 roles) | Inputs | Output / hand-off | Current code evidence | Status |
|---:|---|---|---|---|---|
| 1 | Central Super Brain | All task envelopes, findings, health and budgets | Task routing, cross-review packet, consensus summary | `agent_registry.py`, `orchestration.py`, `department_router.py`, `department_task_store.py`, `coordination.py`, `usage_budget.py` | Core prototype; 500-role catalogue only |
| 2 | Market Intelligence | Validated market events, breadth and instrument universe | Regime/market context features | `agents.py`, `indicators.py`, `bars.py` | Initial specialist prototype; live feed absent |
| 3 | Technical Analysis | OHLCV bars, timeframe and instrument metadata | Indicator/level/setup features | `indicators.py`, `bars.py` | Partial deterministic foundation |
| 4 | Fundamental Analysis | Licensed issuer financials, filings and corporate actions | Point-in-time fundamental feature set | No dedicated fundamental-analysis engine verified | Not implemented |
| 5 | Quantitative Research | Clean feature series, research hypotheses and benchmark data | Statistical tests, model outputs and validation metrics | `backtest.py`, `benchmark.py`, `synthetic.py` | Partial research foundation |
| 6 | Options Intelligence | Option chain, rates, expiry, volatility and underlying prices | Greeks, payoff and volatility features | `options.py` | Calculator foundation; live option-chain ingestion absent |
| 7 | Futures & Commodities | Instrument master, futures bars/quotes, expiry and contract specs | Futures/MCX features and contract-aware signals | `instruments.py`, `dhan_feed.py` | Mapping/snapshot foundation; entitled MCX feed unverified |
| 8 | Order Flow & Microstructure | Sequenced trades, quotes and depth updates | Spread, imbalance, liquidity/absorption proxies | `microstructure.py`, `microstructure_metrics.py`, `replay.py` | Descriptive foundation; complete order-flow feed absent |
| 9 | Strategy Generation | Feature snapshots, strategy taxonomy and constraints | Versioned strategy candidates | `builder.py`, `strategies.py`, `synthetic.py` | Basic builder/library; large target library not validated |
| 10 | Backtesting & Simulation | Point-in-time bars/events, strategy version and cost schedule | Reproducible backtest and walk-forward report | `backtest.py`, `replay.py`, `paper.py` | Basic backtest/paper engine; real-data edge not established |
| 11 | Risk Management | Candidate, stop, lot size, costs, quality and portfolio state | Deterministic RiskDecision / deny reasons | `risk.py`, `costs.py`, `paper.py` | Implemented foundation; planned risk only, not loss guarantee |
| 12 | Capital Allocation | RiskDecision, correlations, open exposure and capital limits | Portfolio allocation proposal | `paper.py` portfolio limits only | Partial; intelligent allocation engine not verified |
| 13 | Execution Intelligence | Approved paper proposal, fresh quotes and order constraints | Paper order lifecycle, fills, cancel and reconcile | `paper.py`, `approval_gate.py`, `proposal_workflow.py`, `api.py` | Paper-only implementation; no live broker order route |
| 14 | AI/ML & Deep Learning | Point-in-time labelled data, features and evaluation sets | Model predictions with drift/quality metadata | Provider-neutral gateway and agent adapters exist; no validated market ML model verified | Provider plumbing partial; model research not validated |
| 15 | Probability Intelligence | Validated distributions, samples, regime and strategy results | Probability/uncertainty report with calibration | `options.py`, `backtest.py` provide components | 12-module probability center not yet verified |
| 16 | Market Cycle Intelligence | Long history, event calendar and multi-timeframe features | Cycle hypotheses and confidence bounds | No dedicated cycle engine verified | Not implemented as a validated engine |
| 17 | News & Event Intelligence | Licensed news, filings, event calendar and timestamps | Event classification and affected-instrument context | No dedicated news ingestion/classifier verified | Not implemented |
| 18 | Data Engineering | Vendor/broker events, instrument master and entitlement | Normalized, quality-checked canonical events | `market_data.py`, `feeds.py`, `data_quality.py`, `instruments.py`, `dhan_feed.py`, `dhan_websocket.py`, `dhan_stream.py`, `sqlite_event_bus.py` | REST/WebSocket adapters and durable local outbox code present on integration stack; live Dhan entitlement/connection unverified |
| 19 | Audit & Self-Correction | API/agent/strategy decisions, failures and evaluation results | Audit chain, error reports and controlled test proposals | `audit.py`, `store.py`, `benchmark.py` | Audit foundation; autonomous self-modification not allowed |
| 20 | Security & Governance | Identity, roles, secrets, permissions, policy and incidents | Access decisions, kill state and compliance evidence | `api.py`, `approval_gate.py`, `audit.py`, `agent_registry.py` | Core controls; production security/deployment review remains |

## Dependency graph and integration order

```text
19 Audit & Self-Correction <---- all actions / failures
20 Security & Governance  <---- identity, permissions, secrets, kill state

18 Data Engineering
  -> 2 Market Intelligence
  -> 3 Technical Analysis
  -> 4 Fundamental Analysis
  -> 7 Futures & Commodities
  -> 8 Order Flow & Microstructure
  -> 16 Market Cycle Intelligence
  -> 17 News & Event Intelligence

2/3/4/5/6/7/8/14/16/17
  -> 15 Probability Intelligence
  -> 9 Strategy Generation
  -> 10 Backtesting & Simulation
  -> 11 Risk Management
  -> 12 Capital Allocation
  -> 1 Central Super Brain (advisory synthesis)
  -> human Yes/No approval
  -> 13 Execution Intelligence (paper only)
  -> 19 Audit + monitoring
```

The Central Super Brain may coordinate research at any stage, but it cannot skip the deterministic risk, explicit approval, or execution controls.

## Immediate build sequence

### Track A — State and control hardening
- Validate persisted SQLite schema and all order/position invariants on every restart.
- Reject corrupt JSON, NaN/Infinity, unknown state versions, orphan positions and invalid quantities.
- Add crash/restart and kill-switch recovery tests.
- Production deployment still needs shared locking/transaction coordination; the current API uses a process-local lock.

### Track B — Department API contracts
- **Implemented and CI-passed in PR #32:** typed `DepartmentTaskEnvelope`, in-process `DepartmentRouter` and SQLite task ledger with idempotent enqueue, atomic claims, expiry, retry limits, persisted results and stale-worker fencing.
- **Implemented in PR #33 (CI-passed):** authenticated task submission, status and synchronous dispatch endpoints. Only `core-research` is registered in the API; the other 19 departments remain disabled.
- **Implemented and CI-passed in PR #34:** bounded lease renewal and heartbeat during synchronous advisory dispatch. Heartbeat loss cannot overwrite a newer worker's state.
- **Implemented and CI-passed in PR #35:** optional standalone polling worker, bounded polling/lease/retry settings, graceful SIGINT/SIGTERM shutdown, operational counters and failure logging.
- **Implemented and CI-passed in PR #36:** 20-department registry with stable IDs, owner IDs, declared input/output scopes, dependencies and explicit capability permissions. All 20 departments are enabled for task intake; only `core-research` is operationally dispatchable because it is the only registered orchestrator. Non-operational queues remain pending rather than being consumed by the worker.
- **Implemented in PR #37 (CI pending):** least-privilege workload policy identities for API submit/read, worker dispatch and auditor read; principal activity, department assignment, enabled state and exact scope are checked. Live broker, trade approval, risk override and kill-switch bypass scopes are prohibited.
- **Still required:** bind workload IDs to distinct cryptographic credentials or platform workload identities; authenticate real owner identities; enforce declared data input/output scopes at provider adapters; multi-host distributed broker decision; production deployment/observability; repeatable operational smoke tests.
- Domain payloads remain allow-listed (`objective`, `instrument`, `context`); agent findings remain advisory and cannot authorize trades.

### Track C — Floot connection
- Host the FastAPI service in a trusted server environment.
- Store API token only in server-side secret storage; never in browser/client source.
- Floot dashboard reads health, paper state, risk decisions and audit status through authenticated endpoints.
- Run end-to-end smoke tests with simulated quotes before considering real data.

### Track D — data and strategy expansion
- Connect only entitled data providers; verify each segment and instrument mapping.
- Dhan WebSocket adapter and Dhan-to-SQLite outbox bridge are implemented on the integration stack; validate captured frames against provider documentation and run an entitled read-only connection before production. REST snapshots and Dhan WebSocket event snapshots must not be labelled exchange tick-by-tick.
- Implement benchmark setups and walk-forward validation with costs, point-in-time data and no look-ahead.
- Keep all live execution disabled until compliance, broker verification and explicit owner authorization.

## Acceptance criteria

- Every department has an owner, input/output schema, permissions, dependencies, health state and test suite.
- Every event can be traced from source through features, agent findings, candidate, risk, approval and paper order.
- Duplicate delivery is idempotent; expired or stale events are rejected.
- Agent failure, timeout, disagreement or budget exhaustion degrades to abstention, not automatic trade approval.
- A kill switch blocks new entries and records cancellation/reconciliation outcomes.
- No department is marked integrated until a repeatable end-to-end test passes.


## Department dependency graph validation

The canonical registry validates dependency references at startup. Every dependency must resolve to one of the 20 registered departments; self-dependencies and directed cycles are rejected. This prevents a task-routing or future orchestration plan from silently depending on a missing department or entering a circular prerequisite chain. This check validates catalogue topology only; it does not claim that dependencies are deployed, healthy, or operational.


## Explicit department orchestrator registry

PR #37 now adds `DepartmentOrchestratorRegistry` as the implementation boundary.
It accepts only known, intake-enabled department IDs and concrete non-empty
`AdvisoryOrchestrator` instances. Duplicate registrations, unknown or disabled
departments, invalid orchestrator types, and orchestrators with no agent runners
are rejected at registration time.

The router consumes this validated registry (or converts the existing mapping
at startup), and queue claims are restricted to its registered department IDs.
Its snapshot reports intake enablement, whether an orchestrator is registered,
and the configured runner count for each department. These are implementation
inventory facts only: they do not assert that a process is deployed, healthy,
data-entitled, test-validated, or production-ready.

The API explicitly registers only `core-research`. Other 19 departments remain
intake-enabled but unimplemented and unclaimed by the worker. A task for an
unimplemented department remains queued; it is not marked as failed or running.


## Market Intelligence domain contract (first specialist boundary)

The `market_intelligence_domain` module defines strict, immutable request and
assessment contracts for timestamped completed OHLCV bars, market breadth,
sector relative strength, benchmark return, venue, timeframe, and event-risk
context. It validates timezone-aware observation times, strictly increasing bar
timestamps, bars not later than the observation, and the minimum 21-bar window
required by the current 20-period regime/efficiency calculation.

The deterministic `assess_market` function returns regime, advisory stance,
efficiency ratio, breadth ratio, top sector leaders, confidence, evidence, and
warnings. Stale bars force an abstention and zero confidence; event risk is
explicitly surfaced and discounts confidence. It is a research-only contract:
unknown fields (including broker/order payloads) are rejected and the result
cannot approve or submit an order.

Dedicated tests cover bullish/bearish regimes, breadth, sector ranking, stale
data, timestamp order, naive/future timestamps, minimum history, event risk,
and strict unknown-field rejection. This domain module is not yet registered
as a separately deployed Market Intelligence department worker; registration
remains gated on CI and runtime integration.


The first authenticated API integration is available at
`POST /v1/market-intelligence/assess`. It accepts the strict domain request
contract and returns a research-only assessment. The route uses the service
clock, rejects invalid/future bar timestamps, and forces abstention when the
latest completed bar is stale. It is not a market-data feed: callers must
supply their own validated bar/breadth/sector snapshot. The route does not
create proposals, approve trades, or invoke broker execution.


### Signed market-data entitlement evidence

The scoped ingress adapter now includes `HmacEntitlementVerifier`, a rotatable
key-ring verifier for signed entitlement grants. The signature binds grant ID,
principal, department, input scope, source, venue, instrument, validity window,
and key ID. Verification uses constant-time signature comparison; unknown keys,
malformed signatures, changed claims, expired grants, and missing verifiers fail
closed. The verifier supports overlapping keys during rotation.

This is a cryptographic integration boundary, not a connection to NSE, BSE,
MCX, Dhan, or a market-data vendor. A valid HMAC proves that the configured key
holder signed the grant; it proves an exchange/vendor entitlement only when
that key is securely provisioned and controlled by the provider or its
authorized entitlement issuer. Test keys are fixtures only and must never be
used in production.


## Technical Analysis domain and API

The `technical_analysis_domain` module calculates SMA-20, SMA-50, ATR-14,
20-period efficiency ratio, completed-bar regime, prior-20-bar breakout
candidates, and relative volume confirmation. It requires at least 51 ordered,
timezone-aware completed bars. A stale latest bar forces the stance to abstain.
A breakout without the configured volume multiple is explicitly labelled
unconfirmed. The authenticated API endpoint is
`POST /v1/technical-analysis/assess`.

These are analytical features only, not trade instructions. The endpoint has no
broker access and does not submit orders. Market Intelligence and Technical
Analysis are implemented as domain/API components, but neither is yet
registered as a separately deployed department worker.


## Fundamental Analysis domain and API

The `fundamental_analysis_domain` module accepts normalized issuer financial
periods and calculates revenue/earnings growth, operating and net margins,
ROA/ROE, debt-to-equity, current ratio, operating-cash-flow conversion, free
cash flow, EPS, and P/E and P/S only when the caller supplies market
capitalization and the denominators are valid. The deterministic quality score
is a transparent weighted checklist, not a valuation model. Negative earnings,
zero denominators, non-positive equity, negative cash flow, and missing growth
comparables are surfaced as unavailable values or warnings rather than hidden.

Authenticated endpoint: `POST /v1/fundamental-analysis/assess`.

Inputs are caller-supplied and are not independently reconciled to NSE/BSE
filings, audited accounts, corporate actions, or restatements. This endpoint
does not fetch issuer data, estimate fair value, recommend a security, or
create/approve/execute a trade. It remains an analytical domain/API component,
not a separately deployed Fundamental Analysis department worker.


## Quantitative Research domain and API

The `quant_research_domain` module calculates close-to-close cumulative and
annualized return, sample-volatility annualization, Sharpe and Sortino ratios
when their denominators are defined, maximum drawdown, and optional aligned
benchmark correlation, beta and annualized alpha. The caller must supply
positive, aligned price series and the periods-per-year assumption. Zero
variance and undefined downside statistics are reported as unavailable rather
than fabricated.

Authenticated endpoint: `POST /v1/quantitative-research/assess`.

Methodology limitations are returned with every assessment: no dividends,
taxes, slippage, financing, external cash flows, survivorship corrections, or
independent source verification are included. This is a research calculator,
not a strategy selector, trade recommendation, or deployed department worker.


## Research department dispatch adapters

The four research domains now have concrete task-to-finding adapters in
`department_specialists.py`. The API process registers one specialist runner
under each of `market-intelligence`, `technical-analysis`,
`fundamental-analysis`, and `quantitative-research`, in addition to the
existing `core-research` orchestrator. The adapters accept typed domain inputs
inside the department task context and return advisory-only `AgentFinding`
records. Missing or malformed input becomes a failed runner result through the
existing orchestrator error boundary.

The authenticated, auditor-authorized endpoint
`GET /v1/departments/implementations` reports the catalogue count, registered
orchestrator count, pending implementation count, and per-department runner
counts. It explicitly sets `operational_readiness_asserted=false`: process
registration does not prove deployed workers, provider entitlement, signed
validation evidence, fresh heartbeats, or production service health.

Current implementation registration is five orchestrators (core research plus
the four research specialists); the other fifteen departments remain pending.
The specialists use caller-supplied data only. No new live feed or broker
connection is created by this work.

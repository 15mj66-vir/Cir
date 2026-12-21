# Department Integration Map — Akhand Arth Param AI

**Engineering integration stack:** PR #20 (Dhan WebSocket), PR #21 (SQLite outbox), PR #23 (readiness/replay verification).  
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
| 1 | Central Super Brain | All task envelopes, findings, health and budgets | Task routing, cross-review packet, consensus summary | `agent_registry.py`, `orchestration.py`, `coordination.py`, `usage_budget.py` | Core prototype; 500-role catalogue only |
| 2 | Market Intelligence | Validated market events, breadth and instrument universe | Regime/market context features | `agents.py`, `indicators.py`, `bars.py` | Initial specialist prototype; live feed absent |
| 3 | Technical Analysis | OHLCV bars, timeframe and instrument metadata | Indicator/level/setup features | `indicators.py`, `bars.py` | Partial deterministic foundation |
| 4 | Fundamental Analysis | Licensed issuer financials, filings and corporate actions | Point-in-time fundamental feature set | `fundamental_analysis_domain.py` | Engine built and tested; needs company accounts supplied |
| 5 | Quantitative Research | Clean feature series, research hypotheses and benchmark data | Statistical tests, model outputs and validation metrics | `backtest.py`, `benchmark.py`, `synthetic.py` | Partial research foundation |
| 6 | Options Intelligence | Option chain, rates, expiry, volatility and underlying prices | Greeks, payoff and volatility features | `options.py` | Calculator foundation; live option-chain ingestion absent |
| 7 | Futures & Commodities | Instrument master, futures bars/quotes, expiry and contract specs | Futures/MCX features and contract-aware signals | `instruments.py`, `dhan_feed.py` | Mapping/snapshot foundation; entitled MCX feed unverified |
| 8 | Order Flow & Microstructure | Sequenced trades, quotes and depth updates | Spread, imbalance, liquidity/absorption proxies | `microstructure.py`, `microstructure_metrics.py`, `replay.py` | Descriptive foundation; complete order-flow feed absent |
| 9 | Strategy Generation | Feature snapshots, strategy taxonomy and constraints | Versioned strategy candidates | `builder.py`, `strategies.py`, `synthetic.py` | Basic builder/library; large target library not validated |
| 10 | Backtesting & Simulation | Point-in-time bars/events, strategy version and cost schedule | Reproducible backtest and walk-forward report | `backtest.py`, `replay.py`, `paper.py` | Basic backtest/paper engine; real-data edge not established |
| 11 | Risk Management | Candidate, stop, lot size, costs, quality and portfolio state | Deterministic RiskDecision / deny reasons | `risk.py`, `costs.py`, `paper.py` | Implemented foundation; planned risk only, not loss guarantee |
| 12 | Capital Allocation | RiskDecision, correlations, open exposure and capital limits | Portfolio allocation proposal | `allocation.py` | Built: shared 0.5% budget for correlated trades, total open-risk and capital limits |
| 13 | Execution Intelligence | Approved paper proposal, fresh quotes and order constraints | Paper order lifecycle, fills, cancel and reconcile | `paper.py`, `approval_gate.py`, `proposal_workflow.py`, `api.py` | Paper-only implementation; no live broker order route |
| 14 | AI/ML & Deep Learning | Point-in-time labelled data, features and evaluation sets | Model predictions with drift/quality metadata | `direction_model.py` | Built: walk-forward logistic model; abstains unless it beats the base rate on unseen bars |
| 15 | Probability Intelligence | Validated distributions, samples, regime and strategy results | Probability/uncertainty report with calibration | `probability.py` | Built: 12 calculations (intervals, luck correction, touch, calibration, tail loss, drawdown) |
| 16 | Market Cycle Intelligence | Long history, event calendar and multi-timeframe features | Cycle hypotheses and confidence bounds | `cycles.py` | Built: Fisher, variance-ratio and calendar tests; no Gann or Elliott |
| 17 | News & Event Intelligence | Licensed news, filings, event calendar and timestamps | Event classification and affected-instrument context | `news_events.py` | Built: classifier and event blackout; needs a licensed news source |
| 18 | Data Engineering | Vendor/broker events, instrument master and entitlement | Normalized, quality-checked canonical events | `market_data.py`, `feeds.py`, `data_quality.py`, `instruments.py`, `dhan_feed.py`, `dhan_websocket.py`, `dhan_stream.py`, `sqlite_event_bus.py` | REST/WebSocket adapters and durable local outbox code present on integration stack; live Dhan entitlement/connection unverified |
| 19 | Audit & Self-Correction | API/agent/strategy decisions, failures and evaluation results | Audit chain, error reports and controlled test proposals | `audit.py`, `store.py`, `benchmark.py` | Audit foundation; autonomous self-modification not allowed |
| 20 | Security & Governance | Identity, roles, secrets, permissions, policy and incidents | Access decisions, kill state and compliance evidence | `api.py`, `approval_gate.py`, `audit.py`, `agent_registry.py` | Core controls; production security/deployment review remains |
| 21 | Money Making Intelligence | Daily OHLCV and delivery for the universe, market proxy, cost schedule | Market regime, active strategies with T-644 scores, advisory proposals sized by the Risk Guardian | `money_making/` package, `scripts/money_making_backtest.py`, [MONEY_MAKING_DEPARTMENT.md](MONEY_MAKING_DEPARTMENT.md) | Implemented and backtested on real NSE data 2010–2026 (paper/advisory only) |

All 21 departments run together through `super_brain.py` (`run_hub`): see
[SUPER_BRAIN.md](SUPER_BRAIN.md). A row marked as needing data reports `no_data` until it is supplied.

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
- Add explicit `department_id`, `task_id`, `correlation_id`, `schema_version`, `source_refs`, `created_at`, `expires_at` and `status` to the shared task envelope.
- Keep domain payloads typed and versioned; reject unknown contract versions.
- Define service ownership and permitted read/write scopes per department.
- Add contract tests for stale events, duplicate IDs, missing provenance and invalid state transitions.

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

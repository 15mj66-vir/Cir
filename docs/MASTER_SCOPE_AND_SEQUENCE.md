# Akhand Arth Param AI — Master Scope, Requirements Traceability & Delivery Sequence

**Canonical product:** Akhand Arth Param AI / Grand Master AI Trading Super Hub  
**Existing app:** Floot project `85c43ee9-3f8c-49ea-aa6a-23dcf0d46161`  
**Engineering repository:** `15mj66-vir/Cir`  
**Owner:** Dr. Mahavir Jakhar  
**Status:** Consolidated target scope; implementation status must be evidenced separately.

> This document consolidates the previously recorded planning scope into one dependency-aware delivery order. It does not assert that a listed module is already implemented. The single existing Super Hub remains the system of record; do not create a parallel product.

## 1. Permanent operating constraints

- Research-first and paper-trading-first. Live execution is disabled by default.
- Configured paper capital: INR 20,00,000.
- Planned per-trade risk ceiling: 0.5% of configured capital (INR 10,000 at the stated capital), inclusive of estimated brokerage, taxes, slippage and other execution costs. This is a planned ceiling, not a guarantee against gaps, liquidity failure or actual fills.
- 2% and 5% risk modes are prohibited in position sizing, stop, target and execution logic.
- Stop management uses an ATR-based trailing-stop framework; do not replace it with an arbitrary fixed-percent stop/target rule.
- Every proposed live entry requires an explicit human YES/NO approval bound to the exact proposal. Agent/LLM output can never bypass deterministic risk gates or approval.
- Kill switch, idempotency, broker-state reconciliation, immutable audit trail and fail-closed behavior are mandatory.
- No guaranteed profit, zero-loss claim or autonomous loss recovery promise.
- Secrets (API keys, OTP/TOTP, broker credentials) remain in managed server-side secret storage and never enter source control, logs or chat.
- A tool is **implemented** only when code exists; **integrated** only after an authenticated end-to-end test; **tested** only when automated/manual test evidence exists; **verified** only after review and repeatable evidence; **production-ready** only with monitoring, runbooks, security and operational gates.

## 2. Canonical scope inventory to preserve

### A. Project governance, memory and documentation
- Master Continuous Log: अखंड अर्थ परम AI — Master Continuous Log.
- Master requirements/specification, architecture, PRD, decisions, version history, release notes, changelog and dependency map.
- Preserve all prior planning batches and source provenance; distinguish confirmed, proposed, rejected, failed and superseded ideas.
- Master Tool Registry T-001 through T-619, including required T-618 and T-619; preserve aliases, original descriptions, categories, source, dependencies, feasibility, status and validation evidence.
- Deduplicate overlapping tools without discarding their provenance; map multiple registry rows to shared reusable engines where appropriate.
- Historical 539-tool audit request is retained as provenance; the latest consolidated registry baseline is T-001..T-619.
- Reconcile source count discrepancy rather than silently normalizing it: dossier records 399 buildable / 161 conditional / 59 concept-rejected-failed, while a separate row scan found 376 / 160 / 56 plus 27 unmatched rows. These are distinct source-level counting methods, not deployed tool counts.

### B. Markets, instruments and data
- Core Indian coverage: NSE, BSE, Nifty, Bank Nifty, equities, futures, options and MCX commodities.
- Expansion research coverage: crypto, forex, IPOs, private markets, unicorns and startups, subject to lawful data access and applicable regulation.
- Instrument master, contract/lot-size/expiry/calendar data, corporate actions and symbol mapping.
- Data adapters for approved/entitled exchange, broker and vendor feeds; targets include Dhan, Angel One, Zerodha and Upstox, plus approved data vendors.
- Tick/event data, trades, quotes and full order-book/depth only where the connected feed is licensed and actually supplies it. Never imply full exchange order flow from incomplete data.
- Timestamp lineage, source provenance, sequence integrity, entitlement/license checks, missingness, stale-data rejection, reconnect/backfill and quality monitoring.
- Time horizons from event/tick and second-level through 1m, 2m, 5m, 10m, 15m, 30m, 45m, 1h, 2h, daily, weekly, monthly, quarterly, half-yearly, yearly and multi-year history. Microsecond/nanosecond precision is a design target only where source clocks and infrastructure support it.

### C. Market intelligence and microstructure
- Market regime, index, breadth, sector/industry rotation, relative strength and cross-asset context.
- Pre-market, intraday, post-market and next-session analysis; scanners for volume, momentum, relative strength, volatility, NR4/NR7 and F&O positioning/build-up.
- Multi-timeframe levels, closing-price intelligence, demand/supply, accumulation/distribution, compression, liquidity zones and breakout/reversal setup detection.
- Fake breakout, fake breakdown and fake reversal filters with explicit evidence and failure labels.
- Market Microstructure Foundation: normalized event sequence, trades/quotes/depth updates, order-flow features, order-book imbalance, spread/depth, liquidity/absorption proxies, block/large-order analysis where lawfully available, replay and clearly labelled synthetic scenarios.
- Transferable instrument representations only after out-of-sample validation; synthetic order flow must never be mislabeled as live exchange data.
- Institutional Footprint analysis and explainable signal evidence.

### D. Formula, quant and probability intelligence
- Master Formula & Calculation Engine with explicit units, assumptions, numerical tests and audit trail.
- Options Greeks: Delta, Gamma, Theta, Vega, Rho; implied/realized volatility; option pricing and payoff models.
- Futures/options/equity/commodity P&L, breakeven, spreads, margin estimates, lot sizing, payoff diagrams and transaction-cost models.
- Probability distributions, conditional probability, Bayesian/statistical methods where appropriate, regression, correlation/covariance, hypothesis testing, time-series analysis and scenario analysis.
- Volatility intelligence, probability intelligence center (12 planned modules), risk/reward and expected-value calculations.
- Gann time cycles, Hurst, Elliott, Fibonacci, cycle synchronization, Gamma-adaptive logic and other research concepts remain separately tagged as hypotheses until validated; no unsupported predictive claims.

### E. Strategy Factory, Library and validation
- Strategy taxonomy covering trend, breakout, options, volatility, arbitrage, synthetic futures, spreads/debit spreads, straddles, strangles, portfolio, institutional execution, microstructure and AI/ML.
- Preserve the 50 strategy-generation bases, 60 families, 3,000+ research concepts and 10,000–20,000+ strategy-candidate ambition as research targets, not as completed/validated strategies.
- Strategy Builder integrated inside the one Super Hub; formula/payoff/Greeks/breakeven, entry/exit, sizing, lot size, ATR stop/trailing, costs and risk controls.
- Strategy registry, versioning, lineage, duplicate detection and status labels.
- Backtesting, realistic brokerage/taxes/slippage/spread/liquidity/market-impact assumptions, point-in-time data, no look-ahead/repainting, benchmark comparison, reproducible configs.
- Walk-forward, out-of-sample, regime splits, parameter sensitivity, multiple-testing correction, drawdown and robustness testing.
- Forward observation and paper-trading validation before any strategy can become an eligible signal.

### F. Multi-agent Super Brain and model providers
- One coordinated 500-specialist-agent architecture; prior design target of 20 departments × 25 specialist roles is retained for mapping and must be reconciled with the registry.
- Specialist roles, typed task/result contracts, agent registry, versioning, memory/context boundaries, task queue, timeouts, retries, rate limits and cost/latency observability.
- Independent analysis, cross-review/debate, evidence citations, confidence/assumptions, disagreement resolution and human-readable consensus.
- CrewAI and LangGraph are orchestration options/adapters; do not make the app dependent on a single framework.
- Provider-neutral LLM gateway for ChatGPT/OpenAI, Claude/Anthropic, Gemini and other approved providers; optional local Ollama. Model choice per task based on quality, latency, cost, privacy and availability.
- Self-correction, error detection, evaluation datasets, regression tests and controlled learning. No unreviewed online self-modification of live trading logic.
- Scale from a measured 3-agent cohort to 500 only after quality, reliability, latency and cost gates pass.

### G. Risk, capital and decision control
- Deterministic Risk Engine separate from LLM reasoning.
- 0.5% per-trade planned-risk ceiling inclusive of costs; quantity from entry/invalidating stop, lot multiplier and estimated costs.
- Intelligent Capital Allocation Engine, portfolio exposure/concentration, correlation and aggregate risk controls.
- ATR trailing stop, stop/target/exit policy, slippage and liquidity constraints, circuit breakers and fail-closed handling.
- Grand Master Command & Control: separate Command Engine and Control Engine; permission model; global/broker/instrument kill switches; emergency lockdown; audit.
- Human YES/NO approval for each live entry, proposal hash, approver, timestamp, expiry and rejection path.
- No agent can place an order directly or override risk, kill switch, stale-data or approval gates.

### H. Broker, paper execution and operations
- Broker adapter framework for Dhan, Angel One, Zerodha and Upstox, with capabilities verified broker by broker.
- Paper execution, order lifecycle/state machine, idempotency keys, partial fills, rejects, timeouts, reconnect, cancel/replace and broker reconciliation.
- Kill switch blocks new orders, cancels eligible open orders, reconciles actual broker state and only closes positions under an explicit tested policy. Never assume cancel/close succeeded.
- Live execution stays disabled until broker sandbox/production verification, legal/compliance review, data rights, monitoring, runbooks, rollback and explicit authorization are complete.
- SEBI Algo-ID and exchange/broker compliance workstream remains pending until documentary evidence is verified.

### I. Infrastructure, app and observability
- Floot remains the primary app/dashboard and source of truth for the user-facing Super Hub.
- Python/FastAPI services as needed for compute/orchestration; typed API contracts and authenticated service boundaries.
- PostgreSQL or another selected persistent store for registry, tasks, audit, strategy versions and order state; selection must follow existing Floot data architecture audit.
- Docker/Compose for reproducible local development/test; optional Ollama local inference. Cloud deployment must not assume localhost is reachable.
- GitHub as engineering source control, review, issues, version tags and CI; GitHub Actions for lint, tests, security/dependency checks and build verification.
- Monitoring dashboard for module/agent health, queue, failures, latency, model/API cost, data freshness, broker connectivity, risk decisions, approvals and audit trail.
- Notifications/alerts, backup/restore, incident handling, access control and operational runbooks.

## 3. Dependency-aware implementation sequence

| Phase | Work package | Exit gate before next phase |
|---|---|---|
| P0 | Preserve existing project; backup/checkpoint; inventory Floot source, GitHub repo/branches, DB, integrations, docs and current quotas | Evidence-backed baseline; no destructive changes; module matrix |
| P1 | Consolidate Master Continuous Log, requirements, decision history and T-001..T-619 registry | All IDs accounted for; aliases/provenance/status retained; count discrepancies documented |
| P2 | Shared domain contracts, instrument master, event schemas, timestamps, provenance, auth/secrets and data-quality gates | Contract tests; stale/missing/unlicensed data blocks downstream signal eligibility |
| P3 | Market-data adapters and canonical market-event/microstructure foundation | At least one lawful test/sandbox/historical source works end-to-end; replay and data-quality tests |
| P4 | Deterministic formula/quant/probability/risk calculation services | Independent unit/boundary/numerical tests; 0.5% ceiling and costs enforced |
| P5 | Market intelligence, scanners, regime/sector/timeframe/setup and fake-setup filters | Reproducible feature tests and evidence lineage |
| P6 | Strategy taxonomy, registry, builder and benchmark strategy implementations | Three benchmark setups implemented; payoff/Greeks/cost tests |
| P7 | Backtest, walk-forward, OOS and paper-forward framework | Reproducible evidence packs with realistic costs and no leakage |
| P8 | Agent runtime, provider-neutral LLM gateway, CrewAI/LangGraph adapters, three specialist agents, cross-review and audit | Agent outputs typed, advisory, traceable; timeout/failure/cost tests |
| P9 | Expand agent departments and registry toward 500 specialists; controlled self-correction | Department-role mapping complete; quality/latency/cost targets met; no autonomous code promotion |
| P10 | Command & Control, approvals, paper broker adapters, order state machine, reconciliation and kill switch | Failure-injection and broker-sandbox tests pass; human approval enforced |
| P11 | Dashboard integration, notifications, monitoring, CI/CD, Docker/local runtime and recovery | End-to-end paper workflow observable; backup/restore and incident runbooks tested |
| P12 | Compliance evidence, broker/data licensing and live-readiness review | Explicit legal/broker/data sign-offs and user authorization; otherwise live remains disabled |

## 4. First implementation cohort and acceptance tests

Start with these specialist agents:
1. Market Intelligence Analyst.
2. Market Microstructure / Institutional Footprint Analyst.
3. Independent Quant & Risk Reviewer.

Start with these benchmark strategy setups:
1. Trend Pullback + Institutional Confirmation.
2. Liquidity Sweep + Reversal Confirmation.
3. Breakout + Retest + Volume Expansion.

Minimum tests:
- Registry rejects duplicate IDs and preserves aliases/source references.
- Market events preserve exchange/source and receive timestamps, sequence and quality flags.
- Stale, missing, synthetic or unlicensed data cannot be presented as verified live data or qualify an order.
- Greeks/payoff/risk/cost formulas pass reference and boundary tests.
- Planned total trade loss including estimated costs never exceeds 0.5% ceiling at sizing time; reject if inputs are missing.
- Agent output cannot authorize an order; human approval is mandatory.
- Duplicate order requests are idempotent; partial fills, rejects and disconnects reconcile safely.
- Kill switch blocks new orders and verifies cancellation/reconciliation outcomes.
- Backtests use realistic costs, point-in-time data and out-of-sample checks.

## 5. Tooling and cost policy

- Prefer existing Floot, connected GitHub, open-source Python libraries, CrewAI/LangGraph, Docker and optional Ollama where fit.
- Hosted LLM API use is metered separately from ChatGPT/Claude subscription plans; use task routing, caching, budgets and local models where suitable.
- Real-time exchange/order-book data, historical tick data, broker APIs and some market-data rights may incur unavoidable fees or licensing restrictions. Never bypass entitlements.
- Do not add a new app or duplicate the existing Floot project. Keep implementation modular inside the existing Super Hub and shared GitHub repository.

## 6. Status ledger template

Every requirement/registry item must carry:
- Canonical ID and title.
- Original source(s), prior log batch and aliases.
- Department and dependencies.
- Feasibility: buildable / conditional / concept / rejected / failed / unknown.
- Delivery state: proposed / approved / in progress / code integrated / tested / verified / production-ready.
- Code path, Floot module/route, tests, CI run, evidence and reviewer.
- Blocker, owner and next action.

Never convert a target count, planning note, generated strategy, agent role or documentation entry into an implementation claim without code and test evidence.

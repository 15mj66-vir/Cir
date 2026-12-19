# Akhand Arth Param AI — Implementation Plan

Owner: DR. MAHAVIR JAKHAR
Repository: 15mj66-vir/Cir
Status: Engineering foundation; implementation and live integrations require verification.

## 1. Delivery principles
- Extend the existing Grand Master AI Trading Super Hub; do not create a separate application.
- Research and paper-trading first. No live order placement until broker, data, compliance, and operational controls are independently verified.
- Human Yes/No approval is mandatory for every proposed trade.
- Per-trade planned risk ceiling is 0.5% of configured paper capital, inclusive of estimated brokerage, taxes, slippage, and other costs. At ₹20,00,000 this is ₹10,000. This is a limit target, not a guarantee against losses or gaps.
- Keep credentials server-side in managed secrets. Never commit API keys, OTPs, tokens, or broker credentials.
- Agent and model outputs are advisory; deterministic risk and execution controls take precedence.

## 2. Workstreams and acceptance gates

### A. Repository and application audit
1. Inventory the Floot project files, routes, components, endpoints, database schema, dependencies, and environment resources.
2. Map each existing feature to a requirement and record: implemented, partial, missing, or unverified.
3. Establish baseline type-check, tests, build, and preview status.
4. Acceptance: an evidence-backed module matrix with no claim of implementation based only on documentation.

### B. Core platform foundations
1. Define typed domain models for instruments, venues, market events, order-book levels, signals, strategies, orders, fills, risk decisions, and audit events.
2. Add schema validation, timestamps, source provenance, and stale-data rejection.
3. Add service boundaries for market data, feature computation, strategy evaluation, risk, approvals, broker adapters, and audit.
4. Acceptance: deterministic unit tests and validated API contracts.

### C. Market Microstructure Foundation
1. Normalize trades, quotes, depth updates, and order events into a canonical event sequence.
2. Compute spread, depth, imbalance, trade intensity, signed volume (where defensibly classified), volatility, liquidity/absorption proxies, and event-time features.
3. Build replayable event windows and synthetic scenarios for testing; label synthetic data clearly.
4. Create transferable instrument representations only after cross-instrument and out-of-sample validation.
5. Acceptance: replay tests, data-quality checks, leakage checks, and benchmark results. Do not imply access to full exchange order flow unless licensed data is connected.

### D. Intelligence and strategy research
1. Implement regime, sector, multi-timeframe, demand/supply, breakout/retest, liquidity-sweep, and volatility features as independently testable modules.
2. Start with three benchmark setups: Trend Pullback + Institutional Confirmation; Liquidity Sweep + Reversal Confirmation; Breakout + Retest + Volume Expansion.
3. Build payoff/Greeks/cost calculations, backtests, walk-forward validation, and paper-trading comparison.
4. Keep strategy and agent registries versioned. Generate larger libraries incrementally; do not activate thousands of strategies or hundreds of agents by default.
5. Acceptance: reproducible metrics, realistic costs, out-of-sample results, and documented failure cases.

### E. Multi-agent research network
1. Add specialist roles behind a common typed task/result interface.
2. Require source references, confidence, assumptions, and structured evidence from each agent.
3. Use independent review and disagreement detection; do not let agents bypass risk or approval gates.
4. Begin with a small benchmark cohort; scale toward the requested 500-agent architecture only after latency, cost, quality, and reliability benchmarks pass.
5. Acceptance: deterministic orchestration tests, timeouts, retries, auditability, and graceful degradation.

### F. Command, Control, and Execution Safety
1. Central decision engine evaluates signal, data freshness, strategy validity, portfolio exposure, and risk.
2. Human approval gate records Yes/No, user, timestamp, and the exact order proposal.
3. Kill switch blocks new orders and initiates configured safe cancellation/close procedures with reconciliation.
4. Add idempotency keys, order-state machine, duplicate prevention, broker reconciliation, circuit breakers, and immutable audit events.
5. Acceptance: simulated failure tests including stale data, partial fills, rejected orders, disconnects, duplicate requests, and kill-switch activation.

### G. Local model and container support
1. Treat Ollama as an optional local inference provider behind a provider-neutral model interface.
2. Treat Docker Compose as a reproducible local development/test environment, not as a production deployment by itself.
3. Keep model endpoints and secrets configurable through environment variables; do not hardcode localhost assumptions in cloud endpoints.
4. Add health checks, resource limits, model availability fallback, and explicit data privacy controls.
5. Acceptance: local smoke test, provider timeout/fallback test, and documented deployment boundary.

## 3. Immediate execution sequence
1. Complete Floot source and database inventory when the Floot daily build-action quota resets.
2. Compare the live Floot implementation with this plan and the Master Continuous Log; reconcile missing/partial modules.
3. Add the typed domain and audit foundations before strategy breadth.
4. Implement Market Microstructure Foundation and replay tests.
5. Implement deterministic risk and Command & Control gates.
6. Add three benchmark strategies, backtesting, and paper execution.
7. Add Ollama/Docker local development support after the provider and deployment boundaries are clear.
8. Expand specialist agents and strategy families only against measured acceptance gates.

## 4. Explicit non-claims
- No guaranteed profit, loss-free trading, or risk-free autonomous recovery.
- No claim that Dhan, NSE/BSE/MCX live feeds, TradingView, Ollama, or Docker are connected until verified by a successful authenticated integration test.
- No live trading authorization is implied by this plan.
- No SEBI Algo-ID or other compliance status is implied; registration and legal review must be verified independently.

## 5. Current verified repository facts
- The repository default branch is `main`.
- The repository is currently a documentation foundation; the README describes the intended architecture.
- The README references architecture, implementation-plan, and safety-governance documents; this plan supplies the implementation sequence. Other referenced documents must be verified before being treated as present.

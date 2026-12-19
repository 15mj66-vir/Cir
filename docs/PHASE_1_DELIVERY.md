# Phase 1 — Multi-Agent Foundation Delivery

## Scope in this branch
- Typed task, finding, risk, and human-approval contracts.
- Explicit specialist registry seeded with three roles.
- Provider-neutral advisory orchestration boundary.
- Deterministic per-trade planned-risk calculator with estimated costs inside the 0.5% ceiling.
- Unit tests and GitHub Actions CI workflow.

## Safety boundary
This package does not connect to a broker, send orders, or claim live market data. Agent results are advisory. Human approval, broker reconciliation, data entitlement/freshness checks, kill switch, and execution state machine remain mandatory integration gates.

## Next steps
1. Run CI and fix all failures.
2. Review and merge this branch through a pull request only after review.
3. Audit the current Floot source and map these contracts to existing routes/endpoints without duplicating modules.
4. Add CrewAI as an optional orchestration adapter after checking dependency compatibility and model credentials.
5. Add persistent agent registry, audit store, and API contracts.
6. Integrate paper broker adapter and fault-injection tests; keep live trading disabled.

## Scaling policy
The three initial agents are a benchmark cohort, not a claim that 500 agents are implemented. Scale only after measuring accuracy, latency, failure rate, token/API cost, and cross-review quality.

# 500-Agent Autonomous Architecture — Akhand Arth Param AI

## Objective
Implement 500 registered specialist roles as a governed, on-demand agent workforce inside the existing Grand Master AI Trading Super Hub. 500 registered roles do **not** mean 500 continuously running model instances. Agents are activated per workflow, share typed contracts, and run under concurrency, latency, and compute budgets.

## Runtime choice
- **LangGraph**: primary stateful orchestration runtime; deterministic graph nodes, durable checkpoints, retries, and human approval interrupts.
- **CrewAI**: optional bounded specialist crews for research/debate experiments, not a second competing global orchestrator.
- **Ollama**: optional local model provider for privacy and no per-token API charge; hardware and electricity still cost money.
- **Docker Compose**: reproducible local development/test services.
- **Floot**: primary product UI and existing application; no replacement app.
- **GitHub**: source of truth, feature branches, reviews, CI and release history.

## Agent execution model
1. A request enters the Central Command API.
2. Policy router selects a small relevant cohort from the 500-role registry.
3. Data adapters validate provenance, timestamps, entitlements and freshness.
4. Research agents return typed evidence: conclusion, assumptions, confidence, citations/data references, model/version, and limitations.
5. Independent reviewers check critical claims and disagreements are recorded.
6. Deterministic strategy eligibility and risk services evaluate proposals.
7. A human Yes/No approval is bound to an immutable proposal hash and expiry.
8. Paper broker adapter executes; fills and order state are reconciled.
9. Audit service stores trace, costs, risk, approvals, and outcomes.

## Department map
20 departments × 25 specialist roles = 500 registered roles. Canonical IDs AAP-001 through AAP-500 are in config/agent_registry.json.

## Safety invariants
- All 500 agents are disabled by default; activation is on-demand and allowlisted.
- Agents have no broker-order or live-execution permissions.
- Agent confidence never overrides deterministic risk, stale-data gates, or user approval.
- Every trade proposal requires explicit user Yes/No approval.
- Paper mode is the only enabled trading mode at this stage.
- Per-trade planned risk ceiling remains 0.5% of configured paper capital, inclusive of estimated costs; it is not a guarantee against gaps or slippage.
- Global kill switch blocks new orders and requires broker/paper-state reconciliation.
- No secrets in source control; credentials stay in server-side managed secrets.
- Synthetic data is labelled and cannot be mistaken for exchange observations.

## Cost-aware scaling
- Start with 5 agents for one workflow, then 15, 25, 50, 100, and only later broader cohorts.
- Use local deterministic code for indicators, payoff, Greeks, risk, schemas, and data validation; do not spend LLM tokens on arithmetic that code can verify.
- Use a local Ollama model where hardware supports it; reserve hosted inference for tasks where local quality is inadequate.
- Cache data/features, batch independent read-only work, cap concurrency, and enforce per-run budgets.
- Do not launch all 500 agents per market event.

## Integration boundaries
- Floot: UI, existing app routes, approval console, dashboards.
- GitHub: registry, code, tests, pull requests and audit history.
- LangGraph: workflow state, routing, checkpoints and human-in-loop.
- Ollama: provider adapter only; cloud services must not assume localhost is reachable.
- Docker: local dev/test only until deployment architecture is reviewed.
- Dhan/NSE/BSE/MCX: adapters remain disabled until credentials, data rights, broker capabilities, and authenticated end-to-end tests are verified.

## Delivery gates
A role is defined when registered; implemented when executable code and tests exist; integrated when an end-to-end adapter test passes; operational only with monitoring, runbooks, and recovery tests. Documentation is not proof of operational status.



## Implemented workflow planning core

`src/agent_runtime/workflow.py` now defines a framework-neutral, ordered graph contract:
`validate_task → collect_evidence → independent_review → deterministic_risk → human_approval → paper_execution → audit_finalize`.
The current implementation builds and validates bounded plans only. It does not run agents, call LangGraph, connect model providers, or execute paper/live orders. All role definitions remain disabled. A LangGraph adapter is a later integration step after persistence, provider adapters, and execution-gate tests exist.

## Workflow runner delivery checkpoint

`src/agent_runtime/runner.py` provides a framework-neutral, fail-closed runner with injected service handlers. It enforces evidence collection, independent review, deterministic risk approval, explicit human approval for paper mode, paper execution, and audit finalization in that order. A denied approval skips execution; a failed review or risk gate prevents approval and execution; ambiguous execution results fail closed. Research mode never invokes approval or execution handlers.

The runner is an integration seam, not a deployed agent system. It does not call LLM providers, start the 500 role definitions, create a broker connection, or persist durable checkpoints. Those remain separate implementation and verification gates.

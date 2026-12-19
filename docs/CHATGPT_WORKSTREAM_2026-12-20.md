# ChatGPT-owned workstream — 20 Dec 2026

## Purpose
Advance work that does not consume Floot build actions. This document is an implementation contract and handoff for the existing Akhand Arth Param AI / Grand Master AI Trading Super Hub. It does not claim that application code has been deployed or that 500 agents are running.

## Verified starting point
- Existing Floot project: `85c43ee9-3f8c-49ea-aa6a-23dcf0d46161`.
- Existing GitHub repository: `15mj66-vir/Cir`.
- Feature matrix (19 Dec 2026): Python/FastAPI bridge, MQX scoring, cost-aware backtest core, immutable strategy evidence, risk gates, approval hashes, kill switch and audit/RBAC are recorded as implemented and tested; UI, multi-agent runtime, live data feeds and Dhan connectivity remain incomplete or unverified.
- Recorded test evidence: 46 Python tests and 2 bridge tests passed. These are not evidence of profitable strategies.
- Operating policy: ₹20,00,000 paper capital; max 0.5% risk per trade inclusive of costs; 2% and 5% risk modes prohibited; paper-first; live execution disabled by default and every live entry requires explicit user YES/NO approval.

## Work allocation
### ChatGPT / GitHub-owned (can progress without Floot)
1. Architecture and interface contracts; agent role taxonomy and registry validation.
2. API/data schemas, event contracts, threat model, test plans and acceptance criteria.
3. Research and validation methodology; synthetic fixtures clearly labeled as synthetic.
4. Documentation, dependency inventory, integration checklists and issue/PR preparation.
5. Review of accessible GitHub code and tests where repository contents are available.

### Floot-owned (wait for build quota)
1. Modify existing app files, build UI pages, add dependencies, run Floot checks and publish.
2. Integrate the service endpoints into the live app and run preview/device checks.
3. Deploy server-side integrations that require Floot project secrets or runtime.

### User / external authorization required
1. Broker/vendor OAuth or API authorization and lawful market-data subscriptions.
2. API credentials must be entered only through secure vendor authorization / encrypted secret storage, never in chat or source control.
3. Regulatory and broker approval (including applicable SEBI/exchange algo requirements) before live trading.

## Multi-agent architecture contract
Use a staged, bounded agent system rather than launching 500 unconstrained LLM calls.

- **Agent catalogue:** 500 specialist role definitions are a target registry, not 500 continuously running processes.
- **Execution tiers:** (A) deterministic data/indicator tools; (B) specialist analysis agents; (C) independent critic/risk agents; (D) coordinator; (E) human approval boundary.
- **Per-task dispatch:** select only relevant roles; enforce concurrency, token, time and cost budgets; cache deterministic results; record model/provider/version.
- **Evidence envelope:** every agent output carries `task_id`, `agent_id`, `role_version`, `input_hash`, `data_as_of`, `source_refs`, `confidence`, `limitations`, `output_schema_version` and `created_at`.
- **No authority escalation:** agents may propose and critique; only deterministic risk gates can authorize paper orders. No agent can bypass risk controls, enable live mode, or approve a live trade.
- **Consensus:** coordinator aggregates evidence and disagreements; risk critic can veto; missing/stale data yields `NO_TRADE`, not a guessed signal.
- **Audit:** append-only event log for dispatch, output, dissent, veto, approval and execution outcomes.

## Canonical interfaces
### Agent task
```json
{
  "task_id": "uuid",
  "objective": "analyze_symbol",
  "market": "NSE",
  "instrument": "SYMBOL",
  "timeframe": "5m",
  "data_snapshot_id": "immutable-snapshot-id",
  "required_roles": ["market_structure", "volatility", "risk_critic"],
  "mode": "paper",
  "deadline_ms": 15000
}
```

### Agent result
```json
{
  "task_id": "uuid",
  "agent_id": "agent.market_structure.001",
  "role_version": "1.0.0",
  "input_hash": "sha256",
  "data_as_of": "ISO-8601",
  "decision": "LONG|SHORT|NEUTRAL|NO_TRADE",
  "confidence": 0.0,
  "evidence": [],
  "risks": [],
  "limitations": [],
  "source_refs": [],
  "output_schema_version": "1.0.0"
}
```

### Coordinator decision
`PROPOSE_PAPER | NO_TRADE | REQUIRE_REVIEW`. Live execution is deliberately not a coordinator outcome.

## Minimum safety invariants
1. Position risk including estimated fees, taxes, slippage and gap allowance must not exceed 0.5% of configured capital per trade.
2. For ₹20,00,000 paper capital, the nominal ceiling is ₹10,000 per trade before accounting for all cost and gap buffers; actual permitted size must be lower when buffers apply.
3. No strategy result is marked validated without out-of-sample and forward-paper evidence.
4. No live order without a fresh, immutable user approval bound to exact instrument, side, quantity, price/limit, stop, expiry and risk snapshot.
5. Kill switch blocks new orders and initiates the configured safe close workflow; broker state must be reconciled.
6. Missing, stale, unlicensed or inconsistent market data blocks signal generation and order placement.
7. Secrets, OTPs, TOTP seeds and access tokens are never logged or committed.

## Immediate acceptance checklist
- [ ] Confirm repository source layout and branch ownership before changing application code.
- [ ] Map existing FastAPI endpoints to this task/result contract; preserve backwards compatibility.
- [ ] Add schema validation and contract tests for task/result envelopes.
- [ ] Add deterministic tests for timeout, duplicate task, stale snapshot, agent disagreement, veto and budget exhaustion.
- [ ] Add an agent registry with role/version/capability/cost metadata and no embedded credentials.
- [ ] Add a policy test proving agent output cannot enable live execution or bypass the 0.5% risk gate.
- [ ] Integrate UI only after Floot quota is available; then run app typecheck, tests, build and preview.

## Explicit non-claims
This workstream document is not an API connection, deployed agent runtime, live market-data subscription, broker authorization, completed UI, or profitability claim. All market-facing capabilities remain paper-only until separately validated and approved.

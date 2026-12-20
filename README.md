# Akhand Arth Param AI — Grand Master Trading Super Hub

A modular, research-first trading intelligence platform for Indian markets (NSE, BSE, F&O and MCX), designed for explainable analysis, controlled paper trading, and human-approved execution.

## Canonical project scope
The complete previously planned scope and dependency-aware implementation sequence is consolidated in [Master Scope & Sequence](docs/MASTER_SCOPE_AND_SEQUENCE.md). This is the single implementation backlog for the existing Super Hub; do not create a parallel application.

## Project status
This repository is the shared engineering foundation. Broker connectivity, market-data licensing, strategy validation, compliance registration and production execution must be verified independently before being treated as operational.

## Core principles
- Research and paper trading before any live deployment.
- Human Yes/No approval for every proposed live entry.
- No claim of guaranteed profits or loss-free trading.
- Per-trade planned-risk ceiling: 0.5% of configured paper-trading capital, inclusive of estimated brokerage, taxes, slippage and other execution costs. For ₹20,00,000 paper capital this is ₹10,000 planned risk per trade; actual fills can differ.
- ATR-based trailing-stop framework.
- Kill switch, order-state reconciliation, idempotency and audit trail are mandatory.
- API keys and broker credentials stay server-side in managed secrets; never commit secrets.
- Agent outputs are advisory until validated by deterministic risk and execution controls.

## Intended architecture
1. Market data adapters and data-quality checks.
2. Market microstructure and order-flow feature layer.
3. Regime, sector, instrument and multi-timeframe intelligence.
4. Strategy library, builder, backtesting and walk-forward validation.
5. Probability, formula, quant and risk engines.
6. Multi-agent research/review orchestration with independent specialist roles.
7. Central decision engine, command/control and human approval gate.
8. Broker adapter, paper execution, reconciliation and kill switch.
9. Monitoring, audit log, model/version registry and controlled self-correction workflow.

## Initial validation scope
Start with three representative setups:
- Trend Pullback + Institutional Confirmation
- Liquidity Sweep + Reversal Confirmation
- Breakout + Retest + Volume Expansion

Start with a small specialist-agent cohort and scale toward 500 only after measured quality, latency, reliability and cost gates pass. Do not activate thousands of generated strategies or hundreds of agents in production by default.

## Repository layout
- `docs/` — architecture, requirements, implementation and governance.
- `config/` — non-secret example configuration.
- `src/` — application modules (added incrementally).
- `tests/` — unit, integration and strategy validation tests.

## Quick start
```
pip install -e ".[dev]"
pytest
akhand-arth demo        # one synthetic paper trade; asks for your Yes/No
akhand-arth benchmark   # measures the agent cohort on synthetic scenarios
akhand-arth backtest --bars bars.csv --costs config/costs.example.json --strategy liquidity-sweep --walk-forward 1000 250
```
Build your own strategy as JSON: copy `config/strategy.example.json` and use `--spec` in place of `--strategy`.

The HTTP API for the Floot app: `pip install -e ".[api]"`, copy `config/api-settings.example.json` to `data/settings.json`, then follow the top of `src/akhand_arth/api.py`. The authenticated department task endpoints are documented in [Department Task API V1](docs/DEPARTMENT_TASK_API.md). All 20 departments are enabled for task intake/build coordination; five specialist orchestrators are registered in the API, but queue dispatch is currently restricted to the least-privileged `core-research` worker. The other departments are not thereby production-ready or independently running services.

There is no live-broker code in this repository.

## Development status
- [Work order status](docs/WORK_ORDER_STATUS.md): every item, what is done and what is needed
- [Audit report, 19 Dec 2026](docs/AUDIT_2026-12-19.md): what is built, what is not, known weaknesses
- [Master Scope & Sequence](docs/MASTER_SCOPE_AND_SEQUENCE.md)
- [Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Safety & Governance](docs/SAFETY_GOVERNANCE.md)
- [Phase 1 Delivery](docs/PHASE_1_DELIVERY.md)
- [Master implementation issue #3](https://github.com/15mj66-vir/Cir/issues/3)
- [Phase 1 draft PR #2](https://github.com/15mj66-vir/Cir/pull/2)

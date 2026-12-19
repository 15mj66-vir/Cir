# Akhand Arth Param AI — Grand Master Trading Super Hub

A modular, research-first trading intelligence platform for Indian markets (NSE, BSE, F&O and MCX), designed for explainable analysis, controlled paper trading, and human-approved execution.

## Project status
This repository is the shared engineering foundation. Broker connectivity, market-data licensing, strategy validation, compliance registration and production execution must be verified independently before being treated as operational.

## Core principles
- Research and paper trading before any live deployment.
- Human Yes/No approval for every proposed trade.
- No claim of guaranteed profits or loss-free trading.
- Per-trade risk ceiling: 0.5% of configured paper-trading capital, inclusive of estimated brokerage, taxes, slippage and other execution costs. For ₹20,00,000 paper capital this is ₹10,000 planned risk per trade; actual fills can differ.
- Kill switch, order-state reconciliation, idempotency and audit trail are mandatory.
- API keys and broker credentials stay server-side in managed secrets; never commit secrets.
- Agent outputs are advisory until validated by deterministic risk and execution controls.

## Intended architecture
1. Market data adapters and data-quality checks.
2. Market microstructure and order-flow feature layer.
3. Regime, sector, instrument and multi-timeframe intelligence.
4. Strategy library, builder, backtesting and walk-forward validation.
5. Probability and risk engines.
6. Multi-agent research/review orchestration with independent specialist roles.
7. Central decision engine and human approval gate.
8. Broker adapter, paper execution, reconciliation and kill switch.
9. Monitoring, audit log, model/version registry and self-correction workflow.

## Initial validation scope
Start with three representative setups:
- Trend Pullback + Institutional Confirmation
- Liquidity Sweep + Reversal Confirmation
- Breakout + Retest + Volume Expansion

Do not activate thousands of generated strategies or hundreds of agents in production by default. Build capability incrementally, benchmark it, and enable only components that pass tests.

## Repository layout
- `docs/` — architecture, requirements, implementation and governance.
- `config/` — non-secret example configuration.
- `src/` — application modules (added incrementally).
- `tests/` — unit, integration and strategy validation tests.

## Development status
See [Implementation Plan](docs/IMPLEMENTATION_PLAN.md), [Architecture](docs/ARCHITECTURE.md), and [Safety & Governance](docs/SAFETY_GOVERNANCE.md).

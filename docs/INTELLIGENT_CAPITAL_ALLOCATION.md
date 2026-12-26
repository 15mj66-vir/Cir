# Intelligent capital allocation engine

`build_capital_allocation` converts long-only minimum-variance optimizer
weights into constrained notional proposals. It is a research and paper
allocation component, not an execution adapter.

## Inputs

Each candidate provides:
- Unique asset identifier.
- Non-negative minimum-variance optimizer weight (used as a relative preference).
- Positive planned-risk fraction per unit of allocated notional.
- Hard liquidity/notional capacity supplied by an upstream liquidity estimator.

The caller supplies total capital, existing open positions, current equity and
peak equity. Existing exposure and planned risk consume the same portfolio
budgets as proposed allocations.

## Default controls

- Cash reserve: 10% of capital.
- Per-asset exposure: 35% of capital.
- Gross exposure: 100% of capital; no leverage.
- Per-position planned risk: 0.5% of capital.
- Aggregate open planned risk: 1.0% of capital.
- Emergency drawdown trigger: 1.5% from peak equity blocks new allocations.

The engine uses capped weighted water-filling: it preserves relative
minimum-variance weights while respecting asset concentration and liquidity
caps. It then scales all proposals to fit the remaining aggregate planned-risk
budget. It never creates synthetic capacity or uses leverage to fill a target.

## Fail-closed behavior

If existing portfolio exposure, concentration, planned risk or drawdown already
breaches a guardrail, the report contains no new allocations. Invalid or
duplicate candidates are rejected. If caps prevent full deployment, unallocated
capital remains cash; it is not redistributed beyond the stated constraints.

Planned risk is an estimate, not a guaranteed loss cap. Gaps, slippage,
illiquidity and execution failures can produce larger realized losses.
Explicit YES/NO approval remains required before any paper trade. Live orders
are not supported by this engine.

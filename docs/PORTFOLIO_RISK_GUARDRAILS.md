# Portfolio risk and capital-allocation guardrails

`evaluate_portfolio_risk` is a fail-closed pre-trade gate over currently open
positions. It reports gross market exposure, asset concentration, total planned
open risk, and peak-to-current equity drawdown.

## Current policy defaults

- Capital is explicit and must be positive.
- Single-position planned risk ceiling: 0.5% of capital.
- Aggregate open planned risk ceiling: 1.0% of capital.
- Emergency drawdown threshold: 1.5% from peak equity; at or above this level,
  new risk is blocked.
- Per-asset concentration ceiling: 35% of capital.
- Gross market exposure ceiling: 100% of capital (no leverage in this foundation).

These are planned-risk controls, not guarantees of realized loss. Gaps,
slippage, illiquidity, execution failures and market closures can cause actual
losses to exceed planned amounts. The emergency threshold is a trigger to
block new risk, not a claim that losses are capped at 1.5%.

## Inputs and boundaries

Each position supplies absolute market value and planned risk amount from an
upstream risk calculator. Planned risk must already include estimated costs.
Multiple positions in the same asset are aggregated for concentration checks.
The module does not infer missing risk, calculate derivatives Greeks, net
hedges, or place/close orders.

This is an analytics gate only. A separate approval workflow must still require
explicit user YES/NO before any paper trade. Live execution remains disabled.

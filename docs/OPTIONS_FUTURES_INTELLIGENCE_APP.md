# Options & Futures Intelligence App

## Product boundary
A dedicated specialist app inside Akhand Arth Param AI Trading Super Hub. It owns research, strategy construction, payoff analytics, volatility analysis, portfolio hedging, futures term structure and paper execution workflows. It is not a separate broker or an autonomous live-trading authorization.

## Specialist departments
- OF-01 Option Buying Intelligence
- OF-02 Option Selling Intelligence
- OF-03 Options Hedging & Portfolio Greeks
- OF-04 Futures Intelligence
- OF-05 Strategy Engineering & Payoff Lab
- OF-06 Volatility & Surface Lab
- OF-07 Options Execution & Liquidity
- OF-08 Options Risk Guardian

## Advanced tool roadmap
Option-chain/OI/volume/IV analytics; Greeks and scenario sensitivities; IV-RV spread and volatility surface/skew; probability and expected-value estimates; payoff/breakeven visualizer; margin/capital estimator; defined-risk strategy filter; dynamic delta/gamma/vega hedging; expiry/event/gap-risk monitor; bid-ask/depth/slippage estimator; futures basis, carry, term-structure and rollover analytics; multi-leg execution planner; portfolio stress/correlation; walk-forward backtester; paper-trading simulator; audit and risk-veto service.

## Strategy coverage
Buying: long calls/puts, debit verticals, calendars, diagonals and backspreads.
Selling: covered calls, cash-secured puts, credit verticals, iron condors/butterflies, strangles and straddles. Undefined-risk short structures are subject to strict stress and capital gates.
Hedging: protective puts, collars, married puts, delta/gamma/vega hedges and futures overlays.
Futures: basis/carry, calendar spreads, rollover and futures-options combinations.

## Mandatory strategy report
Every candidate must show assumptions, data timestamp/source, entry/exit/invalidation, expiry payoff, max gain/loss where bounded, breakevens, Greeks, margin estimate, liquidity, spread, slippage, fees/taxes, gap and expiry stress, scenario distribution, backtest period, out-of-sample results and failure modes.

## Safety gates
- Paper-first; no live broker route is enabled by this specification.
- Each live order, if separately authorized in a future compliant release, requires the user's explicit YES/NO approval.
- The central risk policy and independent Risk Guardian may veto any trade.
- Enforce the hub's per-trade planned-risk ceiling; never imply a guaranteed loss cap where gaps, slippage, assignment or short-option tail risk can exceed estimates.
- No strategy is promoted on in-sample profit alone. Require out-of-sample and walk-forward checks plus paper validation.

# Strategy Performance Intelligence V1

## Purpose

Calculate comparable performance metrics for strategies from explicitly identified closed trades. The engine does not assign strategy labels to accounting events: the caller must supply a stable strategy ID and a stable closed-trade ID for each observation.

## Metrics

- Trade count, wins, losses, breakeven count and win rate.
- Net expectancy per closed trade.
- Gross profit, gross loss, profit factor, average win and average loss.
- Average and median R-multiple using caller-supplied planned risk per trade.
- Maximum consecutive losing trades.
- Trade-equity peak-to-trough drawdown based on cumulative realized net P&L.
- Monthly realized P&L and fraction of positive months.

## Definitions and guardrails

Net P&L must already include all costs known to the caller. R-multiple is net P&L divided by that trade's planned risk amount; it is not calculated from a generic portfolio risk percentage. Missing or non-positive planned risk is rejected. A strategy with no losing trades has an undefined profit factor (None), not an infinite value.

Monthly grouping and chronological order use UTC-normalized close timestamps. Duplicate trade IDs are rejected to prevent double counting. Naive timestamps, non-finite P&L and invalid risk amounts are reported as errors.

The reported trade-equity drawdown is a strategy-level cumulative P&L drawdown, not account equity drawdown or a substitute for portfolio risk.

## Data linkage limitation

Accounting stores immutable strategy ID/version lineage against each BUY fill. The performance builder joins FIFO closed segments to that lineage. When a StrategyRegistry is supplied, it also verifies that each referenced version exists, its stored definition still matches its SHA-256 fingerprint, and its registered family matches the accounting metadata. Missing registry verification does not alter the computed trade math, so production reporting should pass the same registry used by the paper-entry gate.

## Safety

Pure analysis only. No broker access, market-data fetch, approval, or order submission occurs. Intended for paper-trading evaluation and research.

# Strategy Evidence Aggregation — Phase 1

## Purpose

Provide a deterministic descriptive view of the evidence already recorded by
`StrategyRegistry.list_evidence()`. The aggregator preserves the distinction
between research, backtest, independent review and paper-forward stages.

## Output

- Total record and unique run counts.
- Counts by evidence stage and outcome.
- Per-stage outcome counts, keeping failed and blocked evidence visible.
- Latest record per stage, ordered by UTC instant and then run ID.
- Explicit flags for any failed or blocked evidence.
- `promotion_decision: not_provided` to make clear that aggregation is not an approval.

## Validation and safety

- Reject malformed rows, unknown stage/outcome values, naive timestamps and
  duplicate run IDs; duplicates must not inflate evidence counts.
- Convert timestamps to UTC for deterministic latest-record comparison.
- Do not average metric fields: metric names, units and comparability are
  strategy-specific and require a separately governed metric schema.
- Do not calculate a single cross-stage pass rate or rank strategies.
- Do not infer profitability, market certification or readiness from these counts.
- No broker access, order placement, capital allocation or live execution.

## Integration contract

Call `StrategyRegistry.list_evidence(entity_id, after=cursor, limit=...)`
repeatedly until an empty page is returned, then pass the complete list to
`aggregate_strategy_evidence`. The current slice accepts an in-memory list;
a later integration can stream pages into a bounded accumulator without
changing the evidence semantics.

## Next gates

1. Add a paginated repository/service adapter that reads all evidence pages.
2. Add typed metric definitions with currency, units, sample size, data period,
   cost model, instrument and source provenance.
3. Add independent-review and multiple-testing controls without merging unlike
   test stages.
4. Keep promotion decisions separate and require explicit Risk Guardian and
   human governance; no automatic strategy promotion.

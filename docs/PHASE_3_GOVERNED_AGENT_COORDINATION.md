# Phase 3 — Governed Agent Coordination

## Delivered foundation

- Deterministic coordination of specialist findings.
- Unique-agent quorum; duplicate identities and non-advisory findings are rejected.
- Explicit `review_ready` versus `insufficient_independent_review` state.
- Output is a human-review packet only. It cannot place, modify, or cancel orders.

## Required operating boundaries

1. A specialist finding is evidence, not an instruction or approval.
2. A quorum does not imply consensus, correctness, profitability, or trade authorization.
3. Conflicting findings must remain visible to downstream review; do not silently average them.
4. Every proposed trade must pass deterministic instrument, data-quality, liquidity, cost, stop-distance and risk checks.
5. Planned per-trade risk remains capped at 0.5% including estimated costs; realized losses can exceed estimates during gaps, slippage, outages or rejected exits.
6. A named human must explicitly approve each proposal. No approval means no order.
7. Live broker execution remains disabled until separate adapter, compliance, paper-forward validation and explicit authorization work is completed.

## Next engineering increments

- Add evidence provenance and source freshness to each finding.
- Add conflict classification and specialist cross-review.
- Add a proposal state machine with immutable approval/audit records.
- Add deterministic event-driven orchestration and bounded retries.
- Add provider adapters only behind secrets management, timeouts, quotas and an offline test harness.
- Scale agent cohorts only after latency, cost, reliability and evaluation thresholds are measured. A 500-role catalogue is not evidence that 500 agents are running.

## Validation

The Phase 3 branch must pass Ruff and pytest in CI before this increment is considered validated. No PR merge is performed without the user's approval.

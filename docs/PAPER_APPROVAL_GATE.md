# Paper trade human approval gate

## Purpose

The approval gate is a deterministic control between trade proposal generation and any future paper-execution adapter. It records a human Yes/No decision against the exact proposal content.

## Enforced controls

- Only proposals whose `execution_mode` is `paper` are accepted.
- Every proposal has an expiry; expired proposals cannot be approved.
- A non-empty approver identity is required.
- A Yes decision requires the deterministic risk engine to allow the trade.
- Proposed lot count must equal the risk engine's approved quantity.
- Proposed estimated loss must remain within both the risk ceiling and the risk engine estimate.
- Each proposal ID receives one final decision only. Replays and decision changes are rejected.
- Approval is bound to a SHA-256 digest of the complete immutable proposal. Any changed entry, stop, size, strategy version, or expiry invalidates the approval check.
- A No decision is retained as an audit record and can never authorize paper execution.
- Expired approvals cease to validate.

## Important boundary

`PaperApprovalGate` does not place orders and has no broker API, Dhan, Angel One, or live-execution method. It returns an approval record and a validation result for a future paper-only executor to consume. A durable database-backed ledger, authenticated identity provider, audit export, and actual paper broker adapter remain separate implementation tasks.

A 0.5% planned-risk ceiling is not a guarantee of maximum realized loss. Gaps, slippage, fees, liquidity and execution failures can exceed a planned stop.

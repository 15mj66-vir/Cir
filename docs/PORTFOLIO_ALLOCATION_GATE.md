# Reconciled portfolio allocation gate

`build_reconciled_capital_allocation` is the final fail-closed bridge from
historical-data readiness and independently reconciled covariance analytics to
a constrained capital-allocation proposal.

The gate requires:
- a portfolio readiness report marked ready, with every asset individually
  ready and signal-eligible;
- converged portfolio analytics;
- an exact asset-universe match across analytics, readiness and reconciliation;
- reconciliation report identity, instrument and interval matching the
  analytics audit lineage;
- a non-empty timestamp fingerprint and stored dataset-batch lineage for every
  asset; and
- explicit planned-risk and liquidity-capacity inputs for every asset.

If any requirement is missing or mismatched, the gate raises an error rather
than creating a proposal. After passing the data gate, the existing capital
allocator still applies cash reserve, concentration, gross exposure, liquidity,
single-position risk, aggregate planned-risk and emergency drawdown limits.

The result is a `paper_only` proposal with `approval_required=True`. It does
not place paper or live orders. A separate workflow must collect explicit
YES/NO approval before any paper-trade action. Planned-risk controls are not a
guarantee of maximum realized loss.

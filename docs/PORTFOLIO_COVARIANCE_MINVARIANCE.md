# Portfolio covariance, correlation and minimum-variance engine

`analyze_portfolio` calculates simple periodic returns from timestamped closing
prices, then computes sample covariance and Pearson correlation matrices. It
solves a long-only, fully invested minimum-variance allocation using projected
gradient descent on the probability simplex.

## Input contract

- At least two named assets.
- Each asset has at least three finite, positive closing-price observations.
- Every timestamp is timezone-aware; timestamps are normalized to UTC.
- Duplicate timestamps within an asset are rejected.
- Only the exact intersection of timestamps across all assets is used.
- No forward-fill, interpolation, synthetic data, or automatic gap repair.
- Every asset must have positive sample variance.

## Optimizer assumptions

- Long-only weights in [0, 1].
- Weights sum to 1; no leverage or short selling.
- Sample covariance uses the unbiased denominator (n - 1).
- Annualized volatility uses the configured periods-per-year multiplier.
- No transaction costs, taxes, liquidity limits, lot-size constraints, expected
  return target, or options Greeks are included in this foundation.

## Safety and use

The caller must pass data from research-eligible, reconciled historical
datasets. This module does not independently verify licensing or source
independence. Non-convergence raises an error rather than returning an
unverified allocation. Outputs are research analytics only and are not trade
instructions or portfolio execution orders.

A production portfolio engine still needs rolling-window/out-of-sample
validation, shrinkage/robust covariance estimation, regime and stress tests,
constraints for holdings/liquidity/sector/asset class, costs and taxes, and
paper-trading approval integration.

## Dataset-version lineage

When price observations are loaded through `load_price_observations_from_store`,
each observation carries the immutable historical batch IDs linked to its
stored bar. `analyze_portfolio` includes the sorted, deduplicated batch IDs
per asset in `PortfolioAnalytics.dataset_lineage`. A bar can retain multiple
eligible batch IDs when the same source bar was imported under distinct
provenance versions. If any linked version is ineligible for research or signal
use, the store's signal-eligible read fails closed before analytics can run.

Directly constructed `PriceObservation` inputs may omit batch IDs; in that
case the corresponding lineage tuple is empty. Such direct mathematical
calculations must not be represented as store-backed or source-reconciled runs.

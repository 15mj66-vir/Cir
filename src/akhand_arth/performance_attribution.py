"""Single-period portfolio return attribution from explicit aligned inputs."""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class PerformanceAttribution:
    asset_returns: Mapping[str, float]
    beginning_weights: Mapping[str, float]
    asset_contributions: Mapping[str, float]
    portfolio_return: float
    benchmark_return: float | None
    active_return: float | None


def attribute_portfolio_performance(
    asset_returns: Mapping[str, float],
    beginning_weights: Mapping[str, float],
    *,
    benchmark_return: float | None = None,
) -> PerformanceAttribution:
    """Decompose portfolio return into beginning-weighted asset contributions.

    Asset returns and weights must cover the exact same universe and represent
    the same measurement period. Weights are long-only and fully invested.
    Benchmark-relative active return is omitted unless a benchmark return is
    explicitly supplied by the caller.
    """
    if not asset_returns or not beginning_weights:
        raise ValueError("asset returns and beginning weights are required")
    if set(asset_returns) != set(beginning_weights):
        raise ValueError("returns and weights must cover exactly the same assets")
    if any(not asset.strip() for asset in asset_returns):
        raise ValueError("asset identifiers cannot be blank")
    for value in asset_returns.values():
        if not math.isfinite(value) or value < -1:
            raise ValueError("asset returns must be finite and cannot be below -100%")
    for value in beginning_weights.values():
        if not math.isfinite(value) or value < 0:
            raise ValueError("beginning weights must be finite and non-negative")
    weight_sum = sum(beginning_weights.values())
    if not math.isclose(weight_sum, 1.0, rel_tol=0.0, abs_tol=1e-9):
        raise ValueError("beginning weights must sum to one")
    if benchmark_return is not None and (
        not math.isfinite(benchmark_return) or benchmark_return < -1
    ):
        raise ValueError("benchmark return must be finite and cannot be below -100%")

    contributions = {
        asset: beginning_weights[asset] * asset_returns[asset]
        for asset in sorted(asset_returns)
    }
    portfolio_return = sum(contributions.values())
    active_return = (
        portfolio_return - benchmark_return
        if benchmark_return is not None
        else None
    )
    return PerformanceAttribution(
        asset_returns=dict(asset_returns),
        beginning_weights=dict(beginning_weights),
        asset_contributions=contributions,
        portfolio_return=portfolio_return,
        benchmark_return=benchmark_return,
        active_return=active_return,
    )

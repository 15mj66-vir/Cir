"""Independent fail-closed Risk Guardian for paper allocation proposals."""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from .capital_allocation import CapitalAllocationReport
from .portfolio_analytics import PortfolioAnalytics
from .portfolio_risk import PortfolioPosition
from .portfolio_stress import CovarianceStressReport, ScenarioStressResult


@dataclass(frozen=True)
class RiskGuardianLimits:
    max_sector_weight: float = 0.50
    high_correlation_threshold: float = 0.85
    max_correlated_cluster_weight: float = 0.50
    max_stress_loss_fraction: float = 0.015
    max_var_fraction: float = 0.015


@dataclass(frozen=True)
class RiskGuardianReport:
    allowed: bool
    original_allocations: Mapping[str, float]
    adjusted_allocations: Mapping[str, float]
    sector_weights: Mapping[str, float]
    correlated_clusters: tuple[tuple[str, ...], ...]
    scaling_factors: Mapping[str, float]
    vetoes: tuple[str, ...]
    warnings: tuple[str, ...]
    approval_required: bool = True
    execution_mode: str = "paper_only"


def evaluate_risk_guardian(
    allocation: CapitalAllocationReport,
    analytics: PortfolioAnalytics,
    stress: CovarianceStressReport,
    *,
    asset_to_sector: Mapping[str, str],
    limits: RiskGuardianLimits = RiskGuardianLimits(),
    scenario_results: tuple[ScenarioStressResult, ...] = (),
    existing_positions: tuple[PortfolioPosition, ...] = (),
) -> RiskGuardianReport:
    """Independently constrain sector, correlated-cluster and stress exposure.

    This is a second, independent paper-allocation veto. It never submits an
    order. The correlation cluster rule conservatively scales the proposed
    allocations in each connected high-correlation component. The caller must
    rerun the primary allocation/risk gate on the adjusted proposals before
    seeking the user's YES/NO approval.
    """
    for name, value in (
        ("max_sector_weight", limits.max_sector_weight),
        ("max_correlated_cluster_weight", limits.max_correlated_cluster_weight),
        ("max_stress_loss_fraction", limits.max_stress_loss_fraction),
        ("max_var_fraction", limits.max_var_fraction),
    ):
        if not math.isfinite(value) or not 0 < value <= 1:
            raise ValueError(f"{name} must be within (0, 1]")
    if not math.isfinite(limits.high_correlation_threshold) or not (
        0 < limits.high_correlation_threshold <= 1
    ):
        raise ValueError("correlation threshold must be within (0, 1]")
    if not allocation.allowed:
        return RiskGuardianReport(
            False, {}, {}, {}, (), {}, ("primary allocation gate is blocked",), ()
        )
    proposed_assets = tuple(allocation.allocations)
    existing_exposure: dict[str, float] = {}
    for position in existing_positions:
        if (
            not position.asset.strip()
            or not math.isfinite(position.market_value)
            or position.market_value < 0
            or not math.isfinite(position.risk_amount)
            or position.risk_amount < 0
        ):
            raise ValueError("existing positions must have valid non-negative exposure and risk")
        existing_exposure[position.asset] = (
            existing_exposure.get(position.asset, 0.0) + position.market_value
        )
    assets = tuple(dict.fromkeys((*proposed_assets, *existing_exposure)))
    if not proposed_assets or set(assets) - set(analytics.assets):
        raise ValueError("proposed and existing assets must be present in analytics")
    if set(assets) - set(asset_to_sector) or any(
        not asset_to_sector[asset].strip() for asset in assets
    ):
        raise ValueError("sector mapping must cover every held and allocated asset")
    if not analytics.converged:
        raise ValueError("converged analytics are required for Risk Guardian")
    if not isinstance(stress, CovarianceStressReport):
        raise ValueError("a typed covariance stress report is required")
    if not math.isclose(stress.capital, allocation.capital, rel_tol=1e-9, abs_tol=1e-6):
            raise ValueError("covariance stress capital does not match allocation capital")
    expected_weights = {
            asset: (
                existing_exposure.get(asset, 0.0)
                + allocation.allocations.get(asset).allocation_amount
                if asset in allocation.allocations
                else existing_exposure.get(asset, 0.0)
            ) / allocation.capital
            for asset in analytics.assets
        }
    if set(stress.portfolio_weights) != set(analytics.assets):
        raise ValueError("covariance stress assets do not match held and proposed portfolio")
    if any(
            not math.isclose(
                stress.portfolio_weights[asset],
                expected_weights[asset],
                rel_tol=1e-7,
                abs_tol=1e-9,
            )
        for asset in analytics.assets
    ):
        raise ValueError("covariance stress weights do not match held and proposed portfolio")
    if (
        isinstance(stress.simulation_count, bool)
        or not isinstance(stress.simulation_count, int)
        or stress.simulation_count < 100
        or not math.isfinite(stress.confidence)
        or not 0.5 < stress.confidence < 1
    ):
        raise ValueError("valid covariance stress evidence is required")
    for metric_name in (
        "parametric_var",
        "parametric_expected_shortfall",
        "monte_carlo_var",
        "monte_carlo_expected_shortfall",
    ):
        metric = getattr(stress, metric_name, None)
        if metric is None or not math.isfinite(metric) or metric < 0:
            raise ValueError(f"{metric_name} must be finite and non-negative")
    if stress.parametric_expected_shortfall + 1e-9 < stress.parametric_var:
        raise ValueError("expected shortfall cannot be below parametric VaR")
    if stress.monte_carlo_expected_shortfall + 1e-9 < stress.monte_carlo_var:
        raise ValueError("Monte Carlo expected shortfall cannot be below Monte Carlo VaR")

    for left in assets:
        if left not in analytics.correlation:
            raise ValueError("correlation matrix is incomplete")
        for right in assets:
            try:
                correlation = analytics.correlation[left][right]
                reverse = analytics.correlation[right][left]
            except (KeyError, TypeError) as exc:
                raise ValueError("correlation matrix is incomplete") from exc
            if (
                not math.isfinite(correlation)
                or not math.isfinite(reverse)
                or not -1 <= correlation <= 1
                or not -1 <= reverse <= 1
                or not math.isclose(correlation, reverse, rel_tol=1e-7, abs_tol=1e-9)
            ):
                raise ValueError("correlation matrix must be finite, symmetric and bounded")
        if not math.isclose(analytics.correlation[left][left], 1.0, abs_tol=1e-7):
            raise ValueError("correlation matrix diagonal must equal one")

    for result in scenario_results:
        loss_fraction = result.loss_fraction_of_capital
        if not math.isfinite(loss_fraction) or loss_fraction < 0:
            raise ValueError("scenario loss fractions must be finite and non-negative")

    original = {
        asset: allocation.allocations[asset].allocation_amount
        for asset in proposed_assets
    }
    adjusted = dict(original)
    sectors: dict[str, list[str]] = {}
    for asset in assets:
        sectors.setdefault(asset_to_sector[asset], []).append(asset)
    sector_weights: dict[str, float] = {}
    warnings: list[str] = []
    vetoes: list[str] = []
    for sector, members in sectors.items():
        held = sum(existing_exposure.get(asset, 0.0) for asset in members)
        proposed = sum(adjusted.get(asset, 0.0) for asset in members)
        weight = (held + proposed) / allocation.capital
        sector_weights[sector] = weight
        if held / allocation.capital > limits.max_sector_weight + 1e-9:
            vetoes.append(f"{sector}: existing sector exposure exceeds concentration ceiling")
        elif weight > limits.max_sector_weight + 1e-9 and proposed > 0:
            available = max(0.0, limits.max_sector_weight * allocation.capital - held)
            factor = min(1.0, available / proposed)
            for asset in members:
                if asset in adjusted:
                    adjusted[asset] *= factor
            warnings.append(
                f"{sector}: new allocation scaled against existing sector exposure"
            )

    parent = {asset: asset for asset in assets}

    def find(asset: str) -> str:
        while parent[asset] != asset:
            parent[asset] = parent[parent[asset]]
            asset = parent[asset]
        return asset

    def union(left: str, right: str) -> None:
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[root_right] = root_left

    for index, left in enumerate(assets):
        for right in assets[index + 1:]:
            correlation = analytics.correlation[left][right]
            if not math.isfinite(correlation) or not -1 <= correlation <= 1:
                raise ValueError("correlation matrix contains invalid values")
            if abs(correlation) >= limits.high_correlation_threshold:
                union(left, right)
    components: dict[str, list[str]] = {}
    for asset in assets:
        components.setdefault(find(asset), []).append(asset)
    clusters = tuple(
        tuple(sorted(members))
        for members in components.values()
        if len(members) > 1
    )
    for cluster in clusters:
        held = sum(existing_exposure.get(asset, 0.0) for asset in cluster)
        proposed = sum(adjusted.get(asset, 0.0) for asset in cluster)
        weight = (held + proposed) / allocation.capital
        if held / allocation.capital > limits.max_correlated_cluster_weight + 1e-9:
            vetoes.append(
                "existing high-correlation cluster " + ", ".join(cluster)
                + " exceeds concentration ceiling"
            )
        elif weight > limits.max_correlated_cluster_weight + 1e-9 and proposed > 0:
            available = max(
                0.0,
                limits.max_correlated_cluster_weight * allocation.capital - held,
            )
            factor = min(1.0, available / proposed)
            for asset in cluster:
                if asset in adjusted:
                    adjusted[asset] *= factor
            warnings.append(
                "high-correlation cluster " + ", ".join(cluster)
                + ": new allocation scaled against existing exposure"
            )

    # Report final sector weights after all Guardian scaling, including
    # pre-existing holdings that cannot be resized by this proposal.
    sector_weights = {
        sector: (
            sum(existing_exposure.get(asset, 0.0) + adjusted.get(asset, 0.0) for asset in members)
            / allocation.capital
        )
        for sector, members in sectors.items()
    }

    if (
        stress.parametric_var / allocation.capital > limits.max_var_fraction
        or stress.monte_carlo_var / allocation.capital > limits.max_var_fraction
    ):
        vetoes.append("VaR exceeds Risk Guardian limit")
    if (
        stress.parametric_expected_shortfall / allocation.capital
        > limits.max_stress_loss_fraction
        or stress.monte_carlo_expected_shortfall / allocation.capital
        > limits.max_stress_loss_fraction
    ):
        vetoes.append("expected shortfall exceeds Risk Guardian limit")
    if any(
        result.loss_fraction_of_capital > limits.max_stress_loss_fraction
        for result in scenario_results
    ):
        vetoes.append("explicit stress scenario exceeds Risk Guardian loss limit")

    factors = {
        asset: adjusted[asset] / original[asset] if original[asset] else 1.0
        for asset in proposed_assets
    }
    return RiskGuardianReport(
        allowed=not vetoes,
        original_allocations=original,
        adjusted_allocations=adjusted if not vetoes else {},
        sector_weights=sector_weights,
        correlated_clusters=clusters,
        scaling_factors=factors,
        vetoes=tuple(vetoes),
        warnings=tuple(warnings),
    )

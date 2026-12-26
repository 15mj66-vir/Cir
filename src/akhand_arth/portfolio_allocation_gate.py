"""Fail-closed bridge from audited portfolio analytics to paper allocation proposals.

No order is submitted here. Every proposal remains subject to explicit YES/NO
paper-trade approval in a separate execution workflow.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from .capital_allocation import (
    AllocationCandidate,
    AssetAllocation,
    CapitalAllocationConstraints,
    CapitalAllocationReport,
    build_capital_allocation,
)
from .historical_reconciliation import ReconciliationReport
from .portfolio_analytics import PortfolioAnalytics
from .portfolio_readiness import BacktestReadinessReport
from .portfolio_risk import (
    PortfolioPosition,
    PortfolioRiskLimits,
    evaluate_portfolio_risk,
)
from .portfolio_risk_guardian import (
    RiskGuardianLimits,
    RiskGuardianReport,
    evaluate_risk_guardian,
)
from .portfolio_stress import (
    CovarianceStressReport,
    ScenarioStressResult,
    build_covariance_stress_report,
    build_historical_stress_scenarios,
    evaluate_stress_scenarios,
    PortfolioRiskAttribution,
    build_portfolio_risk_attribution,
)


@dataclass(frozen=True)
class GatedCapitalAllocation:
    """Allocation proposal plus immutable gate evidence and execution boundary."""

    allocation: CapitalAllocationReport
    readiness_passed: bool
    analytics_converged: bool
    reconciliation_report_ids: Mapping[str, str]
    dataset_batch_ids: Mapping[str, tuple[str, ...]]
    reconciliation_lineage: Mapping[str, Mapping[str, object]] = field(default_factory=dict)
    execution_mode: str = "paper_only"
    approval_required: bool = True
    risk_guardian_passed: bool = False
    risk_guardian_report: RiskGuardianReport | None = None
    covariance_stress_report: CovarianceStressReport | None = None
    historical_stress_results: tuple[ScenarioStressResult, ...] = ()
    risk_attribution: PortfolioRiskAttribution | None = None


def build_reconciled_capital_allocation(
    readiness: BacktestReadinessReport,
    analytics: PortfolioAnalytics,
    reconciliations: Mapping[str, ReconciliationReport],
    constraints: CapitalAllocationConstraints,
    *,
    planned_risk_fractions: Mapping[str, float],
    liquidity_capacities: Mapping[str, float],
    existing_positions: tuple[PortfolioPosition, ...] = (),
    current_equity: float,
    peak_equity: float,
) -> GatedCapitalAllocation:
    """Create a paper allocation proposal only from matching audited inputs.

    A readiness report, converged analytics, exact reconciliation report IDs,
    and non-empty stored dataset lineage are all mandatory. No data is inferred
    or substituted and no order-placement capability is exposed.
    """
    assets = set(analytics.assets)
    if not readiness.ready:
        raise ValueError("historical data readiness gate has not passed")
    if not analytics.converged:
        raise ValueError("portfolio analytics optimizer has not converged")
    if not assets or set(reconciliations) != assets:
        raise ValueError("reconciliation reports must exactly match analytics assets")
    if {item.asset for item in readiness.assets} != assets:
        raise ValueError("readiness assets must exactly match analytics assets")
    if set(analytics.reconciliation_lineage) != assets:
        raise ValueError("analytics reconciliation lineage is incomplete")
    if set(analytics.dataset_lineage) != assets:
        raise ValueError("analytics dataset lineage is incomplete")
    if set(planned_risk_fractions) != assets or set(liquidity_capacities) != assets:
        raise ValueError("risk and liquidity inputs must exactly match analytics assets")

    readiness_by_asset = {item.asset: item for item in readiness.assets}
    report_ids: dict[str, str] = {}
    batches: dict[str, tuple[str, ...]] = {}
    reconciliation_lineage: dict[str, Mapping[str, object]] = {}
    candidates: list[AllocationCandidate] = []
    for asset in analytics.assets:
        asset_readiness = readiness_by_asset[asset]
        report = reconciliations[asset]
        lineage = analytics.reconciliation_lineage[asset]
        if not asset_readiness.ready or not asset_readiness.signal_eligible:
            raise ValueError(f"{asset}: asset readiness gate has not passed")
        if asset_readiness.instrument_id != report.instrument_id:
            raise ValueError(f"{asset}: readiness instrument does not match reconciliation")
        if readiness.interval_seconds != report.interval_seconds:
            raise ValueError(f"{asset}: readiness interval does not match reconciliation")
        if not report.eligible_for_signal or report.reasons or report.discrepancies:
            raise ValueError(f"{asset}: reconciliation is not signal-eligible")
        if lineage.get("report_id") != report.report_id:
            raise ValueError(f"{asset}: reconciliation report identity mismatch")
        if lineage.get("instrument_id") != report.instrument_id:
            raise ValueError(f"{asset}: analytics instrument lineage mismatch")
        if lineage.get("interval_seconds") != report.interval_seconds:
            raise ValueError(f"{asset}: analytics interval lineage mismatch")
        if not lineage.get("matched_timestamps_sha256"):
            raise ValueError(f"{asset}: timestamp audit fingerprint is missing")
        batch_ids = tuple(analytics.dataset_lineage[asset])
        if not batch_ids or any(not item for item in batch_ids):
            raise ValueError(f"{asset}: stored dataset batch lineage is missing")
        report_ids[asset] = report.report_id
        batches[asset] = batch_ids
        reconciliation_lineage[asset] = dict(lineage)
        candidates.append(
            AllocationCandidate(
                asset=asset,
                minimum_variance_weight=analytics.minimum_variance_weights[asset],
                planned_risk_fraction=planned_risk_fractions[asset],
                liquidity_capacity=liquidity_capacities[asset],
            )
        )

    allocation = build_capital_allocation(
        tuple(candidates),
        constraints,
        existing_positions=existing_positions,
        current_equity=current_equity,
        peak_equity=peak_equity,
    )
    return GatedCapitalAllocation(
        allocation=allocation,
        readiness_passed=True,
        analytics_converged=True,
        reconciliation_report_ids=report_ids,
        dataset_batch_ids=batches,
        reconciliation_lineage=reconciliation_lineage,
    )


def build_guarded_reconciled_capital_allocation(
    readiness: BacktestReadinessReport,
    analytics: PortfolioAnalytics,
    reconciliations: Mapping[str, ReconciliationReport],
    constraints: CapitalAllocationConstraints,
    *,
    planned_risk_fractions: Mapping[str, float],
    liquidity_capacities: Mapping[str, float],
    stress: CovarianceStressReport | None = None,
    asset_to_sector: Mapping[str, str],
    scenario_results: tuple[ScenarioStressResult, ...] = (),
    guardian_limits: RiskGuardianLimits | None = None,
    existing_positions: tuple[PortfolioPosition, ...] = (),
    current_equity: float,
    peak_equity: float,
    stress_confidence: float = 0.95,
    stress_simulation_count: int = 20_000,
    stress_seed: int = 17,
    stress_horizon_periods: int = 1,
    stress_volatility_multiplier: float = 1.0,
    stress_correlation_fraction: float = 0.0,
) -> GatedCapitalAllocation:
    """Run primary gate, build/verify portfolio stress, then revalidate.

    When stress is omitted, the gate constructs it from the exact combined
    existing-plus-proposed portfolio. Caller-supplied reports remain supported
    only as independently identity-checked evidence in the Risk Guardian.
    """
    initial = build_reconciled_capital_allocation(
        readiness,
        analytics,
        reconciliations,
        constraints,
        planned_risk_fractions=planned_risk_fractions,
        liquidity_capacities=liquidity_capacities,
        existing_positions=existing_positions,
        current_equity=current_equity,
        peak_equity=peak_equity,
    )
    if not initial.allocation.allowed:
        return initial
    combined_exposure = {asset: 0.0 for asset in analytics.assets}
    for position in existing_positions:
        if position.asset not in combined_exposure:
            raise ValueError("existing position assets must be present in analytics")
        combined_exposure[position.asset] += position.market_value
    for asset, item in initial.allocation.allocations.items():
        combined_exposure[asset] += item.allocation_amount
    if sum(combined_exposure.values()) > constraints.capital + 1e-7:
        raise ValueError("combined portfolio exposure exceeds allocation capital")
    if stress is None:
        stress = build_covariance_stress_report(
            analytics,
            weights={
                asset: exposure / constraints.capital
                for asset, exposure in combined_exposure.items()
            },
            capital=constraints.capital,
            confidence=stress_confidence,
            simulation_count=stress_simulation_count,
            seed=stress_seed,
            horizon_periods=stress_horizon_periods,
            volatility_multiplier=stress_volatility_multiplier,
            correlation_stress_fraction=stress_correlation_fraction,
        )
    historical_scenarios = build_historical_stress_scenarios(analytics)
    initial_scenario_results = evaluate_stress_scenarios(
        combined_exposure,
        historical_scenarios,
        capital=constraints.capital,
        emergency_drawdown_fraction=constraints.emergency_drawdown_fraction,
    )
    all_initial_scenarios = tuple(scenario_results) + initial_scenario_results
    guardian = evaluate_risk_guardian(
        initial.allocation,
        analytics,
        stress,
        asset_to_sector=asset_to_sector,
        limits=guardian_limits or RiskGuardianLimits(),
        scenario_results=all_initial_scenarios,
        existing_positions=existing_positions,
    )
    if not guardian.allowed:
        blocked = replace(
            initial.allocation,
            allowed=False,
            allocations={},
            proposed_exposure=0.0,
            total_planned_risk=sum(item.risk_amount for item in existing_positions),
            violations=guardian.vetoes,
        )
        return replace(
            initial,
            allocation=blocked,
            risk_guardian_passed=False,
            risk_guardian_report=guardian,
        )

    expected_assets = set(initial.allocation.allocations)
    if (
        set(guardian.adjusted_allocations) != expected_assets
        or set(guardian.scaling_factors) != expected_assets
    ):
        raise ValueError("Risk Guardian output must exactly match proposed assets")

    adjusted_allocations: dict[str, AssetAllocation] = {}
    position_totals: dict[str, tuple[float, float]] = {}
    for position in existing_positions:
        exposure, risk = position_totals.get(position.asset, (0.0, 0.0))
        position_totals[position.asset] = (
            exposure + position.market_value,
            risk + position.risk_amount,
        )
    for asset, amount in guardian.adjusted_allocations.items():
        original_item = initial.allocation.allocations[asset]
        factor = guardian.scaling_factors[asset]
        if (
            not math.isfinite(amount)
            or amount < 0
            or not math.isfinite(factor)
            or not 0 <= factor <= 1
        ):
            raise ValueError("Risk Guardian returned invalid adjusted allocation")
        if amount > original_item.allocation_amount + 1e-7:
            raise ValueError("Risk Guardian cannot increase an allocation")
        if amount > original_item.liquidity_capacity + 1e-7:
            raise ValueError(f"{asset}: guarded allocation exceeds liquidity capacity")
        risk_amount = original_item.planned_risk_amount * factor
        expected_risk = (
            original_item.planned_risk_amount * amount
            / original_item.allocation_amount
            if original_item.allocation_amount > 0
            else 0.0
        )
        if not math.isclose(risk_amount, expected_risk, rel_tol=1e-7, abs_tol=1e-7):
            raise ValueError("guarded allocation and planned risk scaling diverged")
        adjusted_allocations[asset] = AssetAllocation(
            asset=asset,
            target_weight=amount / constraints.capital,
            allocation_amount=amount,
            planned_risk_amount=risk_amount,
            liquidity_capacity=original_item.liquidity_capacity,
        )
        exposure, risk = position_totals.get(asset, (0.0, 0.0))
        position_totals[asset] = (exposure + amount, risk + risk_amount)

    # Aggregate same-asset positions before the final gate so splitting one
    # position into multiple rows cannot bypass its single-position risk cap.
    proposed_positions = tuple(
        PortfolioPosition(asset, exposure, risk)
        for asset, (exposure, risk) in position_totals.items()
    )

    risk_limits = PortfolioRiskLimits(
        capital=constraints.capital,
        max_asset_weight=constraints.max_asset_weight,
        max_gross_exposure_fraction=constraints.max_gross_exposure_fraction,
        max_single_position_risk_fraction=constraints.max_single_position_risk_fraction,
        max_total_open_risk_fraction=constraints.max_total_open_risk_fraction,
        emergency_drawdown_fraction=constraints.emergency_drawdown_fraction,
    )
    final_risk = evaluate_portfolio_risk(
        tuple(proposed_positions),
        risk_limits,
        current_equity=current_equity,
        peak_equity=peak_equity,
    )
    proposed_total = sum(item.allocation_amount for item in adjusted_allocations.values())
    total_risk = sum(item.risk_amount for item in proposed_positions)
    violations = list(final_risk.violations)
    if final_risk.gross_exposure > (
        constraints.capital * constraints.max_gross_exposure_fraction + 1e-7
    ):
        violations.append("final guarded exposure exceeds gross exposure limit")
    if final_risk.gross_exposure > (
        constraints.capital - initial.allocation.reserved_cash + 1e-7
    ):
        violations.append("final guarded exposure breaches reserved cash")
    final_stress = build_covariance_stress_report(
        analytics,
        weights={
            asset: exposure / constraints.capital
            for asset, (exposure, _) in position_totals.items()
        } | {
            asset: 0.0
            for asset in analytics.assets
            if asset not in position_totals
        },
        capital=constraints.capital,
        confidence=stress.confidence,
        simulation_count=stress.simulation_count,
        seed=stress.seed,
        horizon_periods=stress_horizon_periods,
        volatility_multiplier=stress.volatility_multiplier,
        correlation_stress_fraction=stress.correlation_stress_fraction,
    )
    effective_limits = guardian_limits or RiskGuardianLimits()
    final_attribution = build_portfolio_risk_attribution(analytics, final_stress)
    final_historical_scenarios = build_historical_stress_scenarios(analytics)
    final_scenario_results = evaluate_stress_scenarios(
        {
            asset: exposure
            for asset, (exposure, _) in position_totals.items()
        } | {
            asset: 0.0
            for asset in analytics.assets
            if asset not in position_totals
        },
        final_historical_scenarios,
        capital=constraints.capital,
        emergency_drawdown_fraction=constraints.emergency_drawdown_fraction,
    )
    if any(
        result.loss_fraction_of_capital > effective_limits.max_stress_loss_fraction
        for result in final_scenario_results
    ):
        violations.append("final adjusted historical stress exceeds Risk Guardian loss limit")
    if (
        final_stress.parametric_var / constraints.capital > effective_limits.max_var_fraction
        or final_stress.monte_carlo_var / constraints.capital > effective_limits.max_var_fraction
    ):
        violations.append("final adjusted covariance VaR exceeds Risk Guardian limit")
    if (
        final_stress.parametric_expected_shortfall / constraints.capital
        > effective_limits.max_stress_loss_fraction
        or final_stress.monte_carlo_expected_shortfall / constraints.capital
        > effective_limits.max_stress_loss_fraction
    ):
        violations.append("final adjusted covariance expected shortfall exceeds Risk Guardian limit")

    final_allocation = CapitalAllocationReport(
        allowed=not violations,
        capital=constraints.capital,
        reserved_cash=initial.allocation.reserved_cash,
        existing_exposure=initial.allocation.existing_exposure,
        proposed_exposure=proposed_total,
        remaining_cash=max(
            0.0,
            constraints.capital - initial.allocation.existing_exposure - proposed_total,
        ),
        total_planned_risk=total_risk,
        allocations=adjusted_allocations if not violations else {},
        violations=tuple(violations),
    )
    return replace(
        initial,
        allocation=final_allocation,
        risk_guardian_passed=not violations,
        risk_guardian_report=guardian,
        covariance_stress_report=final_stress,
        historical_stress_results=final_scenario_results,
        risk_attribution=final_attribution,
    )

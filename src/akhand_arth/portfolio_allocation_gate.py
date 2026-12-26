"""Fail-closed bridge from audited portfolio analytics to paper allocation proposals.

No order is submitted here. Every proposal remains subject to explicit YES/NO
paper-trade approval in a separate execution workflow.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .capital_allocation import (
    AllocationCandidate,
    CapitalAllocationConstraints,
    CapitalAllocationReport,
    build_capital_allocation,
)
from .historical_reconciliation import ReconciliationReport
from .portfolio_analytics import PortfolioAnalytics
from .portfolio_readiness import BacktestReadinessReport
from .portfolio_risk import PortfolioPosition


@dataclass(frozen=True)
class GatedCapitalAllocation:
    """Allocation proposal plus immutable gate evidence and execution boundary."""

    allocation: CapitalAllocationReport
    readiness_passed: bool
    analytics_converged: bool
    reconciliation_report_ids: Mapping[str, str]
    dataset_batch_ids: Mapping[str, tuple[str, ...]]
    execution_mode: str = "paper_only"
    approval_required: bool = True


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
    )

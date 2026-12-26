"""Reconciliation-gated paper portfolio risk and performance dashboard."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .paper_accounting import PaperAccountingReconciliation, PaperAccountSnapshot
from .paper_attribution import PaperAttributionReport
from .paper_performance import PaperPerformanceReport
from .portfolio_risk import PortfolioRiskReport
from .portfolio_risk_guardian import RiskGuardianReport


@dataclass(frozen=True)
class PaperPortfolioRiskDashboard:
    total_equity: float
    cash_balance: float
    market_value: float
    cash_fraction: float
    capital_utilization_fraction: float
    realized_pnl: float
    unrealized_pnl: float
    total_pnl: float
    gross_exposure_fraction: float
    planned_open_risk_fraction: float
    current_drawdown_fraction: float
    asset_weights: dict[str, float]
    sector_weights: dict[str, float]
    sector_pnl: dict[str, float]
    risk_allowed: bool
    guardian_allowed: bool
    accounting_reconciled: bool
    performance_total_return: float | None
    performance_max_drawdown: float | None
    alerts: tuple[str, ...]
    execution_mode: str = "paper_only"


def build_paper_portfolio_risk_dashboard(
    snapshot: PaperAccountSnapshot,
    reconciliation: PaperAccountingReconciliation,
    risk: PortfolioRiskReport,
    guardian: RiskGuardianReport,
    attribution: PaperAttributionReport,
    *,
    performance: PaperPerformanceReport | None = None,
) -> PaperPortfolioRiskDashboard:
    """Compose audited paper-account, portfolio-risk and Guardian evidence.

    This function deliberately requires a successful accounting reconciliation.
    It does not infer marks, capital, sector mappings or risk inputs.
    """
    if not reconciliation.reconciled:
        raise ValueError("paper dashboard blocked: accounting is not reconciled")
    values = (
        snapshot.total_equity,
        snapshot.cash_balance,
        snapshot.market_value,
        risk.gross_exposure_fraction,
        risk.total_open_risk_fraction,
        risk.current_drawdown_fraction,
        attribution.total_pnl,
    )
    if any(not math.isfinite(value) for value in values):
        raise ValueError("paper dashboard inputs must be finite")
    if snapshot.total_equity <= 0 or snapshot.cash_balance < 0:
        raise ValueError("paper dashboard requires positive equity and non-negative cash")
    if not guardian.allowed and guardian.adjusted_allocations:
        raise ValueError("vetoed Risk Guardian report cannot contain adjusted allocations")

    alerts: list[str] = []
    if not risk.allowed:
        alerts.extend("Risk: " + item for item in risk.violations)
    if not guardian.allowed:
        alerts.extend("Risk Guardian: " + item for item in guardian.vetoes)
    alerts.extend("Risk Guardian warning: " + item for item in guardian.warnings)
    if not snapshot.positions:
        alerts.append("No open paper positions")
    if performance is not None and performance.max_drawdown_fraction >= 0.015:
        alerts.append("Performance drawdown has reached the 1.5% emergency review threshold")

    sector_weights = {
        item.sector: item.exposure_fraction for item in attribution.sector_attribution
    }
    sector_pnl = {
        item.sector: item.total_pnl for item in attribution.sector_attribution
    }
    cash_fraction = snapshot.cash_balance / snapshot.total_equity
    return PaperPortfolioRiskDashboard(
        total_equity=snapshot.total_equity,
        cash_balance=snapshot.cash_balance,
        market_value=snapshot.market_value,
        cash_fraction=cash_fraction,
        capital_utilization_fraction=snapshot.market_value / snapshot.total_equity,
        realized_pnl=snapshot.realized_pnl,
        unrealized_pnl=snapshot.unrealized_pnl,
        total_pnl=attribution.total_pnl,
        gross_exposure_fraction=risk.gross_exposure_fraction,
        planned_open_risk_fraction=risk.total_open_risk_fraction,
        current_drawdown_fraction=risk.current_drawdown_fraction,
        asset_weights=dict(risk.asset_weights),
        sector_weights=sector_weights,
        sector_pnl=sector_pnl,
        risk_allowed=risk.allowed,
        guardian_allowed=guardian.allowed,
        accounting_reconciled=reconciliation.reconciled,
        performance_total_return=(
            performance.total_return_fraction if performance else None
        ),
        performance_max_drawdown=(
            performance.max_drawdown_fraction if performance else None
        ),
        alerts=tuple(alerts),
    )

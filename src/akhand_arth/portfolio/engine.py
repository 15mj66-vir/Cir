"""Orchestrate the daily paper-portfolio research pipeline."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from .config import PortfolioEngineConfig
from .correlation import CorrelationReport, build_correlation_report
from .data import ASSET_UNIVERSE, DailyBar, DailyMarketStore, returns_panel
from .optimization import MinimumVarianceResult, minimum_variance_weights


@dataclass(frozen=True)
class PortfolioResearchSnapshot:
    """One reproducible research snapshot; this object cannot submit orders."""

    config: PortfolioEngineConfig
    bar_count: int
    correlation: CorrelationReport
    allocation: MinimumVarianceResult


def run_daily_portfolio_research(
    bars: Iterable[DailyBar],
    symbols: tuple[str, ...],
    *,
    config: PortfolioEngineConfig | None = None,
    store: DailyMarketStore | None = None,
    max_weight: float = 0.50,
) -> PortfolioResearchSnapshot:
    """Persist eligible bars, estimate relationships and optimize long-only weights.

    All selected assets must share at least config.minimum_observations return dates.
    No forward-filling, order execution, or trade approval is performed here.
    """
    active_config = config or PortfolioEngineConfig()
    selected = tuple(sorted(set(symbols)))
    if len(selected) < 2 or len(selected) != len(symbols):
        raise ValueError("select at least two unique symbols")
    incoming = list(bars)
    if store is not None:
        store.upsert(incoming)
        eligible = store.read(entitled_only=True, adjusted_only=True)
    else:
        eligible = [
            bar for bar in incoming
            if bar.entitlement_verified and bar.adjusted
        ]
    selected_bars = [bar for bar in eligible if bar.symbol in selected]
    present = {bar.symbol for bar in selected_bars}
    missing = set(selected) - present
    if missing:
        raise ValueError(f"missing eligible daily bars for: {', '.join(sorted(missing))}")

    panel = returns_panel(selected_bars)
    panel = {symbol: panel[symbol] for symbol in selected}
    report = build_correlation_report(
        panel,
        windows=active_config.rolling_windows,
        min_observations=active_config.minimum_observations,
    )
    risk_indicators = {
        spec.symbol for spec in ASSET_UNIVERSE
        if spec.instrument_kind == "risk_indicator"
    }
    allocation_symbols = tuple(
        symbol for symbol in report.symbols if symbol not in risk_indicators
    )
    if len(allocation_symbols) < 2:
        raise ValueError("at least two non-risk-indicator assets are required for allocation")
    covariance_matrix = [
        [
            report.covariance_daily[left][right]
            for right in allocation_symbols
        ]
        for left in allocation_symbols
    ]
    allocation = minimum_variance_weights(
        allocation_symbols,
        covariance_matrix,
        max_weight=max_weight,
        annualization_days=active_config.annualization_days,
    )
    return PortfolioResearchSnapshot(
        config=active_config,
        bar_count=len(selected_bars),
        correlation=report,
        allocation=allocation,
    )

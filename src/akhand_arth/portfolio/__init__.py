"""Daily multi-asset portfolio research primitives; paper-only by design."""
from .config import PortfolioEngineConfig
from .correlation import CorrelationReport, build_correlation_report
from .data import (
    ASSET_UNIVERSE,
    DailyBar,
    DailyMarketStore,
    load_daily_csv,
    returns_panel,
)
from .engine import PortfolioResearchSnapshot, run_daily_portfolio_research
from .optimization import MinimumVarianceResult, minimum_variance_weights

__all__ = [
    "ASSET_UNIVERSE",
    "CorrelationReport",
    "DailyBar",
    "DailyMarketStore",
    "MinimumVarianceResult",
    "PortfolioEngineConfig",
    "PortfolioResearchSnapshot",
    "build_correlation_report",
    "load_daily_csv",
    "minimum_variance_weights",
    "returns_panel",
    "run_daily_portfolio_research",
]

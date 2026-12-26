"""Daily multi-asset portfolio research primitives; paper-only by design."""
from .config import PortfolioEngineConfig
from .correlation import CorrelationReport, build_correlation_report
from .data import (
    ASSET_UNIVERSE,
    DailyBar,
    DailyMarketStore,
    complete_case_panel,
    load_daily_csv,
    returns_panel,
)
from .dhan_history import (
    DhanHistoricalDailyClient,
    DhanHistoricalError,
    DhanHistoricalInstrument,
    DhanHistoricalInstrumentRegistry,
    HistoricalCandle,
)
from .engine import PortfolioResearchSnapshot, run_daily_portfolio_research
from .optimization import MinimumVarianceResult, minimum_variance_weights
from .validation import (
    DailyDataValidationReport,
    DailyDataValidator,
    load_exchange_sessions_csv,
)

__all__ = [
    "ASSET_UNIVERSE",
    "CorrelationReport",
    "DailyBar",
    "DailyMarketStore",
    "DailyDataValidationReport",
    "DailyDataValidator",
    "DhanHistoricalDailyClient",
    "DhanHistoricalError",
    "DhanHistoricalInstrument",
    "DhanHistoricalInstrumentRegistry",
    "HistoricalCandle",
    "MinimumVarianceResult",
    "PortfolioEngineConfig",
    "PortfolioResearchSnapshot",
    "build_correlation_report",
    "complete_case_panel",
    "load_daily_csv",
    "load_exchange_sessions_csv",
    "minimum_variance_weights",
    "returns_panel",
    "run_daily_portfolio_research",
]

"""Department 21 — Money Making Intelligence.

One engine, many strategies, one independent risk guardian:
regime detection -> strategy library -> validation -> T-644 score -> selection -> risk -> proposal.
Everything here is advisory and paper-only. No module in this package places orders.
"""

from .features import Series, build_series, split_on_jumps
from .library import LIBRARY, StrategyDef
from .regimes import Trend, Volatility, market_trend
from .scoring import composite_score

__all__ = [
    "LIBRARY",
    "Series",
    "StrategyDef",
    "Trend",
    "Volatility",
    "build_series",
    "composite_score",
    "market_trend",
    "split_on_jumps",
]

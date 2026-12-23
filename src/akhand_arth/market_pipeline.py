"""Fail-closed bridge from routed market data to advisory risk readiness.

This module does not create a signal, proposal, approval, or broker order. It only
checks whether the supplied data and independently supplied risk request are fit
for further human-reviewed research.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from .contracts import RiskDecision, RiskRequest
from .feeds import FeedRouter
from .indicators import Regime, classify_regime
from .market_data import DepthSnapshot, TradeEvent, Venue
from .microstructure import FlowFeatures, compute_features
from .risk import evaluate_risk

if TYPE_CHECKING:
    from .bars import Bar


@dataclass(frozen=True)
class MarketPipelineResult:
    data_eligible: bool
    risk_ready: bool
    quality_reasons: tuple[str, ...]
    flow: FlowFeatures | None
    regime: Regime
    risk: RiskDecision | None
    reasons: tuple[str, ...]


def _bar_window_problem(bars: list[Bar], now: datetime) -> str | None:
    """Reject unordered or future-dated bars before regime calculations.

    Bar is a completed-bar contract. This guard prevents a caller from passing
    future timestamps or a reordered window into the regime classifier.
    """
    if any(bar.time > now for bar in bars):
        return "bar window contains a future-dated bar"
    unordered = any(
        current.time <= previous.time for previous, current in zip(bars, bars[1:], strict=False)
    )
    if unordered:
        return "bar window timestamps must be strictly increasing"
    return None


def evaluate_market_pipeline(
    router: FeedRouter,
    *,
    venue: Venue,
    instrument_id: str,
    since: datetime,
    now: datetime,
    bars: list[Bar],
    risk_request: RiskRequest,
) -> MarketPipelineResult:
    """Validate a routed event window before computing advisory features/risk.

    A failed quality check short-circuits all downstream calculations. At least
    two valid depth snapshots and a known, chronological, non-future bar regime
    are required.
    """
    events, quality = router.snapshot(venue, instrument_id, since, now)
    if not quality.eligible:
        return MarketPipelineResult(
            False,
            False,
            tuple(quality.reasons),
            None,
            Regime.UNKNOWN,
            None,
            ("market data failed the fail-closed quality gate",),
        )

    bar_problem = _bar_window_problem(bars, now)
    if bar_problem is not None:
        return MarketPipelineResult(
            True,
            False,
            (),
            None,
            Regime.UNKNOWN,
            None,
            (bar_problem,),
        )

    books = [event for event in events if isinstance(event, DepthSnapshot)]
    trades = [event for event in events if isinstance(event, TradeEvent)]
    if len(books) < 2:
        return MarketPipelineResult(
            True,
            False,
            (),
            None,
            Regime.UNKNOWN,
            None,
            ("at least two depth snapshots are required",),
        )

    try:
        flow = compute_features(books, trades)
    except (ValueError, ZeroDivisionError) as exc:
        return MarketPipelineResult(
            True,
            False,
            (),
            None,
            Regime.UNKNOWN,
            None,
            (f"microstructure calculation failed: {type(exc).__name__}",),
        )

    regime = classify_regime(bars)
    if regime is Regime.UNKNOWN:
        return MarketPipelineResult(
            True,
            False,
            (),
            flow,
            regime,
            None,
            ("completed bars are insufficient to classify market regime",),
        )

    decision = evaluate_risk(risk_request)
    reasons = tuple(decision.reasons)
    return MarketPipelineResult(
        True,
        decision.allowed,
        (),
        flow,
        regime,
        decision,
        reasons,
    )

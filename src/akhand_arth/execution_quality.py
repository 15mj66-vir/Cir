"""Pre-trade quote quality and slippage-budget gate.

All quote values are supplied by a trusted market-data adapter. This module
never fabricates a quote and fails closed on stale or incomplete depth.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class ExecutionQualityError(ValueError):
    """Invalid quote or execution policy input."""


class ExecutionSide(StrEnum):
    BUY = "buy"
    SELL = "sell"


@dataclass(frozen=True)
class QuoteLevel:
    price: float
    quantity: int

    def __post_init__(self) -> None:
        if not math.isfinite(self.price) or self.price <= 0 or self.quantity <= 0:
            raise ExecutionQualityError("quote level price and quantity must be positive")


@dataclass(frozen=True)
class MarketQuoteSnapshot:
    instrument_id: str
    bid_levels: tuple[QuoteLevel, ...]
    ask_levels: tuple[QuoteLevel, ...]
    observed_at: datetime
    source: str
    sequence: int

    def __post_init__(self) -> None:
        if not self.instrument_id.strip() or not self.source.strip():
            raise ExecutionQualityError("instrument and quote source are required")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ExecutionQualityError("quote timestamp must be timezone-aware")
        if self.sequence < 0 or not self.bid_levels or not self.ask_levels:
            raise ExecutionQualityError("quote sequence and both sides of depth are required")
        if any(
            self.bid_levels[index].price < self.bid_levels[index + 1].price
            for index in range(len(self.bid_levels) - 1)
        ):
            raise ExecutionQualityError("bid levels must be sorted best-to-worst")
        if any(
            self.ask_levels[index].price > self.ask_levels[index + 1].price
            for index in range(len(self.ask_levels) - 1)
        ):
            raise ExecutionQualityError("ask levels must be sorted best-to-worst")
        if self.bid_levels[0].price >= self.ask_levels[0].price:
            raise ExecutionQualityError("crossed or locked quote is not accepted")


@dataclass(frozen=True)
class ExecutionQualityPolicy:
    max_quote_age: timedelta = timedelta(milliseconds=1500)
    max_spread_bps: float = 20.0
    max_slippage_bps: float = 15.0
    min_top_level_quantity: int = 1

    def __post_init__(self) -> None:
        if self.max_quote_age.total_seconds() <= 0:
            raise ExecutionQualityError("max quote age must be positive")
        if (
            not math.isfinite(self.max_spread_bps)
            or not math.isfinite(self.max_slippage_bps)
            or self.max_spread_bps <= 0
            or self.max_slippage_bps <= 0
            or self.min_top_level_quantity <= 0
        ):
            raise ExecutionQualityError("spread, slippage and depth limits must be positive")


@dataclass(frozen=True)
class ExecutionQualityDecision:
    allowed: bool
    reasons: tuple[str, ...]
    reference_price: float | None
    spread_bps: float | None
    slippage_bps: float | None
    requested_quantity: int
    quote_sequence: int


def evaluate_execution_quality(
    *,
    quote: MarketQuoteSnapshot,
    side: ExecutionSide,
    requested_quantity: int,
    reference_price: float,
    checked_at: datetime,
    policy: ExecutionQualityPolicy,
) -> ExecutionQualityDecision:
    """Check freshness, spread, top-level depth and visible-book VWAP slippage."""
    if checked_at.tzinfo is None or checked_at.utcoffset() is None:
        raise ExecutionQualityError("check timestamp must be timezone-aware")
    if requested_quantity <= 0 or not math.isfinite(reference_price) or reference_price <= 0:
        raise ExecutionQualityError("quantity and reference price must be positive")
    age = checked_at - quote.observed_at
    reasons: list[str] = []
    if age < timedelta(0):
        reasons.append("quote timestamp is in the future")
    elif age > policy.max_quote_age:
        reasons.append("quote is stale")
    best_bid = quote.bid_levels[0].price
    best_ask = quote.ask_levels[0].price
    midpoint = (best_bid + best_ask) / 2
    spread_bps = (best_ask - best_bid) / midpoint * 10_000
    if spread_bps > policy.max_spread_bps:
        reasons.append("bid-ask spread exceeds policy")
    levels = quote.ask_levels if side is ExecutionSide.BUY else quote.bid_levels
    if levels[0].quantity < policy.min_top_level_quantity:
        reasons.append("top-of-book depth is below policy")
    remaining = requested_quantity
    notional = 0.0
    filled = 0
    for level in levels:
        take = min(remaining, level.quantity)
        notional += take * level.price
        filled += take
        remaining -= take
        if remaining == 0:
            break
    if remaining:
        reasons.append("visible order-book depth cannot cover requested quantity")
        slippage_bps = None
        executable_vwap = None
    else:
        executable_vwap = notional / filled
        if side is ExecutionSide.BUY:
            slippage_bps = (executable_vwap - reference_price) / reference_price * 10_000
        else:
            slippage_bps = (reference_price - executable_vwap) / reference_price * 10_000
        if slippage_bps < 0:
            slippage_bps = 0.0
        if slippage_bps > policy.max_slippage_bps:
            reasons.append("visible-book slippage exceeds policy")
    return ExecutionQualityDecision(
        allowed=not reasons,
        reasons=tuple(reasons),
        reference_price=executable_vwap,
        spread_bps=spread_bps,
        slippage_bps=slippage_bps,
        requested_quantity=requested_quantity,
        quote_sequence=quote.sequence,
    )

"""Fail-closed checks: any problem makes a stream ineligible for a proposal."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .market_data import DepthSnapshot, MarketEvent


@dataclass
class QualityReport:
    reasons: list[str] = field(default_factory=list)

    @property
    def eligible(self) -> bool:
        return not self.reasons


def check_events(
    events: Iterable[MarketEvent],
    now: datetime,
    max_age: timedelta,
    allow_provenance: frozenset[str] = frozenset({"exchange", "vendor"}),
    clock_tolerance: timedelta = timedelta(seconds=1),
) -> QualityReport:
    """Validate an ordered event window before it can support a proposal.

    The caller must supply an aware clock and positive freshness window. Events
    remain in receive order so sequence gaps, duplicates and reordering cannot
    be hidden by sorting. Empty provenance allow-lists intentionally deny all
    event origins.
    """
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if max_age <= timedelta(0):
        raise ValueError("max_age must be positive")
    if clock_tolerance < timedelta(0):
        raise ValueError("clock_tolerance cannot be negative")

    items = list(events)
    if not items:
        return QualityReport(["no market data"])

    reasons: set[str] = set()
    last: dict[tuple[str, str, str], int] = {}
    newest: dict[tuple[str, str, str], datetime] = {}
    future_limit = now + clock_tolerance

    for event in items:
        metadata = event.metadata
        key = (metadata.source_id, metadata.venue.value, metadata.instrument_id)

        if metadata.provenance not in allow_provenance:
            reasons.add(f"origin not allowed: {metadata.provenance}")
        if not metadata.entitled:
            reasons.add("data entitlement not verified")
        if metadata.event_time > future_limit:
            reasons.add("event is dated in the future")

        previous_sequence = last.get(key)
        if previous_sequence is not None:
            if metadata.sequence_id <= previous_sequence:
                reasons.add("duplicate or out-of-order sequence")
            elif metadata.sequence_id > previous_sequence + 1:
                reasons.add("sequence gap")
        last[key] = metadata.sequence_id
        newest[key] = max(newest.get(key, metadata.event_time), metadata.event_time)

        if isinstance(event, DepthSnapshot):
            if not event.bids or not event.asks:
                reasons.add("one-sided book")
            elif event.bids[0].price >= event.asks[0].price:
                reasons.add("crossed or locked book")

    if any(now - event_time > max_age for event_time in newest.values()):
        reasons.add("stale data")
    return QualityReport(sorted(reasons))

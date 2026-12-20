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
    practice_mode: bool = False,
) -> QualityReport:
    """Events must be in the order received, so late or repeated ones are visible.

    ``practice_mode`` waives the licence check only for events whose provenance is
    ``synthetic`` (hand-entered or simulated prices). Exchange/vendor data must
    always carry a verified entitlement.
    """
    items = list(events)
    if not items:
        return QualityReport(["no market data"])
    reasons: set[str] = set()
    last: dict[tuple[str, str, str], int] = {}
    newest: dict[tuple[str, str, str], datetime] = {}
    for e in items:
        m = e.metadata
        key = (m.source_id, m.venue, m.instrument_id)
        if m.provenance not in allow_provenance:
            reasons.add(f"origin not allowed: {m.provenance}")
        if not m.entitled and not (practice_mode and m.provenance == "synthetic"):
            reasons.add("data entitlement not verified")
        if m.event_time > now + clock_tolerance:
            reasons.add("event is dated in the future")
        if key in last:
            if m.sequence_id <= last[key]:
                reasons.add("duplicate or out-of-order sequence")
            elif m.sequence_id > last[key] + 1:
                reasons.add("sequence gap")
        last[key] = m.sequence_id
        newest[key] = max(newest.get(key, m.event_time), m.event_time)
        if isinstance(e, DepthSnapshot):
            if not e.bids or not e.asks:
                reasons.add("one-sided book")
            elif e.bids[0].price >= e.asks[0].price:
                reasons.add("crossed or locked book")
    if any(now - t > max_age for t in newest.values()):
        reasons.add("stale data")
    return QualityReport(sorted(reasons))
